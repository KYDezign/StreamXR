// figma_bridge.rs v2 — локальный мост StreamXR <-> плагин Figma.
use std::collections::{HashMap, HashSet, VecDeque};
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::{Condvar, Mutex, OnceLock};
use std::time::{Duration, Instant};
// Экспорт принадлежит выбранному проекту.

const PORT: u16 = 8765;
const BRIDGE_VERSION: &str = env!("STREAMXR_BRIDGE_VERSION");
static JOB_READY: Condvar = Condvar::new();
static RESULT_READY: Condvar = Condvar::new();
static ACTIVITY_FOLDER: OnceLock<std::path::PathBuf> = OnceLock::new();

pub(crate) fn attach_activity_source(app:&tauri::AppHandle) {
    if let Ok(folder)=crate::figma_course::activity_folder(app) { let _=ACTIVITY_FOLDER.set(folder); }
}

// Forward the three display rows. Keep logs, URLs and the model graph in the profile.
fn visible_detail(value: &str) -> String {
    let lowered=value.to_ascii_lowercase();
    if value.contains(['\\','/','@','{','}']) || ["http:","https:","token","api_key","bearer ","sk-"].iter().any(|part| lowered.contains(part)) {
        return String::new();
    }
    value.split_whitespace().collect::<Vec<_>>().join(" ").chars().take(115).collect()
}

fn compact_activity(dir:&std::path::Path) -> serde_json::Value {
    use serde_json::{json, Value};
    let pause=crate::figma_course::activity_paused(dir).ok();
    let missing=json!({"available":false,"paused":pause});
    let Ok(file)=std::fs::File::open(dir.join("live-activity.json")) else {return missing;};
    let mut bytes=Vec::new();
    if file.take(65537).read_to_end(&mut bytes).is_err() || bytes.len()>65536 {return missing;}
    let Ok(data)=serde_json::from_slice::<Value>(&bytes) else {return missing;};
    if data["schemaVersion"]!=1 || data["model"]["version"]!=1 {return missing;}
    let (Some(at),Some(rows))=(data["observedAt"].as_str(),data["lanes"].as_array()) else {return missing;};
    let mut lanes=Vec::new();
    for id in ["research","practice","mentor"] {
        let Some(lane)=rows.iter().find(|lane|lane["id"]==id) else {return missing;};
        let Some(phase)=lane["phase"].as_str() else {return missing;};
        let Some(node)=data["model"]["nodes"].as_array().and_then(|nodes| nodes.iter().find(|node|node["id"]==phase)) else {return missing;};
        let Some(role)=data["model"]["lanes"].as_array().and_then(|roles|roles.iter().find(|role|role["id"]==id)) else {return missing;};
        lanes.push(json!({"id":id,"title":visible_detail(role["title"].as_str().unwrap_or("")),"phase":phase,"label":visible_detail(node["label"].as_str().unwrap_or("")),
            "at":lane["at"].as_str().filter(|s|s.len()<=40),"detail":visible_detail(lane["detail"].as_str().unwrap_or(""))}));
    }
    json!({"available":true,"observedAt":at.chars().take(40).collect::<String>(),"staleAfterSeconds":90,
        "paused":pause.unwrap_or(data["paused"]==true),"lanes":lanes})
}

fn panel_response(mut payload:serde_json::Value, subscriber:Option<&str>) -> String {
    if let Some(client) = subscriber {
        static CACHE:OnceLock<Mutex<Option<(Instant,serde_json::Value)>>> = OnceLock::new();
        if let (Some(folder),Ok(mut cache))=(ACTIVITY_FOLDER.get(),CACHE.get_or_init(||Mutex::new(None)).lock()) {
            if cache.as_ref().is_none_or(|(last,_)|last.elapsed()>=Duration::from_secs(3)) {
                *cache=Some((Instant::now(), compact_activity(folder)));
            }
            if let Some((_,activity))=cache.as_ref() {
                if let Some(editor)=st().lock().unwrap().files.get_mut(client) {
                    editor.panel.offer(activity["observedAt"].as_str());
                }
                payload["background"]=activity.clone();
            }
        }
    }
    resp("200 OK",&payload.to_string())
}

#[tauri::command]
pub async fn figma_open_desktop() -> Result<String, String> {
    #[cfg(windows)]
    {
        tauri::async_runtime::spawn_blocking(open_figma_on_windows)
            .await
            .map_err(|error| error.to_string())?
    }
    #[cfg(not(windows))]
    Err("Автоматическое открытие Figma Desktop доступно в Windows.".into())
}

#[tauri::command]
pub async fn figma_activate_plugin(app:tauri::AppHandle, expected_file: Option<String>) -> Result<String, String> {
    #[cfg(windows)]
    {
        use tauri::Manager;
        let resources = app.path().resource_dir().map_err(|e|e.to_string())?.join("resources");
        tauri::async_runtime::spawn_blocking(move || {
            {
                let state=st().lock().unwrap();
                let connected=state.files.values().any(|e|e.seen.elapsed()<Duration::from_secs(12) && e.compatible() &&
                    expected_file.as_ref().is_none_or(|expected| e.name.to_lowercase()==expected.trim().to_lowercase()));
                if connected {return Ok("Установленная версия StreamXR Bridge подключена.".to_string());}
            }
            let (hwnd, document) = crate::figma_menu::foreground_document().ok_or("Откройте нужный документ в Figma Desktop.")?;
            if expected_file.as_ref().is_some_and(|expected| expected.trim().to_lowercase()!=document.to_lowercase()) {
                return Err("Откройте указанный документ в Figma Desktop.".to_string());
            }
            let state = st().lock().unwrap();
            let client = state.client_for_file(&document,false).ok().flatten().and_then(|id|state.files.get(&id));
            if client.is_some_and(Editor::compatible) {
                return Ok("Установленная версия StreamXR Bridge подключена.".to_string());
            }
            if !state.queue.is_empty() || !state.dispatched.is_empty() {return Err("Выполняется команда Figma.".to_string());}
            let legacy = client.is_some() || (state.files.is_empty() && state.last_poll.is_some_and(|t|t.elapsed()<Duration::from_secs(12)));
            drop(state);
            if !crate::release_assets(&resources)[..3].iter().all(|item| item["status"]=="verified") {
                return Err("Установленные ресурсы Figma Bridge не прошли проверку.".to_string());
            }
            crate::figma_menu::launch_installed(hwnd,&document,&resources.join("plugins/figma/manifest.json"),legacy)?;
            Ok("СТРИМ открыл проверенную регистрацию Bridge в Figma.".into())
        })
            .await
            .map_err(|error| error.to_string())?
    }
    #[cfg(not(windows))]
    {
        let _ = (app,expected_file);
        Err("Автоматическое открытие плагина Figma доступно в Windows.".into())
    }
}

#[cfg(windows)]
fn open_figma_on_windows() -> Result<String, String> {
    use std::os::windows::process::CommandExt;
    use std::path::PathBuf;
    use std::process::{Command, Stdio};

    static LAST_LAUNCH: Mutex<Option<Instant>> = Mutex::new(None);
    let mut last_launch = LAST_LAUNCH.lock().map_err(|error| error.to_string())?;
    if last_launch.is_some_and(|time| time.elapsed() < Duration::from_secs(30)) {
        return Ok("СТРИМ уже запускает Figma Desktop.".into());
    }
    if let Some(system) = std::env::var_os("SystemRoot") {
        let tasklist = PathBuf::from(system).join("System32").join("tasklist.exe");
        let running = Command::new(tasklist)
            .args(["/FI", "IMAGENAME eq Figma.exe", "/FO", "CSV", "/NH"])
            .creation_flags(0x0800_0000)
            .output()
            .is_ok_and(|result| result.status.success() && String::from_utf8_lossy(&result.stdout)
                .lines().any(|line| line.trim_start().to_ascii_lowercase().starts_with("\"figma.exe\",")));
        if running {
            return Ok("Figma Desktop уже открыт.".into());
        }
    }
    let mut candidates = Vec::new();
    if let Some(local) = std::env::var_os("LOCALAPPDATA").map(PathBuf::from) {
        candidates.push(local.join("Figma").join("Figma.exe"));
        candidates.push(local.join("Programs").join("Figma").join("Figma.exe"));
    }
    for variable in ["ProgramFiles", "ProgramFiles(x86)"] {
        if let Some(programs) = std::env::var_os(variable).map(PathBuf::from) {
            candidates.push(programs.join("Figma").join("Figma.exe"));
        }
    }
    let exe = candidates.into_iter().find(|candidate| candidate.is_file())
        .ok_or("СТРИМ не нашёл Figma Desktop в каталогах установки Windows.")?;
    Command::new(&exe)
        .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null())
        .spawn().map_err(|error| format!("Не удалось открыть Figma Desktop: {error}"))?;
    *last_launch = Some(Instant::now());
    Ok("СТРИМ запустил Figma Desktop.".into())
}

#[derive(Default)]
struct PanelDelivery {
    version: String,
    visible: bool,
    offered: VecDeque<String>,
    applied: Option<String>,
}

impl PanelDelivery {
    fn offer(&mut self, stamp: Option<&str>) {
        let Some(stamp) = stamp else { self.offered.clear(); self.applied=None; return; };
        if self.offered.back().map(String::as_str) != Some(stamp) {
            if self.offered.len() == 4 { self.offered.pop_front(); }
            self.offered.push_back(stamp.to_string());
        }
    }

    fn receive(&mut self, version:&str, visible:bool, applied:Option<&str>) {
        if self.version != version { *self=Self::default(); self.version=version.chars().take(32).collect(); }
        self.visible=visible;
        self.applied = applied.filter(|stamp| visible && self.offered.iter().any(|s| s==stamp)).map(str::to_string);
    }
}

struct Editor {
    name: String,
    key: String,
    version: String,
    grid_resize: bool,
    panel: PanelDelivery,
    seen: Instant,
}

impl Editor {
    fn compatible(&self) -> bool {
        self.version == BRIDGE_VERSION && self.grid_resize && self.panel.version == BRIDGE_VERSION
    }

    fn panel_report(&self) -> serde_json::Value {
        let phase=if !self.compatible() { "version_mismatch" }
            else if !self.panel.visible { "hidden" }
            else if self.panel.offered.is_empty() { "no_data" }
            else if self.panel.applied.as_ref().is_some_and(|a|Some(a)==self.panel.offered.back()) { "confirmed" }
            else { "awaiting_render" };
        serde_json::json!({"state":phase,"controllerVersion":self.version,"uiVersion":self.panel.version,
            "offeredObservedAt":self.panel.offered.back(),"appliedObservedAt":self.panel.applied})
    }
}

struct State {
    started: bool,
    updating: bool,
    seq: u64,
    queue: VecDeque<(u64, String, Option<String>)>,
    roy_guards: HashMap<u64, crate::roy_editor_guard::Guard>,
    waiting: HashSet<String>,
    timing: HashMap<u64, (String, Instant, Option<Instant>)>,
    last_timing: Option<serde_json::Value>,
    results: HashMap<u64, (bool, String)>,
    last_poll: Option<Instant>,
    plugin_protocol: u8,
    dispatched: HashMap<u64, Option<String>>,
    active_client: String,
    files: HashMap<String, Editor>,
    watch_status: String,
    reload_client: Option<String>,
}

impl State {
    fn client_for_file(&self, target: &str, exact_key: bool) -> Result<Option<String>, String> {
        let mut live = self.files.iter().filter(|(_, editor)| editor.seen.elapsed() < Duration::from_secs(12)).peekable();
        if live.peek().is_none() {
            if !exact_key && target.starts_with("session:") {
                return Err("Подтверждённая сессия Figma недоступна.".to_string());
            }
            return Ok(None); // A legacy editor is checked by the plugin itself.
        }
        let normalize = |name: &str| name.split_whitespace().collect::<Vec<_>>().join(" ").to_lowercase();
        let target_name = normalize(target);
        let mut matches = live.filter(|(client, editor)| {
            if exact_key {editor.key == target}
            else if let Some(session) = target.strip_prefix("session:") {client.as_str() == session}
            else {editor.key == target || normalize(&editor.name) == target_name}
        });
        let first = matches.next().ok_or_else(|| "Мост не подключён к нужному файлу Figma. Откройте в нём StreamXR Bridge.".to_string())?;
        if matches.next().is_some() { return Err("Несколько файлов Figma совпадают. Оставьте один подходящий экземпляр моста.".into()); }
        Ok(Some(first.0.clone()))
    }

    fn job_for(&self, client: &str) -> Option<usize> {
        self.queue.iter().position(|(_, _, target)| match target {
            Some(wanted) => wanted == client,
            None => client == self.active_client,
        })
    }
}

fn st() -> &'static Mutex<State> {
    static S: OnceLock<Mutex<State>> = OnceLock::new();
    S.get_or_init(|| {
        Mutex::new(State { started: false, updating:false, seq: 0, queue: VecDeque::new(), roy_guards: HashMap::new(), waiting: HashSet::new(), timing: HashMap::new(), last_timing: None, results: HashMap::new(), last_poll: None, plugin_protocol: 0, dispatched: HashMap::new(), active_client: String::new(), files: HashMap::new(),watch_status:String::new(),reload_client:None })
    })
}

fn find_sub(h: &[u8], n: &[u8]) -> Option<usize> {
    if h.len() < n.len() { return None; }
    (0..=h.len() - n.len()).find(|&i| &h[i..i + n.len()] == n)
}

fn b64(s: &str) -> Vec<u8> {
    let mut out: Vec<u8> = Vec::with_capacity(s.len() * 3 / 4);
    let mut buf: u32 = 0;
    let mut bits: u32 = 0;
    for c in s.bytes() {
        let v: u8 = match c {
            b'A'..=b'Z' => c - b'A',
            b'a'..=b'z' => c - b'a' + 26,
            b'0'..=b'9' => c - b'0' + 52,
            b'+' => 62,
            b'/' => 63,
            _ => continue,
        };
        buf = (buf << 6) | v as u32;
        bits += 6;
        if bits >= 8 {
            bits -= 8;
            out.push((buf >> bits) as u8);
            buf &= (1u32 << bits) - 1;
        }
    }
    out
}

fn resp(code: &str, body: &str) -> String {
    format!(
        "HTTP/1.1 {}\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: {}\r\nAccess-Control-Allow-Origin: *\r\nAccess-Control-Allow-Headers: Content-Type, Authorization\r\nAccess-Control-Allow-Methods: GET,POST,OPTIONS\r\nAccess-Control-Allow-Private-Network: true\r\nConnection: close\r\n\r\n{}",
        code, body.len(), body
    )
}

#[cfg(test)]
mod delivery_tests {
    use super::*;
    #[test]
    fn activity_exposes_only_three_display_rows_and_actual_user_pause() {
        use serde_json::json;
        let tmp = tempfile::tempdir().unwrap();
        let dir = tmp.path();
        assert_eq!(compact_activity(dir)["available"],false);
        let roles:Vec<_>=["research","practice","mentor"].into_iter().map(|id|json!({"id":id,"title":id})).collect();
        let lanes:Vec<_>=["research","practice","mentor"].into_iter().map(|id|json!({"id":id,"phase":"study","detail":"https://example.test/private","at":null})).collect();
        let source=json!({"schemaVersion":1,"observedAt":"2026-12-03T13:30:00Z","paused":false,"other":"secret",
            "model":{"version":1,"nodes":[{"id":"study","label":"Изучение"}],"lanes":roles},"lanes":lanes});
        std::fs::write(dir.join("live-activity.json"),source.to_string()).unwrap();
        std::fs::write(dir.join("pause"),"").unwrap();
        let report=compact_activity(dir);
        assert_eq!(report["lanes"].as_array().unwrap().len(),3);
        assert_eq!(report["lanes"][0]["label"],"Изучение");
        assert_eq!(report["paused"],true);
        assert!(!report.to_string().contains("private"));
        assert!(report.get("other").is_none());
        assert!(report.get("model").is_none());
        std::fs::write(dir.join("pause"),"streamxr:finish-current-step-for-update").unwrap();
        assert_eq!(compact_activity(dir)["paused"],false);
    }
    #[test]
    fn editor_version_is_bound_to_the_packaged_bridge() {
        let mut editor = Editor {
            name:"Course".into(), key:"course".into(), version:BRIDGE_VERSION.into(),
            grid_resize:true, panel:PanelDelivery::default(), seen:Instant::now(),
        };
        assert_eq!(editor.panel_report()["state"],"version_mismatch");
        editor.panel.receive(BRIDGE_VERSION,true,None);
        assert!(editor.compatible());
        assert_eq!(editor.panel_report()["state"],"no_data");
        editor.panel.offer(Some("current"));
        editor.panel.receive(BRIDGE_VERSION,true,Some("another-session"));
        assert_eq!(editor.panel_report()["state"],"awaiting_render");
        editor.panel.receive(BRIDGE_VERSION,true,Some("current"));
        assert_eq!(editor.panel_report()["state"],"confirmed");
        editor.panel.offer(Some("newer"));
        assert_eq!(editor.panel_report()["state"],"awaiting_render");
        editor.panel.receive(BRIDGE_VERSION,false,Some("newer"));
        assert_eq!(editor.panel_report()["state"],"hidden");
        assert!(editor.panel.applied.is_none());
        editor.panel.receive("old-ui",true,Some("current"));
        assert_eq!(editor.panel_report()["state"],"version_mismatch");
        editor.panel.receive(BRIDGE_VERSION,true,None);
        editor.grid_resize=false;
        assert!(!editor.compatible());
        editor.grid_resize=true;
        editor.version.clear();
        assert!(!editor.compatible());
    }
    #[test]
    fn waiting_editor_receives_once_and_duplicate_reply_preserves_first_result() {
        let legacy = route("GET", "/poll?bridge=4&client=qa", "");
        assert!(legacy.contains(r#"{"id":0}"#));
        let receiver = std::thread::spawn(|| route("GET", "/poll?bridge=4&client=qa&wait=1", ""));
        let deadline = Instant::now() + Duration::from_secs(1);
        while !st().lock().unwrap().waiting.contains("qa") {
            assert!(Instant::now() < deadline);
            std::thread::sleep(Duration::from_millis(1));
        }
        assert!(route("GET", "/poll?bridge=4&client=other", "").contains("busy"));
        st().lock().unwrap().queue.push_back((7, r#"{"tool":"read"}"#.into(),None));
        JOB_READY.notify_one();
        assert!(receiver.join().unwrap().contains(r#""id":7"#));
        route("POST", "/result", r#"{"id":7,"ok":true,"data":1}"#);
        route("POST", "/result", r#"{"id":7,"ok":true,"data":2}"#);
        assert_eq!(st().lock().unwrap().results[&7].1, "1");
        assert!(route("GET", "/poll?bridge=4&client=qa", "").contains(r#"{"id":0}"#));
        // A second editor can only receive jobs addressed to its document. Its reply
        // cannot be supplied by the first editor even when both are polling.
        let primary = "/poll?bridge=4&client=qa&name=Project&key=project";
        let training = "/poll?bridge=4&client=learner&name=Course&key=course";
        route("GET", primary, "");
        route("GET", training, "");
        {
            let mut state = st().lock().unwrap();
            assert_eq!(state.client_for_file("session:learner", false).unwrap().as_deref(), Some("learner"));
            let target = state.client_for_file("course", true).unwrap();
            assert_eq!(target.as_deref(),Some("learner"));
            assert!(state.client_for_file("missing",true).is_err());
            state.queue.push_back((11,"{}".into(),target));
            state.queue.push_back((12,"{}".into(),None));
            let registered = std::mem::take(&mut state.files);
            assert!(state.client_for_file("session:learner", false).is_err());
            assert!(state.client_for_file("legacy", false).unwrap().is_none());
            state.files = registered;
        }
        assert!(route("GET",primary,"").contains(r#""id":12"#));
        assert!(route("GET",training,"").contains(r#""id":11"#));
        route("POST","/result",r#"{"id":11,"client":"qa","ok":true,"data":"wrong"}"#);
        assert!(!st().lock().unwrap().results.contains_key(&11));
        route("POST","/result",r#"{"id":11,"client":"learner","ok":true,"data":42}"#);
        assert_eq!(st().lock().unwrap().results[&11].1,"42");
        assert!(route("GET",training,"").contains(r#"{"id":0}"#));
        // Reload waits until the previously delivered work is consumed and asks only
        // the intended managed panel to close once.
        let managed = "/poll?bridge=4&client=learner&name=Course&key=course&version=0.11.3&grid=1";
        st().lock().unwrap().reload_client=Some("learner".into());
        assert!(!route("GET",managed,"").contains("reload"));
        assert!(commands_in_flight());
        assert!(begin_update().is_err());
        st().lock().unwrap().dispatched.clear();
        {
            let _guard = begin_update().unwrap();
            assert!(st().lock().unwrap().updating);
            assert!(begin_update().is_err());
        }
        assert!(!st().lock().unwrap().updating);
        assert!(!route("GET",primary,"").contains("reload"));
        assert!(route("GET",managed,"").contains(r#""reload":true"#));
        assert!(!route("GET",managed,"").contains("reload"));
    }
}

fn plugin_alive() -> bool {
    st().lock().unwrap().last_poll.map(|t| t.elapsed().as_secs() < 12).unwrap_or(false)
}

pub(crate) fn commands_in_flight() -> bool {
    st().lock()
        .map(|state| !state.queue.is_empty() || !state.dispatched.is_empty())
        .unwrap_or(true)
}

const UPDATE_BUSY: &str = "СТРИМ устанавливает обновление. Повторите команду Figma после перезапуска.";

pub(crate) struct UpdateGuard(());

impl Drop for UpdateGuard {
    fn drop(&mut self) {
        if let Ok(mut state) = st().lock() { state.updating = false; }
    }
}

pub(crate) fn begin_update() -> Result<UpdateGuard, String> {
    let mut state = st().lock().map_err(|_| "Не удалось проверить состояние моста Figma.")?;
    if state.updating { return Err(UPDATE_BUSY.into()); }
    if !state.queue.is_empty() || !state.dispatched.is_empty() {
        return Err("Дождитесь завершения текущей команды Figma.".into());
    }
    state.updating = true;
    Ok(UpdateGuard(()))
}

fn route(method: &str, path: &str, body: &str) -> String {
    if method == "OPTIONS" { return resp("204 No Content", ""); }
    if path.starts_with("/ping") {
        let report = figma_bridge_status(None).unwrap_or(serde_json::Value::Null);
        return resp("200 OK", &report.to_string());
    }
    if path.starts_with("/heartbeat?") {
        let Ok(url) = tauri::Url::parse(&format!("http://localhost{path}")) else {return resp("400 Bad Request","{}");};
        let query: HashMap<_,_> = url.query_pairs().collect();
        let client=query.get("client").map(|v|v.as_ref()).unwrap_or("");
        let mut state = st().lock().unwrap();
        if let Some(editor) = state.files.get_mut(client) {
            editor.seen = Instant::now();
            editor.panel.receive(query.get("ui").map(|v|v.as_ref()).unwrap_or(""),
                query.get("visible").is_some_and(|v|v=="1"),query.get("applied").map(|v|v.as_ref()));
        }
        let subscribed=query.get("activity").is_some_and(|v|v=="1") && state.files.get(client).is_some_and(Editor::compatible);
        if client == state.active_client && !client.is_empty() && !state.dispatched.is_empty() {
            state.last_poll = Some(Instant::now());
        }
        drop(state);
        return panel_response(serde_json::json!({}),subscribed.then_some(client));
    }
    if path.starts_with("/poll") {
        let mut g = st().lock().unwrap();
        let Ok(url) = tauri::Url::parse(&format!("http://localhost{path}")) else {return resp("400 Bad Request","{}");};
        let query: HashMap<_,_> = url.query_pairs().collect();
        let protocol = query.get("bridge").and_then(|v| v.parse::<u8>().ok()).unwrap_or(0);
        let client = query.get("client").map(|v| v.as_ref()).unwrap_or("");
        let fast = query.get("wait").is_some_and(|v| v == "1");
        let named = protocol == 4 && !client.is_empty() && client.len() <= 96 && query.contains_key("name");
        if named {
            g.files.retain(|_, editor| editor.seen.elapsed() < Duration::from_secs(30));
            let name = query["name"].chars().take(300).collect();
            let key = query.get("key").map(|key| key.chars().take(100).collect()).unwrap_or_default();
            let version = query.get("version").map(|v|v.chars().take(32).collect()).unwrap_or_default();
            let grid_resize = query.get("grid").is_some_and(|v| v == "1");
            let mut panel=g.files.remove(client).filter(|e| e.version==version && e.key==key).map(|e|e.panel).unwrap_or_default();
            panel.receive(query.get("ui").map(|v|v.as_ref()).unwrap_or(""),
                query.get("visible").is_some_and(|v|v=="1"),query.get("applied").map(|v|v.as_ref()));
            g.files.insert(client.to_string(), Editor{name,key,version,grid_resize,panel,seen:Instant::now()});
            if g.reload_client.as_deref() == Some(client) && g.queue.is_empty() && g.dispatched.is_empty() {
                g.reload_client = None;
                g.files.remove(client);
                return resp("200 OK",r#"{"id":0,"reload":true}"#);
            }
        }
        let subscribed=named && query.get("activity").is_some_and(|v|v=="1") && g.files.get(client).is_some_and(Editor::compatible);
        if !g.active_client.is_empty() && g.active_client != client
            && g.last_poll.is_some_and(|time| time.elapsed() < Duration::from_secs(4)) {
            if !named { return resp("200 OK", "{\"id\":0,\"busy\":true}"); }
        } else {
            g.active_client = client.to_string();
            g.last_poll = Some(Instant::now());
            g.plugin_protocol = protocol;
        }
        if fast && !client.is_empty() && g.job_for(client).is_none() {
            if !g.waiting.insert(client.to_string()) { return resp("200 OK", "{\"id\":0,\"busy\":true}"); }
            let (state, _) = JOB_READY.wait_timeout_while(g, Duration::from_millis(1600), |s| s.job_for(client).is_none()).unwrap();
            g = state;
            g.waiting.remove(client);
        }
        let Some(index) = g.job_for(client) else {
            drop(g);
            if subscribed {return panel_response(serde_json::json!({"id":0,"wait":fast}),Some(client));}
            return resp("200 OK", if fast { "{\"id\":0,\"wait\":true}" } else { "{\"id\":0}" });
        };
        let (id,cmd,_) = g.queue.remove(index).unwrap();
        if let Some(guard) = g.roy_guards.remove(&id) {
            if let Err(error) = guard.check() {
                g.timing.remove(&id);
                g.results.insert(id, (false, error));
                RESULT_READY.notify_all();
                drop(g);
                return panel_response(serde_json::json!({"id":0,"wait":fast}),subscribed.then_some(client));
            }
        }
        g.dispatched.insert(id, named.then(|| client.to_string()));
        if let Some(stamp) = g.timing.get_mut(&id) { stamp.2 = Some(Instant::now()); }
        let raw: serde_json::Value = serde_json::from_str(&cmd).unwrap_or(serde_json::Value::Null);
        drop(g);
        return panel_response(serde_json::json!({"id": id, "cmd": raw}),subscribed.then_some(client));
    }
    if path.starts_with("/result") && method == "POST" {
        let v: serde_json::Value = match serde_json::from_str(body) {
            Ok(v) => v,
            Err(e) => return resp("400 Bad Request", &serde_json::json!({"error": e.to_string()}).to_string()),
        };
        let id = v.get("id").and_then(|x| x.as_u64()).unwrap_or(0);
        let ok = v.get("ok").and_then(|x| x.as_bool()).unwrap_or(false);
        let data = v.get("data").cloned().unwrap_or(serde_json::Value::Null);
        let mut state = st().lock().unwrap();
        let client = v.get("client").and_then(|x| x.as_str());
        if state.dispatched.get(&id).is_some_and(|owner| owner.is_none() || owner.as_deref() == client) {
            if let Some((tool, queued, Some(sent))) = state.timing.remove(&id) {
                state.last_timing = Some(serde_json::json!({"tool":tool, "ok":ok, "queueMs":sent.duration_since(queued).as_millis(),
                    "executionAndReplyMs":sent.elapsed().as_millis()}));
            }
            state.results.entry(id).or_insert_with(|| (ok, data.to_string()));
            RESULT_READY.notify_all();
        }
        return resp("200 OK", "{\"ok\":true}");
    }
    resp("404 Not Found", "{\"error\":\"unknown path\"}")
}

// Pair only with the current Windows user. No credentials in URLs or project files.
fn figma_key() -> Option<&'static str> {
    static KEY: OnceLock<Option<String>> = OnceLock::new();
    KEY.get_or_init(|| {
        let dir = std::path::PathBuf::from(std::env::var_os("LOCALAPPDATA")?).join("StreamXR");
        std::fs::create_dir_all(&dir).ok()?;
        let path = dir.join("figma.key");
        match std::fs::File::create_new(&path) {
            Ok(mut file) => {
                let key = format!("{}{}", uuid::Uuid::new_v4().simple(), uuid::Uuid::new_v4().simple());
                file.write_all(key.as_bytes()).ok()?;
                Some(key)
            }
            Err(e) if e.kind()==std::io::ErrorKind::AlreadyExists => {
                let key=std::fs::read_to_string(path).ok()?;
                (key.len()==64 && key.bytes().all(|b|b.is_ascii_hexdigit())).then_some(key)
            }
            Err(_) => None,
        }
    }).as_deref()
}

fn paired(head:&str, key:Option<&str>) -> bool {
    let Some(key)=key else {return false};
    let mut supplied=head.split("\r\n").skip(1).filter_map(|line|line.split_once(':'))
        .filter(|(k,_)|k.eq_ignore_ascii_case("authorization")).map(|(_,v)|v.trim());
    supplied.next().and_then(|v|v.strip_prefix("Bearer "))==Some(key) && supplied.next().is_none()
}

#[test]
fn figma_pairing_required() {
    let head="GET /poll HTTP/1.1\r\nAuthorization: Bearer paired";
    assert!(paired(head,Some("paired")));
    assert!(!paired(head,None));
    assert!(!paired(head,Some("other")));
    assert!(!paired("GET /poll HTTP/1.1",Some("paired")));
    assert!(!paired(&format!("{head}\r\nauthorization: Bearer paired"),Some("paired")));
}

fn handle(mut s: TcpStream) {
    let _ = s.set_read_timeout(Some(Duration::from_secs(10)));
    let mut buf: Vec<u8> = Vec::new();
    let mut tmp = [0u8; 8192];
    let head_end: usize;
    loop {
        match s.read(&mut tmp) {
            Ok(0) => return,
            Ok(n) => {
                buf.extend_from_slice(&tmp[..n]);
                if let Some(p) = find_sub(&buf, b"\r\n\r\n") { head_end = p; break; }
                if buf.len() > 8_000_000 { return; }
            }
            Err(_) => return,
        }
    }
    let head = String::from_utf8_lossy(&buf[..head_end]).to_string();
    let mut lines = head.split("\r\n");
    let first = lines.next().unwrap_or("");
    let mut parts = first.split(' ');
    let method = parts.next().unwrap_or("");
    let path = parts.next().unwrap_or("");
    if method != "OPTIONS" && !paired(&head, figma_key()) {
        let _ = s.write_all(resp("401 Unauthorized", r#"{"error":"pairing required"}"#).as_bytes());
        return;
    }
    let mut clen = 0usize;
    for l in lines {
        if l.to_lowercase().starts_with("content-length:") {
            clen = l[15..].trim().parse().unwrap_or(0);
        }
    }
    let mut body = buf[head_end + 4..].to_vec();
    while body.len() < clen {
        match s.read(&mut tmp) {
            Ok(0) => break,
            Ok(n) => body.extend_from_slice(&tmp[..n]),
            Err(_) => break,
        }
    }
    let out = route(method, path, &String::from_utf8_lossy(&body));
    let _ = s.write_all(out.as_bytes());
    let _ = s.flush();
}

fn serve(l: TcpListener) {
    for s in l.incoming() {
        if let Ok(s) = s {
            std::thread::spawn(move || handle(s));
        }
    }
}

fn ensure_started() -> Result<(), String> {
    let mut state = st().lock().unwrap();
    if state.started { return Ok(()); }
    let ipv4 = TcpListener::bind(("127.0.0.1", PORT)).map_err(|error| {
        format!("Не удалось открыть 127.0.0.1:{PORT}: {error}. Проверьте, какой процесс занимает порт.")
    })?;
    let ipv6 = TcpListener::bind(("::1", PORT)).ok();
    figma_key().ok_or("Не удалось открыть ключ подключения Figma.")?;
    state.started = true;
    drop(state);
    std::thread::spawn(move || serve(ipv4));
    if let Some(listener) = ipv6 {
        std::thread::spawn(move || serve(listener));
    }
    Ok(())
}

#[tauri::command]
pub fn figma_bridge_start() -> Result<String, String> {
    ensure_started()?;
    Ok(format!("http://localhost:{}", PORT))
}

#[cfg(windows)]
pub fn watch_installed(app:&tauri::AppHandle) {
    use tauri::Manager;
    if !crate::profile_suffix().is_empty() || crate::data_dir_override().is_some() ||
        !std::env::current_exe().is_ok_and(|exe| exe.with_file_name("uninstall.exe").is_file()) { return; }
    let Ok(resources) = app.path().resource_dir().map(|p|p.join("resources")) else {return;};
    let manifest = resources.join("plugins/figma/manifest.json");
    std::thread::spawn(move || {
        let report = |message:&str| {st().lock().unwrap().watch_status=message.to_string();};
        let mut attempts:HashMap<String,(u8,Instant)> = HashMap::new();
        let mut verified = false;
        loop {
            std::thread::sleep(Duration::from_secs(4));
            if !crate::figma_startup::enabled() {
                report("Автоподключение выключено.");
                attempts.clear();
                continue;
            }
            if let Err(error) = ensure_started() { report(&error); continue; }
            let Some((hwnd, name)) = crate::figma_menu::foreground_document() else {
                let mut state=st().lock().unwrap();
                let active=state.files.values().filter(|e|e.seen.elapsed()<Duration::from_secs(12)).max_by_key(|e|e.seen);
                state.watch_status=match active {
                    Some(e) if e.compatible() => format!("Мост подключён · {} · {}",e.name,e.version),
                    Some(_) => "Версия панели отличается. Для обновления откройте её документ в Figma.".into(),
                    None => "Ожидание активного документа Figma.".into(),
                };
                continue;
            };
            if !verified {
                verified = crate::release_assets(&resources)[..3].iter().all(|item| item["status"]=="verified");
                if !verified { report("Файлы установленного моста не прошли проверку. Восстановите установку СТРИМа."); continue; }
            }
            let mut state = st().lock().unwrap();
            if state.updating { continue; }
            let matching:Vec<_> = state.files.iter().filter(|(_,e)| e.seen.elapsed()<Duration::from_secs(12) && e.name==name).collect();
            let key = format!("{:?}/{}",hwnd.0,name);
            if matching.len()>1 {state.watch_status="Открыто несколько одноимённых файлов Figma.".into(); continue;}
            if let Some((_,e)) = matching.first() {
                if e.compatible() {
                    state.watch_status=format!("Подключено · {} · {}",name,e.version);
                    attempts.remove(&key);
                    continue;
                }
            }
            if !state.queue.is_empty() || !state.dispatched.is_empty() {
                state.watch_status="Ожидание завершения текущей команды Figma.".into();
                continue;
            }
            let managed = matching.first().filter(|(_,e)| !e.version.is_empty()).map(|(id,_)|(*id).clone());
            let legacy = !matching.is_empty() || (state.files.is_empty() && state.last_poll.is_some_and(|t| t.elapsed()<Duration::from_secs(12)));
            let now = Instant::now();
            attempts.retain(|candidate,(_,at)| candidate == &key || now.duration_since(*at)<Duration::from_secs(600));
            if let Some((count,at))=attempts.get(&key) {
                if *count >= 3 || now.duration_since(*at)<Duration::from_secs(15) {continue;}
            }
            if let Some(client) = managed {
                state.reload_client=Some(client);
                state.watch_status="Ожидание перезапуска панели обновлённого моста.".into();
                let item=attempts.entry(key).or_insert((0,now)); item.0+=1; item.1=now;
                continue;
            }
            drop(state);
            let result = crate::figma_menu::launch_installed(hwnd,&name,&manifest,legacy);
            match result {
                Ok(()) => report("Открыт установленный мост. Ожидание подтверждения версии."),
                Err(ref error) => report(error),
            }
            // An open edit field is not a launch attempt. Leave it alone until the user is done.
            if result.as_ref().err().is_some_and(|e| e.contains("отложено") || e.contains("Ожидание")) {continue;}
            let item=attempts.entry(key).or_insert((0,now)); item.0+=1; item.1=now;
        }
    });
}

#[tauri::command]
pub fn figma_bridge_status(expected_file: Option<String>) -> Result<serde_json::Value, String> {
    let alive = match expected_file.as_deref() {
        Some(name) => st().lock().unwrap().client_for_file(name, false).is_ok_and(|client| client.is_some()),
        None => plugin_alive(),
    };
    let (running, queued, sent, protocol, timing, watch, panel) = {
        let state = st().lock().unwrap();
        let live=|e:&&Editor|e.seen.elapsed()<Duration::from_secs(12);
        let editor=match expected_file.as_deref() {
            Some(target) => state.client_for_file(target,false).ok().flatten().and_then(|client|state.files.get(&client)),
            None => state.files.get(&state.active_client).filter(live)
                .or_else(||state.files.values().filter(live).max_by_key(|e|e.seen)),
        };
        (state.started, state.queue.len(), state.timing.values().filter(|(_, _, sent)| sent.is_some()).map(|(tool, _, _)| tool).min().cloned(), state.plugin_protocol, state.last_timing.clone(), state.watch_status.clone(),editor.map(Editor::panel_report))
    };
    Ok(serde_json::json!({
        "running": running,
        "plugin": alive,
        "protocol": if alive { protocol } else { 0 },
        "queued": queued, "sent": sent,
        "longPoll": true, "fileRouting": true, "lastTiming": timing, "watch":watch, "panel":panel,
        "bridgeVersion":BRIDGE_VERSION, "appVersion":env!("CARGO_PKG_VERSION"), "activityProtocol":1,
        "url": format!("http://localhost:{}", PORT)
    }))
}

#[tauri::command]
pub fn figma_tools() -> Result<serde_json::Value, String> {
    Ok(serde_json::json!([
        {"name":"figma_inspect","description":"Каталог, страницы, библиотеки переменных, компоненты, стили, переходы и анимация.","inputSchema":{"type":"object","additionalProperties":false,"required":["operation"],"properties":{"operation":{"type":"string","enum":["catalog","pages","variables","styles","get_libraries","get_motion_context","get_interaction_context","search_design_system","get_code_connect_suggestions"]},"node_id":{"type":"string"},"query":{"type":"string"}}}},
        {"name":"figma_capabilities","description":"Профиль возможностей подключённого Figma Bridge и версий команд. Только чтение.","inputSchema":{"type":"object","additionalProperties":false,"properties":{}}},
        {"name":"figma_design_context","description":"Прочитать контекст выбранного узла: размещение, Auto Layout, компонент, свойства, переменные и проблемы для проверки. Один ID, выделение либо node_ids для пакетного чтения. limit — общий бюджет узлов.","inputSchema":{"type":"object","additionalProperties":false,"properties":{"node_id":{"type":"string"},"node_ids":{"type":"array","items":{"type":"string"},"minItems":1,"maxItems":12,"uniqueItems":true},"depth":{"type":"integer","minimum":0,"maximum":3},"limit":{"type":"integer","minimum":1,"maximum":50}}}},
        {"name":"figma_token_snapshot","description":"Прочитать переменные с ID коллекций и режимов, значениями и ссылками. Поля: collection_id, query, offset, limit. Для продолжения передай next_offset.","inputSchema":{"type":"object","additionalProperties":false,"properties":{"collection_id":{"type":"string"},"query":{"type":"string","maxLength":160},"offset":{"type":"integer","minimum":0},"limit":{"type":"integer","minimum":1,"maximum":100}}}},
        {"name":"figma_study_notes","description":"Прочитать результаты явно выбранных примеров Figma Community и их практических проверок в StreamXR.","inputSchema":{"type":"object","additionalProperties":false,"properties":{}}},
        {"name":"figma_read_text","description":"Перечитать текст указанных слоёв оригинала после правки отдельной командой.","inputSchema":{"type":"object","properties":{"file_key":{"type":"string"},"session":{"type":"string"},"page_id":{"type":"string"},"node_ids":{"type":"array","minItems":1,"maxItems":32,"uniqueItems":true,"items":{"type":"string"}}},"required":["file_key","session","page_id","node_ids"]}},
        {"name":"figma_ds_text","description":"Изменить и проверить подписи оригинала за один вызов. Для серии укажите edits (до 32), общие страницу и сеанс. Для одиночной правки используйте node_id, before, after.","inputSchema":{"type":"object","properties":{"file_key":{"type":"string"},"session":{"type":"string"},"page_id":{"type":"string"},"node_id":{"type":"string"},"before":{"type":"string"},"after":{"type":"string"},"edits":{"type":"array","minItems":1,"maxItems":32,"items":{"type":"object","properties":{"node_id":{"type":"string"},"before":{"type":"string"},"after":{"type":"string"}},"required":["node_id","before","after"]}}},"required":["file_key","session","page_id"],"oneOf":[{"required":["node_id","before","after"]},{"required":["edits"]}]}},
        {"name":"figma_session","description":"Проверяет ответ основного кода плагина и возвращает документ и ID сеанса. Только чтение.","inputSchema":{"type":"object","properties":{}}},
        {"name":"figma_help","description":"Справка по формату узлов и свойств для figma_create и figma_update. Прочитай перед первым созданием.","inputSchema":{"type":"object","properties":{}}},
        {"name":"figma_components","description":"Список компонентов и вариантов выбранной страницы. Перед INSTANCE найди подходящий компонент с instanceReady=true. page_id берётся из figma_page; query и offset необязательны.","inputSchema":{"type":"object","additionalProperties":false,"properties":{"page_id":{"type":"string"},"query":{"type":"string"},"offset":{"type":"integer"}}}},
        {"name":"figma_info","description":"Файл, страница, выделение. С аргументом fonts возвращает доступные шрифты по подстроке.","inputSchema":{"type":"object","properties":{"fonts":{"type":"string"}}}},
        {"name":"figma_tree","description":"Дерево узлов: страницы и узлы с id, типом, размерами. node_id задаёт корень, depth глубину (по умолчанию 1, максимум 4).","inputSchema":{"type":"object","properties":{"node_id":{"type":"string"},"depth":{"type":"number"},"appearance":{"type":"boolean","description":"Стили и точные координаты выбранного слоя, depth до 2."}}}},
        {"name":"figma_shot","description":"Экспорт узла (node_id или выделение) в PNG. Возвращает путь к реальному файлу.","inputSchema":{"type":"object","properties":{"node_id":{"type":"string"},"scale":{"type":"number"}}}},
        {"name":"figma_create","description":"Создаёт узлы по спецификации. nodes: массив объектов {type, name, x, y, width, height, fills, children, ...}. parent_id: куда вложить (по умолчанию текущая страница). page_name: имя согласованной страницы, если поручение задаёт несколько страниц. Формат в figma_help.","inputSchema":{"type":"object","properties":{"parent_id":{"type":"string"},"page_name":{"type":"string"},"nodes":{"type":"array","items":{"type":"object"}}},"required":["nodes"]}},
        {"name":"figma_prototype","description":"Переносит связанные экраны из проверенной страницы в целевую с сохранением экземпляров, меняет тексты по подтверждённым ID и переназначает внутренние переходы. Требует подтверждённые ID экрана, страницы и узлов. Повтор проверяет ранее созданные кадры.","inputSchema":{"type":"object","additionalProperties":false,"properties":{"source_page_id":{"type":"string"},"target_page_id":{"type":"string"},"frame_ids":{"type":"array","items":{"type":"string"}},"text_edits":{"type":"array","items":{"type":"object"}}},"required":["source_page_id","target_page_id","frame_ids"]}},
        {"name":"figma_update","description":"Меняет свойства узла: node_id и props (имя, размер, позиция, заливка, текст, раскладка, parent_id для переноса). Для нескольких узлов массив updates из {node_id, props}. page_name — согласованная страница, если их несколько.","inputSchema":{"type":"object","properties":{"node_id":{"type":"string"},"page_name":{"type":"string"},"props":{"type":"object"},"updates":{"type":"array","items":{"type":"object"}}}}},
        {"name":"figma_delete","description":"Удаляет узлы по id.","inputSchema":{"type":"object","properties":{"node_ids":{"type":"array","items":{"type":"string"}}},"required":["node_ids"]}},
        {"name":"figma_select","description":"Выделяет узлы и наводит на них камеру.","inputSchema":{"type":"object","properties":{"node_ids":{"type":"array","items":{"type":"string"}},"zoom":{"type":"boolean"}},"required":["node_ids"]}},
        {"name":"figma_page","description":"Страницы: action list, switch, create, rename (поля id, name, new_name).","inputSchema":{"type":"object","properties":{"action":{"type":"string"},"id":{"type":"string"},"name":{"type":"string"},"new_name":{"type":"string"}},"required":["action"]}},
        {"name":"figma_styles","description":"Стили: action list, create_paint (name, color), create_text (name, fontFamily, fontStyle, fontSize, lineHeight).","inputSchema":{"type":"object","properties":{"action":{"type":"string"},"name":{"type":"string"},"color":{"type":"string"},"fontFamily":{"type":"string"},"fontStyle":{"type":"string"},"fontSize":{"type":"number"},"lineHeight":{"type":"number"}},"required":["action"]}},
        {"name":"figma_vars","description":"Переменные и токены: action list или create. Для create: name коллекции, modes (имена режимов), variables [{name, type COLOR|FLOAT|STRING|BOOLEAN, values {режим: значение}}].","inputSchema":{"type":"object","properties":{"action":{"type":"string"},"name":{"type":"string"},"modes":{"type":"array","items":{"type":"string"}},"variables":{"type":"array","items":{"type":"object"}}},"required":["action"]}},
        {"name":"figma_eval","description":"Выполняет JavaScript Plugin API внутри Figma (async, доступен объект figma, результат через return). Для всего, чего нет в других инструментах.","inputSchema":{"type":"object","properties":{"code":{"type":"string"}},"required":["code"]}}
    ]))
}

#[tauri::command]
pub async fn figma_call(app: tauri::AppHandle, tool: String, arguments: serde_json::Value, project_root: Option<String>, cache_run: Option<String>,temporary:Option<bool>, target_file:Option<String>, roy_guard:Option<crate::roy_editor_guard::Guard>) -> Result<String, String> {
    figma_call_as(app, tool, arguments, project_root, cache_run, temporary, target_file, None, roy_guard).await
}

pub async fn figma_call_as(app: tauri::AppHandle, tool: String, arguments: serde_json::Value, project_root: Option<String>, cache_run: Option<String>,temporary:Option<bool>, target_file:Option<String>, actor:Option<String>, roy_guard:Option<crate::roy_editor_guard::Guard>) -> Result<String, String> {
    ensure_started()?;
    if !plugin_alive() {
        return Err("Плагин StreamXR Bridge не запущен в Figma. Откройте файл и запустите Plugins -> Development -> StreamXR Bridge.".to_string());
    }
    let gate_action = arguments.get("action").and_then(|v| v.as_str());
    let declared_actor = crate::core_gate::resolve_external_actor(actor.as_deref());
    crate::core_gate::authorize(&app, &declared_actor, &tool, gate_action)?;
    if let Some(guard) = &roy_guard { guard.check()?; }
    let id = {
        let mut g = st().lock().unwrap();
        if g.updating {return Err(UPDATE_BUSY.into());}
        let exam = matches!(tool.as_str(),"figma_exam_capabilities" | "figma_exam_apply" | "figma_exam_resize" | "figma_exam_update_variable" | "figma_exam_observe");
        let target = if exam {
            let key = arguments.get("file_key").and_then(|v| v.as_str()).ok_or("Не указан файл учебной попытки.")?;
            g.client_for_file(key,true)?
        } else if let Some(target) = target_file.as_deref() { g.client_for_file(target,false)? } else { None };
        g.seq += 1;
        let id = g.seq;
        let cmd = serde_json::json!({"tool": tool, "args": arguments}).to_string();
        g.timing.insert(id, (tool.clone(), Instant::now(), None));
        if let Some(guard) = roy_guard { g.roy_guards.insert(id, guard); }
        g.queue.push_back((id, cmd, target));
        JOB_READY.notify_all();
        id
    };
    let tid = id;
    let is_probe = tool == "figma_session" || tool == "figma_info";
    let rendering = tool == "figma_render_asis";
    let waited = tauri::async_runtime::spawn_blocking(move || -> Result<(bool, String), String> {
        let timeout = Duration::from_secs(if is_probe { 7 } else if rendering { 240 } else { 90 });
        let (mut state, _) = RESULT_READY.wait_timeout_while(st().lock().unwrap(), timeout, |s| !s.results.contains_key(&tid)).unwrap();
        let dispatched = state.dispatched.remove(&tid).is_some();
        if let Some(result) = state.results.remove(&tid) { return Ok(result); }
        state.timing.remove(&tid);
        state.roy_guards.remove(&tid);
        state.queue.retain(|(q, _, _)| *q != tid);
        Err(if dispatched {
            "Плагин Figma получил команду, но не вернул результат. Перед повторной записью проверьте фактическое состояние документа."
        } else {
            "Плагин Figma не забрал команду из очереди. Проверьте активный экземпляр StreamXR Bridge."
        }.to_string())
    })
    .await
    .map_err(|e| e.to_string())??;
    let (ok, data) = waited;
    if !ok { return Err(data); }
    if tool == "figma_shot" {
        let v: serde_json::Value = serde_json::from_str(&data).unwrap_or(serde_json::Value::Null);
        let bytes: Vec<u8> = v.get("b64").and_then(|x| x.as_str()).map(b64).unwrap_or_default();
        if bytes.is_empty() { return Err("Плагин не вернул изображение.".to_string()); }
        let dir = crate::files::project_png_dir(&app, project_root.as_deref().unwrap_or(""), true)?;
        std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
        let raw_name = v.get("name").and_then(|x| x.as_str()).unwrap_or("frame");
        let name: String = raw_name.chars().map(|c| if c.is_alphanumeric() { c } else { '_' }).take(40).collect();
        let prefix=crate::screen::cache_prefix("asis_b295_",cache_run.as_deref())?.unwrap_or_else(|| if temporary==Some(true) {"asis_work".to_owned()} else {name});
        let p = dir.join(format!("{}_{}.png", prefix, uuid::Uuid::new_v4().simple()));
        std::fs::OpenOptions::new().write(true).create_new(true).open(&p)
            .and_then(|mut out| out.write_all(&bytes)).map_err(|e| e.to_string())?;
        return Ok(format!("PNG сохранён: {} ({} байт)", p.to_string_lossy(), bytes.len()));
    }
    Ok(data)
}
