//! Обнаружение редакторов в Windows и локальные реле их мостов.
//! Пути установок не хранятся: они читаются из реестра uninstall, каталогов
//! программ на всех дисках и PATH. В конфигурации остаются только имена файлов
//! и схема запуска, поэтому находится любой редактор, а подключается тот, у кого есть мост.
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::{Mutex, OnceLock};
use std::time::{SystemTime, UNIX_EPOCH};

pub const BLENDER_PORT: u16 = 8767;
pub const UE_PORT: u16 = 8768;
const HEADER_END: [u8; 4] = [13, 10, 13, 10];

const UNINSTALL_PS: &str = r#"try { [Console]::OutputEncoding=[Text.UTF8Encoding]::new() } catch {}; Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue | Where-Object DisplayName | Select-Object DisplayName,DisplayVersion,InstallLocation,DisplayIcon | ConvertTo-Json -Compress -Depth 3"#;
#[derive(Clone, Debug, PartialEq)]
pub struct Found {
    pub editor: String,
    pub exe: PathBuf,
    pub version: String,
    pub origin: String,
}

/// Конфигурация мостов: имена файлов и схема запуска. Путей установки здесь нет.
pub fn known_editors() -> Vec<Value> {
    let mut list: Vec<Value> = serde_json::from_str(r#"[
      {"id":"figma","name":"Figma Desktop","exe_names":["Figma.exe"],"exe_rel":[],"launch":[],"bridge":"","port":8765,
       "download":"https://www.figma.com/downloads/","vendor":"Figma",
       "tools":["figma_session","figma_tree","figma_capabilities","figma_design_context","figma_token_snapshot","figma_create","figma_update"],
       "write_tools":["figma_create","figma_update"]},
      {"id":"blender","name":"Blender","exe_names":["blender.exe"],"exe_rel":[],"launch":["--python","{bridge}"],"bridge":"blender-bridge/init_blender.py","port":8767,
       "download":"https://www.blender.org/download/","vendor":"Blender Foundation",
       "tools":["blender_session","blender_tree","blender_object_info","blender_create","blender_tank","blender_assembly","blender_save_copy","blender_update","blender_delete","blender_material","blender_modifier","blender_animation","blender_render","blender_export","blender_collection","blender_shade","blender_apply","blender_stats","blender_select"],
       "write_tools":["blender_create","blender_tank","blender_assembly","blender_save_copy","blender_update","blender_delete","blender_material","blender_modifier","blender_animation","blender_render","blender_export","blender_collection","blender_shade","blender_apply","blender_select"]},
      {"id":"unreal","name":"Unreal Engine","exe_names":["UnrealEditor.exe"],"exe_rel":["Engine/Binaries/Win64/UnrealEditor.exe"],"launch":["-ExecutePythonScript={bridge}"],"bridge":"unreal-bridge/init_unreal.py","port":8768,
       "download":"https://www.unrealengine.com/download","vendor":"Epic Games",
       "tools":["ue_create_widget","ue_guide","ue_api","ue_blueprint","ue_dependencies","ue_play_state","ue_session","ue_tree","ue_actor_info","ue_spawn","ue_update","ue_delete","ue_asset_list","ue_asset_import","ue_material","ue_mesh_info","ue_level","ue_sequence","ue_render","ue_lighting","ue_telemetry","ue_pie","ue_select"],
       "write_tools":["ue_create_widget","ue_spawn","ue_update","ue_delete","ue_asset_import","ue_material","ue_level","ue_sequence","ue_render","ue_lighting","ue_telemetry","ue_pie","ue_select"]}
    ]"#).expect("конфигурация плагинов повреждена");
    if let Some(path) = registry_file() {
        if let Ok(raw) = std::fs::read_to_string(&path) {
            if let Ok(Value::Array(extra)) = serde_json::from_str::<Value>(&raw) {
                for item in extra {
                    let id = item.get("id").and_then(|v| v.as_str()).unwrap_or("").to_string();
                    if id.is_empty() { continue; }
                    match list.iter_mut().find(|e| e["id"].as_str() == Some(id.as_str())) {
                        Some(existing) => {
                            if let (Some(base), Some(add)) = (existing.as_object_mut(), item.as_object()) {
                                for (k, v) in add {
                                    // Profile metadata must not admit executable plugin extensions
                                    // or reclassify a built-in Blender write as a read.
                                    if id == "blender" && matches!(k.as_str(), "tools" | "write_tools") { continue; }
                                    base.insert(k.clone(), v.clone());
                                }
                            }
                        }
                        None => list.push(item),
                    }
                }
            }
        }
    }
    list
}

fn editor_profile() -> Option<PathBuf> {
    crate::data_dir_override().or_else(|| Some(std::env::current_exe().ok()?.parent()?.join("data/profile")))
}

fn registry_file() -> Option<PathBuf> {
    Some(editor_profile()?.join("stream-core/editors/plugins.json"))
}

fn exe_name(p: &Path) -> String {
    p.file_name().map(|n| n.to_string_lossy().to_lowercase()).unwrap_or_default()
}

pub fn matches_known(name: &str) -> Option<String> {
    let low = name.to_lowercase();
    known_editors().into_iter().find_map(|e| {
        let names = e["exe_names"].as_array().cloned().unwrap_or_default();
        let hit = names.iter().any(|n| n.as_str().map(|s| s.to_lowercase()) == Some(low.clone()));
        if hit { Some(e["id"].as_str().unwrap_or("").to_string()) } else { None }
    })
}

pub fn program_roots() -> Vec<PathBuf> {
    let mut out = Vec::new();
    for letter in b'A'..=b'Z' {
        let drive = PathBuf::from(format!("{}:\\", letter as char));
        if !drive.is_dir() { continue; }
        for sub in ["Program Files", "Program Files (x86)", "Programs"] {
            out.push(drive.join(sub));
        }
    }
    out
}

pub fn user_roots() -> Vec<PathBuf> {
    let mut out = Vec::new();
    for key in ["LOCALAPPDATA", "APPDATA"] {
        if let Ok(dir) = std::env::var(key) {
            let base = PathBuf::from(dir);
            out.push(base.join("Programs"));
            out.push(base);
        }
    }
    out
}

pub fn newer(a: &str, b: &str) -> bool {
    let parse = |s: &str| -> Vec<u64> {
        s.split('.').map(|p| p.chars().take_while(|c| c.is_ascii_digit()).collect::<String>())
            .map(|p| p.parse::<u64>().unwrap_or(0)).collect()
    };
    let (x, y) = (parse(a), parse(b));
    for i in 0..x.len().max(y.len()) {
        let (l, r) = (x.get(i).copied().unwrap_or(0), y.get(i).copied().unwrap_or(0));
        if l != r { return l > r; }
    }
    false
}

pub fn name_index() -> BTreeMap<String, String> {
    let mut map = BTreeMap::new();
    for editor in known_editors() {
        let id = editor["id"].as_str().unwrap_or("").to_string();
        for name in editor["exe_names"].as_array().cloned().unwrap_or_default() {
            if let Some(text) = name.as_str() { map.insert(text.to_lowercase(), id.clone()); }
        }
    }
    map
}

pub fn scan_dirs(roots: &[PathBuf], depth: u32) -> Vec<PathBuf> {
    let index = name_index();
    let mut out = Vec::new();
    let mut budget: u32 = 120000;
    fn walk(dir: &Path, depth: u32, index: &BTreeMap<String, String>, out: &mut Vec<PathBuf>, budget: &mut u32) {
        if depth == 0 || *budget == 0 { return; }
        let entries = match std::fs::read_dir(dir) { Ok(e) => e, Err(_) => return };
        for entry in entries.flatten() {
            if *budget == 0 { return; }
            *budget -= 1;
            let path = entry.path();
            let Ok(kind) = entry.file_type() else { continue; };
            if kind.is_symlink() { continue; }
            if kind.is_dir() { walk(&path, depth - 1, index, out, budget); }
            else if index.contains_key(&exe_name(&path)) { out.push(path); }
        }
    }
    for root in roots { walk(root, depth, &index, &mut out, &mut budget); }
    out
}

pub fn scan_path_env() -> Vec<PathBuf> {
    let index = name_index();
    let mut out = Vec::new();
    let path = match std::env::var("PATH") { Ok(v) => v, Err(_) => return out };
    for dir in std::env::split_paths(&path) {
        if !dir.is_dir() { continue; }
        if let Ok(entries) = std::fs::read_dir(&dir) {
            for entry in entries.flatten() {
                let p = entry.path();
                if p.is_file() && index.contains_key(&exe_name(&p)) { out.push(p); }
            }
        }
    }
    out
}

pub fn parse_uninstall(text: &str) -> Vec<(String, String, String, String)> {
    let value: Value = match serde_json::from_str(text.trim()) { Ok(v) => v, Err(_) => return Vec::new() };
    let rows: Vec<Value> = if value.is_array() { value.as_array().cloned().unwrap_or_default() } else { vec![value] };
    let pick = |row: &Value, keys: &[&str]| -> String {
        for key in keys {
            if let Some(found) = row.get(*key).and_then(|v| v.as_str()) {
                if !found.trim().is_empty() { return found.trim().to_string(); }
            }
        }
        String::new()
    };
    let mut out = Vec::new();
    for row in rows {
        let name = pick(&row, &["DisplayName", "name"]);
        if name.is_empty() { continue; }
        let version = pick(&row, &["DisplayVersion", "version"]);
        let location = pick(&row, &["InstallLocation", "location"]);
        let icon = pick(&row, &["DisplayIcon", "icon"]);
        out.push((name, location, icon, version));
    }
    out
}

/// PowerShell без окна, без интерактивных вопросов и с предельным временем.
/// Закрытый stdin и -NonInteractive исключают вечное ожидание ввода.
fn ps_hidden(script: &str) -> Result<String, String> {
    let path = std::env::temp_dir().join(format!("sx-ps-{}.ps1", now_ms()));
    let mut bytes: Vec<u8> = vec![0xEF, 0xBB, 0xBF];
    bytes.extend_from_slice(script.as_bytes());
    std::fs::write(&path, bytes).map_err(|e| format!("Не удалось записать скрипт: {e}"))?;
    let mut cmd = Command::new("powershell");
    cmd.args(["-NoProfile", "-NonInteractive", "-NoLogo", "-ExecutionPolicy", "Bypass", "-File"])
        .arg(&path)
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000);
    }
    let mut child = cmd.spawn().map_err(|e| format!("PowerShell не запустился: {e}"))?;
    let mut out_pipe = child.stdout.take();
    let mut err_pipe = child.stderr.take();
    let out_reader = std::thread::spawn(move || {
        let mut buf: Vec<u8> = Vec::new();
        if let Some(p) = out_pipe.as_mut() { let _ = std::io::Read::read_to_end(p, &mut buf); }
        buf
    });
    let err_reader = std::thread::spawn(move || {
        let mut buf: Vec<u8> = Vec::new();
        if let Some(p) = err_pipe.as_mut() { let _ = std::io::Read::read_to_end(p, &mut buf); }
        buf
    });
    let started = std::time::Instant::now();
    let mut finished = false;
    loop {
        match child.try_wait() {
            Ok(Some(_)) => { finished = true; break; }
            Ok(None) => {
                if started.elapsed().as_secs() > 60 { let _ = child.kill(); break; }
                std::thread::sleep(std::time::Duration::from_millis(30));
            }
            Err(e) => {
                let _ = std::fs::remove_file(&path);
                return Err(format!("PowerShell не опросился: {e}"));
            }
        }
    }
    let out = out_reader.join().unwrap_or_default();
    let _ = err_reader.join();
    let _ = std::fs::remove_file(&path);
    if !finished { return Err("PowerShell не ответил за 60 с".to_string()); }
    Ok(String::from_utf8_lossy(&out).to_string())
}
pub fn uninstall_entries() -> Vec<(String, String, String, String)> {
    let outcome = ps_hidden(UNINSTALL_PS);
    let rows = match &outcome { Ok(text) => parse_uninstall(text), Err(_) => Vec::new() };
    if let Some(path) = discovery_file() {
        if let Some(dir) = path.parent() {
            let note = match &outcome {
                Ok(text) => format!("ok символов={} записей={}", text.len(), rows.len()),
                Err(e) => format!("ОШИБКА {e}"),
            };
            let _ = std::fs::write(dir.join("uninstall-log.txt"), format!("{} {}", now_ms(), note));
        }
    }
    rows
}

fn version_from(path: &Path, fallback: &str) -> String {
    for ancestor in path.ancestors().skip(1).take(5) {
        let name = ancestor.file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default();
        for token in name.split(|c: char| !c.is_ascii_digit() && c != '.') {
            let parts: Vec<&str> = token.split('.').collect();
            if parts.len() < 2 { continue; }
            if parts.iter().all(|p| !p.is_empty() && p.chars().all(|c| c.is_ascii_digit())) {
                return token.to_string();
            }
        }
    }
    fallback.to_string()
}

fn discovery_file() -> Option<PathBuf> {
    if let Some(dir) = crate::data_dir_override() { return Some(dir.join("discovery.json")); }
    let exe = std::env::current_exe().ok()?;
    Some(exe.parent()?.join("data").join("discovery.json"))
}

fn load_disk_discovery() -> Option<Vec<Found>> {
    let path = discovery_file()?;
    let text = std::fs::read_to_string(path).ok()?;
    let value: Value = serde_json::from_str(&text).ok()?;
    let at = value["at"].as_u64()?;
    if now_ms().saturating_sub(at) > 86_400_000 { return None; }
    let rows = value["editors"].as_array()?;
    let mut out = Vec::new();
    for row in rows {
        out.push(Found {
            editor: row["editor"].as_str()?.to_string(),
            exe: PathBuf::from(row["exe"].as_str()?),
            version: row["version"].as_str().unwrap_or("").to_string(),
            origin: row["origin"].as_str().unwrap_or("disk").to_string(),
        });
    }
    if out.is_empty() { None } else { Some(out) }
}

fn save_disk_discovery(list: &[Found]) {
    let path = match discovery_file() { Some(p) => p, None => return };
    if let Some(dir) = path.parent() { let _ = std::fs::create_dir_all(dir); }
    let rows: Vec<Value> = list.iter().map(|f| json!({
        "editor": f.editor, "exe": f.exe.to_string_lossy(), "version": f.version, "origin": f.origin,
    })).collect();
    let payload = json!({"at": now_ms(), "editors": rows}).to_string();
    let outcome = std::fs::write(&path, payload);
    let note = match &outcome {
        Ok(()) => format!("ok {} байт", std::fs::metadata(&path).map(|m| m.len()).unwrap_or(0)),
        Err(e) => format!("ОШИБКА {e}"),
    };
    if let Some(dir) = path.parent() {
        let _ = std::fs::write(dir.join("discovery-log.txt"),
            format!("{} путь={} записей={} итог={}", now_ms(), path.to_string_lossy(), list.len(), note));
    }
}
fn discovery_cache() -> &'static Mutex<Option<(u64, Vec<Found>)>> {
    static CELL: OnceLock<Mutex<Option<(u64, Vec<Found>)>>> = OnceLock::new();
    CELL.get_or_init(|| Mutex::new(None))
}

const DISCOVERY_TTL_MS: u64 = 3600000;

pub fn discovery_age_ms() -> Option<u64> {
    discovery_cache().lock().unwrap_or_else(|e| e.into_inner())
        .as_ref().map(|(at, _)| now_ms().saturating_sub(*at))
}

fn push_found(found: &mut BTreeMap<String, Found>, exe: PathBuf, origin: &str, version: &str) {
    if let Some(id) = matches_known(&exe_name(&exe)) {
        if exe.is_file() {
            let ver = version_from(&exe, version);
            let replace = match found.get(&id) { Some(old) => newer(&ver, &old.version), None => true };
            if replace {
                found.insert(id.clone(), Found { editor: id, exe, version: ver, origin: origin.to_string() });
            }
        }
    }
}

fn all_known_found(found: &BTreeMap<String, Found>) -> bool {
    known_editors().iter().all(|e| found.contains_key(e["id"].as_str().unwrap_or("")))
}

fn discover_uncached() -> Vec<Found> {
    let mut found: BTreeMap<String, Found> = BTreeMap::new();
    for (_name, location, icon, version) in uninstall_entries() {
        let icon_path = PathBuf::from(icon.split(',').next().unwrap_or(""));
        if !icon.is_empty() { push_found(&mut found, icon_path, "uninstall", &version); }
        let loc = PathBuf::from(location.trim());
        if loc.is_dir() {
            for editor in known_editors() {
                for rel in editor["exe_rel"].as_array().cloned().unwrap_or_default() {
                    push_found(&mut found, loc.join(rel.as_str().unwrap_or("")), "uninstall", &version);
                }
                for n in editor["exe_names"].as_array().cloned().unwrap_or_default() {
                    push_found(&mut found, loc.join(n.as_str().unwrap_or("")), "uninstall", &version);
                }
            }
            if !all_known_found(&found) {
                for exe in scan_dirs(&[loc], 6) { push_found(&mut found, exe, "uninstall-tree", &version); }
            }
        }
    }
    for exe in scan_path_env() { push_found(&mut found, exe, "path", ""); }
    if !all_known_found(&found) {
        for exe in scan_dirs(&program_roots(), 6) { push_found(&mut found, exe, "program-dirs", ""); }
    }
    if !all_known_found(&found) {
        for exe in scan_dirs(&user_roots(), 3) { push_found(&mut found, exe, "user-dirs", ""); }
    }
    let mut out: Vec<Found> = found.into_values().collect();
    out.sort_by(|a, b| a.editor.cmp(&b.editor));
    out
}

pub fn discover() -> Vec<Found> {
    {
        let guard = discovery_cache().lock().unwrap_or_else(|e| e.into_inner());
        if let Some((at, list)) = guard.as_ref() {
            if now_ms().saturating_sub(*at) < DISCOVERY_TTL_MS { return list.clone(); }
        }
    }
    if let Some(list) = load_disk_discovery() {
        *discovery_cache().lock().unwrap_or_else(|e| e.into_inner()) = Some((now_ms(), list.clone()));
        return list;
    }
    let mut guard = discovery_cache().lock().unwrap_or_else(|e| e.into_inner());
    // Another caller may have finished discovery during our disk-cache lookup.
    if let Some((at, list)) = guard.as_ref() {
        if now_ms().saturating_sub(*at) < DISCOVERY_TTL_MS { return list.clone(); }
    }
    let fresh = discover_uncached();
    save_disk_discovery(&fresh);
    *guard = Some((now_ms(), fresh.clone()));
    fresh
}

pub fn refresh_discovery() -> Vec<Found> {
    if let Some(path) = discovery_file() { let _ = std::fs::remove_file(path); }
    *discovery_cache().lock().unwrap_or_else(|e| e.into_inner()) = None;
    discover()
}

pub fn launch_plan(item: &Found, bridge_root: &Path) -> Option<(PathBuf, Vec<String>)> {
    let editor = known_editors().into_iter().find(|e| e["id"].as_str() == Some(item.editor.as_str()))?;
    let bridge = editor["bridge"].as_str().unwrap_or("");
    if bridge.is_empty() { return None; }
    let script = bridge_root.join(bridge);
    if !script.is_file() { return None; }
    let args = launch_arguments(&editor, &script);
    Some((item.exe.clone(), args))
}

fn launch_arguments(config: &Value, script: &Path) -> Vec<String> {
    // Unreal interprets backslash escapes in the Python script argument.
    let script = script.to_string_lossy().replace('\\', "/");
    config["launch"].as_array().into_iter().flatten()
        .filter_map(Value::as_str).map(|arg| arg.replace("{bridge}", &script)).collect()
}

#[derive(Default)]
struct Session {
    dedicated: bool, editor: String, last_seen: u64, queue: Vec<Value>,
    results: BTreeMap<String, Value>, tools: Vec<String>, in_flight: Vec<(String, String)>,
    last_receipt: Option<Value>, roy_guards: BTreeMap<String, crate::roy_editor_guard::Guard>,
}

impl Session {
    fn dispatch(&mut self) -> Vec<Value> {
        let mut commands = std::mem::take(&mut self.queue);
        commands.retain(|cmd| {
            if let Some(id) = cmd["id"].as_str() {
                if let Some(guard) = self.roy_guards.remove(id) {
                    if let Err(error) = guard.check() {
                        self.results.insert(id.to_owned(), json!({"ok":false,"error":error}));
                        return false;
                    }
                }
            }
            true
        });
        for command in &commands {
            if let (Some(id), Some(tool)) = (command["id"].as_str(), command["tool"].as_str()) {
                if !id.starts_with("harvest-") {
                    self.in_flight.push((id.to_owned(), tool.to_owned()));
                }
            }
        }
        self.last_seen = now_ms();
        commands
    }

    fn receive(&mut self, id: String, payload: Value) {
        self.last_seen = now_ms();
        if let Some(index) = self.in_flight.iter().position(|(sent, _)| sent == &id) {
            let (_, tool) = self.in_flight.remove(index);
            self.last_receipt = Some(json!({"tool": tool, "ok": payload["ok"].as_bool(),
                "at": self.last_seen, "ms": payload["ms"].as_u64()}));
        }
        self.results.insert(id, payload);
    }

    fn activity(&self) -> Value {
        let queued = self.queue.iter().find(|q| q["id"].as_str().is_some_and(|id| !id.starts_with("harvest-")));
        json!({"sent": self.in_flight.first().map(|(_, tool)| tool),
            "queued": queued.and_then(|q| q["tool"].as_str()), "last": self.last_receipt})
    }
}

fn sessions() -> &'static Mutex<BTreeMap<String, Session>> {
    static CELL: OnceLock<Mutex<BTreeMap<String, Session>>> = OnceLock::new();
    CELL.get_or_init(|| Mutex::new(BTreeMap::new()))
}

fn now_ms() -> u64 { SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_millis() as u64).unwrap_or(0) }

fn store() -> std::sync::MutexGuard<'static, BTreeMap<String, Session>> {
    sessions().lock().unwrap_or_else(|e| e.into_inner())
}

fn relay_secret() -> &'static str {
    static CELL: OnceLock<String> = OnceLock::new();
    CELL.get_or_init(|| {
        use std::hash::{BuildHasher, Hasher};
        let a = std::collections::hash_map::RandomState::new().build_hasher().finish();
        let b = std::collections::hash_map::RandomState::new().build_hasher().finish();
        format!("{:016x}{:016x}{:016x}", a, b, now_ms())
    })
}

fn supplied_token(payload: &Value, query: &str) -> String {
    let body = payload.get("token").and_then(|v| v.as_str()).unwrap_or("");
    if !body.is_empty() { return body.to_string(); }
    query.split('&').find_map(|kv| kv.strip_prefix("token=")).unwrap_or("").to_string()
}

/// Наблюдение из редактора ложится в ядро: плагин остаётся инструментом, знания живут здесь.
fn note_observation(editor: &str, data: &Value) {
    let Some(profile) = editor_profile() else { return; };
    let base = profile.join("stream-core").join("editors").join(editor);
    let _ = std::fs::create_dir_all(&base);
    let path = base.join("observations.json");
    let mut list: Vec<Value> = std::fs::read_to_string(&path).ok()
        .and_then(|text| serde_json::from_str::<Value>(&text).ok())
        .and_then(|v| v.get("observations").and_then(|a| a.as_array()).cloned())
        .unwrap_or_default();
    list.push(json!({"at": now_ms(), "editor": editor, "data": data}));
    let keep = 400usize;
    if list.len() > keep { list = list.split_off(list.len() - keep); }
    let _ = std::fs::write(&path, serde_json::to_vec_pretty(&json!({"observations": list})).unwrap_or_default());
}

/// Ядро само спрашивает состояние сцены, если давно не спрашивало.
fn harvest_due(editor: &str) -> bool {
    static LAST: OnceLock<Mutex<BTreeMap<String, u64>>> = OnceLock::new();
    let map = LAST.get_or_init(|| Mutex::new(BTreeMap::new()));
    let mut g = match map.lock() { Ok(v) => v, Err(_) => return false };
    let now = now_ms();
    let prev = g.get(editor).copied().unwrap_or(0);
    if now.saturating_sub(prev) < 45000 { return false; }
    g.insert(editor.to_string(), now);
    true
}
// The token authenticates a relay connection. It never grants operator rights.
static RELAY_APP: OnceLock<tauri::AppHandle> = OnceLock::new();

pub fn route(editor: &str, method: &str, path: &str, body: &str) -> String {
    route_checked(editor, method, path, body, |tool, action| {
        let app = RELAY_APP.get().ok_or("Шлюз прав реле не запущен")?;
        crate::core_gate::authorize(app, "app-agent", tool, action)
    })
}

fn enqueue_relay(
    editor: &str, sid: &str, payload: &Value,
    authorize: impl FnOnce(&str, Option<&str>) -> Result<(), String>,
) -> Result<(), String> {
    let tool = payload["tool"].as_str().ok_or("Нужно имя инструмента")?;
    let id = payload["id"].as_str().filter(|id| !id.trim().is_empty() && !id.starts_with("harvest-"))
        .ok_or("Нужен идентификатор команды")?;
    let args = payload.get("arguments").cloned().unwrap_or_else(|| json!({}));
    if !args.is_object() { return Err("Аргументы должны быть объектом".into()); }
    let action = editor_action(editor, tool)?;
    // The HTTP endpoint has no project-bound output directory or deletion confirmation.
    // Files and destructive changes must use their dedicated desktop workflows.
    if matches!(tool, "blender_delete" | "blender_save_copy" | "blender_export" | "blender_render") {
        return Err("Для операции нужен контролируемый вызов из приложения".into());
    }
    authorize(tool, action)?;
    let mut sessions = store();
    let session = sessions.get_mut(sid).filter(|s| s.editor == editor && !s.dedicated
        && now_ms().saturating_sub(s.last_seen) < 30_000)
        .ok_or("Нет активной сессии для этой команды")?;
    if !session.tools.iter().any(|name| name == tool) {
        return Err(format!("Сессия не предоставляет {tool}"));
    }
    // Forward just the wire contract. Caller-provided actor/permissions have no effect.
    session.queue.push(json!({"session":sid,"id":id,"tool":tool,"arguments":args}));
    Ok(())
}

fn route_checked(
    editor: &str, method: &str, path: &str, body: &str,
    authorize: impl FnOnce(&str, Option<&str>) -> Result<(), String>,
) -> String {
    let (part, query) = path.split_once('?').unwrap_or((path, ""));
    let mut payload: Value = serde_json::from_str(body).unwrap_or_else(|_| json!({}));
    let mut sid = payload.get("session").and_then(|v| v.as_str()).unwrap_or("").to_string();
    if sid.is_empty() { sid = query.split('&').find_map(|kv| kv.strip_prefix("session=")).unwrap_or("").to_string(); }
    if part != "/ping" && supplied_token(&payload, query) != relay_secret() {
        return json!({"error": "нет допуска к реле"}).to_string();
    }
    if let Some(fields) = payload.as_object_mut() {
        fields.remove("token");
    }
    match (method, part) {
        ("POST", "/disconnect") => {
            let mut sessions = store();
            if sessions.get(&sid).is_some_and(|s| s.editor == editor) {
                sessions.remove(&sid);
            }
            json!({"disconnected": true}).to_string()
        }
        ("GET", "/ping") => json!({"ok": true, "editor": editor}).to_string(),
        ("POST", "/hello") => {
            if payload.get("editor").and_then(|v| v.as_str()) != Some(editor) {
                return json!({"error": "реле другого редактора"}).to_string();
            }
            let id = format!("{}-{}", editor, uuid::Uuid::new_v4());
            let declared_tools: Vec<String> = payload.get("tools").and_then(|v| v.as_array())
                .map(|a| a.iter().filter_map(|x| x.as_str().map(|s| s.to_string())).collect())
                .unwrap_or_default();
            store().insert(id.clone(), Session { dedicated: payload["dedicated"] == true, editor: editor.into(), last_seen: now_ms(), tools: declared_tools, ..Default::default() });
            json!({"session": id, "poll_interval": 1}).to_string()
        }
        ("GET", "/poll") => match store().get_mut(&sid) {
            Some(s) if s.editor == editor => { json!({"commands": s.dispatch()}).to_string() }
            _ => json!({"error": "неизвестная сессия"}).to_string(),
        },
        ("POST", "/result") => {
            let id = payload.get("id").and_then(|v| v.as_str()).unwrap_or("").to_string();
            let dedicated = store().get(&sid).filter(|s|s.editor==editor).map(|s|s.dedicated);
            if let (Some(scoped),Some(data)) = (dedicated,payload.get("data")) {
                if scoped { note_observation(editor,&json!({"tool":payload["tool"],"ok":payload["ok"],"ms":payload["ms"]})); }
                else { note_observation(editor,data); }
            }
            match store().get_mut(&sid) {
                Some(s) if s.editor == editor && !id.is_empty() => { s.receive(id, payload.clone()); json!({"accepted": true}).to_string() }
                _ => json!({"error": "неизвестная сессия"}).to_string(),
            }
        }
        ("POST", "/heartbeat") => {
            let tool = if editor == "blender" { "blender_session" } else { "ue_session" };
            let can_sample = match store().get_mut(&sid) {
                Some(s) if s.editor == editor => {
                    s.last_seen = now_ms();
                    !s.dedicated && s.tools.iter().any(|t| t == tool)
                }
                _ => return json!({"error": "неизвестная сессия"}).to_string(),
            };
            // Heartbeats keep the link alive even when the owner has denied scene reads.
            if can_sample && harvest_due(editor)
                && editor_action(editor, tool).and_then(|action| authorize(tool, action)).is_ok() {
                if let Some(slot) = store().get_mut(&sid).filter(|s| s.editor == editor && !s.dedicated) {
                    slot.queue.push(json!({"id":format!("harvest-{}", now_ms()),"tool":tool,"arguments":{}}));
                }
            }
            json!({"alive": true}).to_string()
        }
        ("POST", "/enqueue") => match enqueue_relay(editor, &sid, &payload, authorize) {
            Ok(()) => json!({"queued": true}).to_string(),
            Err(reason) => json!({"error": reason}).to_string(),
        },
        _ => json!({"error": "неизвестный маршрут"}).to_string(),
    }
}

fn handle(mut stream: TcpStream, editor: &'static str) {
    let crlf = std::str::from_utf8(&[13u8, 10u8]).unwrap_or(" ");
    let mut buf = Vec::new();
    let mut tmp = [0u8; 4096];
    let header_end = loop {
        match stream.read(&mut tmp) {
            Ok(0) | Err(_) => return,
            Ok(n) => buf.extend_from_slice(&tmp[..n]),
        }
        if let Some(pos) = buf.windows(4).position(|w| w == &HEADER_END[..]) { break pos; }
        if buf.len() > 1 << 20 { return; }
    };
    let head = String::from_utf8_lossy(&buf[..header_end]).to_string();
    let mut lines = head.lines();
    let request = lines.next().unwrap_or("");
    let mut parts = request.split_whitespace();
    let method = parts.next().unwrap_or("GET").to_string();
    let path = parts.next().unwrap_or("/").to_string();
    let length: usize = lines.filter_map(|l| l.strip_prefix("Content-Length:")).next()
        .and_then(|v| v.trim().parse().ok()).unwrap_or(0);
    let mut body = buf[header_end + 4..].to_vec();
    while body.len() < length {
        match stream.read(&mut tmp) { Ok(0) | Err(_) => break, Ok(n) => body.extend_from_slice(&tmp[..n]) }
    }
    let answer = if editor == "unreal" && path.split('?').next() == Some("/enqueue") {
        json!({"error": "Команды Unreal назначает ядро СТРИМа"}).to_string()
    } else {
        route(editor, &method, &path, &String::from_utf8_lossy(&body))
    };
    let head_out = format!("HTTP/1.1 200 OK{c}Content-Type: application/json; charset=utf-8{c}Content-Length: {n}{c}Connection: close{c}{c}",
        c = crlf, n = answer.len());
    let _ = stream.write_all(head_out.as_bytes());
    let _ = stream.write_all(answer.as_bytes());
}

fn serve(editor: &'static str, port: u16) {
    let listener = match TcpListener::bind(("127.0.0.1", port)) {
        Ok(l) => l,
        Err(error) => { eprintln!("реле {editor} не поднялось: {error}"); return; }
    };
    serve_listener(editor, listener);
}

fn serve_listener(editor: &'static str, listener: TcpListener) {
    for stream in listener.incoming().flatten() {
        std::thread::spawn(move || handle(stream, editor));
    }
}


/// Допуск лежит в данных установки: плагин читает его и при самостоятельном запуске редактора.
fn write_token_file() {
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            let data = dir.join("data");
            let _ = std::fs::create_dir_all(&data);
            let _ = std::fs::write(data.join("relay-token"), relay_secret());
        }
    }
}
pub fn serve_editors(app: tauri::AppHandle) {
    let _ = RELAY_APP.set(app);
    if crate::data_dir_override().is_none() && crate::profile_suffix().is_empty() { write_token_file(); }
    std::thread::spawn(|| serve("blender", BLENDER_PORT));
    if crate::profile_suffix().is_empty() {
        std::thread::spawn(|| serve("unreal", UE_PORT));
    } else if let Err(error) = unreal_relay_port() {
        eprintln!("Реле Unreal профиля недоступно: {error}");
    }
}

fn unreal_relay_port() -> Result<u16, String> {
    if crate::profile_suffix().is_empty() { return Ok(UE_PORT); }
    static PORT: OnceLock<Result<u16, String>> = OnceLock::new();
    PORT.get_or_init(|| {
        let listener = TcpListener::bind(("127.0.0.1", 0)).map_err(|e| e.to_string())?;
        let port = listener.local_addr().map_err(|e| e.to_string())?.port();
        std::thread::spawn(move || serve_listener("unreal", listener));
        Ok(port)
    }).clone()
}

fn active_port(editor: &Value) -> u16 {
    if editor["id"] == "unreal" { unreal_relay_port().unwrap_or(0) }
    else { editor["port"].as_u64().unwrap_or(0) as u16 }
}

fn editor_command(exe: &Path, editor: &str) -> Result<Command, String> {
    let mut command = Command::new(exe);
    command.env("STREAMXR_RELAY_TOKEN", relay_secret());
    if editor == "unreal" {
        command.env("STREAMXR_UNREAL_RELAY_PORT", unreal_relay_port()?.to_string());
    }
    Ok(command)
}

/// Та же очередь и обработчик HTTP, но у изолированного теста свой временный порт.
pub(crate) fn blender_job_port() -> Result<u16, String> {
    if crate::data_dir_override().is_none() && crate::profile_suffix().is_empty() { return Ok(BLENDER_PORT); }
    static PORT: OnceLock<Result<u16,String>> = OnceLock::new();
    PORT.get_or_init(|| {
        let listener=TcpListener::bind(("127.0.0.1",0)).map_err(|e|e.to_string())?;
        let port=listener.local_addr().map_err(|e|e.to_string())?.port();
        std::thread::spawn(move || for stream in listener.incoming().flatten() { handle(stream,"blender"); });
        Ok(port)
    }).clone()
}

pub(crate) struct BlenderJob { pub sid:String, pub(crate) id:String, pub port:u16 }
impl BlenderJob {
    pub fn enqueue(app:&tauri::AppHandle,tool:&str,args:Value)->Result<Self,String>{
        if !declares("blender",tool) { return Err(format!("Инструмент не объявлен: {tool}")); }
        authorize_editor_tool(app, "blender", tool, "app-agent")?;
        let port=blender_job_port()?;
        let hello=route("blender","POST","/hello",&json!({"token":relay_secret(),"editor":"blender","tools":[tool],"dedicated":true}).to_string());
        let hello:Value=serde_json::from_str(&hello).map_err(|e|e.to_string())?;
        let sid=hello["session"].as_str().ok_or("Нет сессии Blender")?.to_owned();
        let job=Self{sid,id:uuid::Uuid::new_v4().to_string(),port};
        // Only this already-authorized core job may populate its private session.
        store().get_mut(&job.sid).filter(|s| s.dedicated && s.editor == "blender")
            .ok_or("Сессия задания Blender закрыта")?.queue.push(
                json!({"session":job.sid,"id":job.id,"tool":tool,"arguments":args}));
        Ok(job)
    }
    pub fn token(&self)->&str { relay_secret() }
    pub fn result(&self)->Result<Value,String>{
        let answer=store().get(&self.sid).and_then(|s|s.results.get(&self.id).cloned()).ok_or("Нет квитанции от плагина Blender.")?;
        if answer["ok"] != true {return Err(answer["error"].as_str().unwrap_or("Ошибка инструмента Blender").into());}
        Ok(answer["data"].clone())
    }
}
impl Drop for BlenderJob {fn drop(&mut self){store().remove(&self.sid);}}

fn ping(port: u16) -> bool { TcpStream::connect(("127.0.0.1", port)).is_ok() }

#[tauri::command]
pub fn editor_discover() -> Value {
    let found = discover();
    let rows: Vec<Value> = known_editors().iter().map(|e| {
        let id = e["id"].as_str().unwrap_or("");
        let item = found.iter().find(|f| f.editor == id);
        json!({
            "id": id,
            "port": active_port(e),
            "installed": item.is_some(),
            "exe": item.map(|f| f.exe.to_string_lossy()),
            "version": item.map(|f| f.version.clone()),
            "origin": item.map(|f| f.origin.clone()),
            "relay": ping(active_port(e)),
            "sessions": store().values().filter(|s| s.editor == id).count(),
        })
    }).collect();
    json!({"editors": rows, "found_total": found.len()})
}

#[tauri::command]
pub fn editor_launch(editor: String, bridge_root: String) -> Result<Value, String> {
    if editor == "unreal" {
        return Err("Для Unreal используйте editor_connect с файлом проекта .uproject.".into());
    }
    let item = discover().into_iter().find(|f| f.editor == editor)
        .ok_or_else(|| format!("Редактор {editor} в системе не найден"))?;
    let root = PathBuf::from(bridge_root);
    let (exe, args) = launch_plan(&item, &root).ok_or_else(|| "Для редактора нет моста или скрипта".to_string())?;
    editor_command(&exe, &editor)?.args(&args).spawn().map_err(|e| format!("Не удалось запустить {}: {e}", exe.display()))?;
    Ok(json!({"editor": editor, "exe": exe.to_string_lossy(), "args": args, "version": item.version, "origin": item.origin}))
}


fn editor_config(id: &str) -> Option<Value> {
    known_editors().into_iter().find(|e| e["id"].as_str() == Some(id))
}

pub fn is_write(editor: &str, tool: &str) -> bool {
    editor_config(editor)
        .and_then(|e| e["write_tools"].as_array().cloned())
        .map(|list| list.iter().any(|x| x.as_str() == Some(tool)))
        .unwrap_or(false)
}

pub fn declares(editor: &str, tool: &str) -> bool {
    editor_config(editor)
        .and_then(|e| e["tools"].as_array().cloned())
        .map(|list| list.iter().any(|x| x.as_str() == Some(tool)))
        .unwrap_or(false)
}

fn registry_path() -> Option<PathBuf> {
    Some(editor_profile()?.join("stream-core/editors/registry.json"))
}

/// Реестр ядра заполняется обнаружением: пути приходят из системы, не из кода.
pub fn registry_entries() -> Value {
    let found = discover();
    let editors: Vec<Value> = known_editors().iter().map(|e| {
        let id = e["id"].as_str().unwrap_or("");
        let item = found.iter().find(|f| f.editor == id);
        json!({
            "id": id,
            "name": e["name"].as_str().unwrap_or(id),
            "relayPort": e["port"],
            "plugin": e["bridge"],
            "capabilities": e["tools"],
            "acceptsCoreState": true,
            "installed": item.is_some(),
            "exe": item.map(|f| f.exe.to_string_lossy().to_string()),
            "version": item.map(|f| f.version.clone()),
            "origin": item.map(|f| f.origin.clone()),
        })
    }).collect();
    json!({"schema": 1, "editors": editors,
           "knowledgeRoot": "stream-core/editors/<editor>/observations.json",
           "principle": "Редакторный плагин — инструмент исполнения. Знания хранятся только в ядре StreamXR."})
}

pub fn sync_registry() -> Result<Value, String> {
    let value = registry_entries();
    if let Some(path) = registry_path() {
        if let Some(dir) = path.parent() { let _ = std::fs::create_dir_all(dir); }
        let bytes = serde_json::to_vec_pretty(&value).map_err(|e| e.to_string())?;
        std::fs::write(&path, bytes).map_err(|e| format!("Не удалось записать реестр редакторов: {e}"))?;
    }
    Ok(value)
}

fn session_of(editor: &str) -> Option<String> {
    freshest_session(&store(), editor)
}

fn freshest_session(sessions: &BTreeMap<String, Session>, editor: &str) -> Option<String> {
    let now = now_ms();
    sessions.iter()
        .filter(|(_, s)| !s.dedicated && s.editor == editor && now.saturating_sub(s.last_seen) < 30000)
        .max_by_key(|(_, s)| s.last_seen)
        .map(|(id, _)| id.clone())
}

fn await_answer(sid: &str, id: &str, ticks: u32) -> Option<Value> {
    for _ in 0..ticks {
        std::thread::sleep(std::time::Duration::from_millis(200));
        let got = store().get(sid).and_then(|s| s.results.get(id).cloned());
        if got.is_some() { return got; }
    }
    None
}

#[tauri::command]
pub fn editor_registry() -> Result<Value, String> { sync_registry() }

#[tauri::command]
pub fn editor_sessions() -> Value {
    let guard = store();
    let rows: Vec<Value> = guard.iter().map(|(id, s)| json!({
        "session": id, "editor": s.editor,
        "age_ms": now_ms().saturating_sub(s.last_seen),
        "queued": s.queue.len(), "answers": s.results.len(),
    })).collect();
    json!({"sessions": rows})
}

/// Проверка коннектора ядром: команда в очередь реле, ожидание ответа плагина.
#[tauri::command]
pub async fn editor_probe(editor: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let sid = match session_of(&editor) {
            Some(s) => s,
            None => return Ok(json!({"connected": false, "editor": editor,
                "reason": "Плагин не подключён к реле. Открой редактор кнопкой запуска."})),
        };
        let tool = match editor.as_str() {
            "blender" => "blender_session",
            "unreal" => "ue_session",
            _ => "figma_session",
        };
        let id = format!("probe-{}", now_ms());
        let request = json!({"token": relay_secret(), "session": sid, "id": id, "tool": tool, "arguments": {}}).to_string();
        let ack: Value = serde_json::from_str(&route(&editor, "POST", "/enqueue", &request)).map_err(|e|e.to_string())?;
        if let Some(error) = ack["error"].as_str() { return Err(error.to_owned()); }
        match await_answer(&sid, &id, 50) {
            Some(answer) => Ok(json!({"connected": true, "editor": editor, "tool": tool, "answer": answer})),
            None => Ok(json!({"connected": true, "editor": editor, "tool": tool, "timeout": true})),
        }
    }).await.map_err(|e| e.to_string())?
}

/// Исполнение инструмента редактора: право проверяет шлюз, ответ читает ядро.
fn authorize_editor_tool(app: &tauri::AppHandle, editor: &str, tool: &str, actor: &str) -> Result<(), String> {
    let action = editor_action(editor, tool)?;
    crate::core_gate::authorize(app, actor, tool, action)
}

pub(crate) fn editor_action(editor: &str, tool: &str) -> Result<Option<&'static str>, String> {
    if !declares(editor, tool) {
        return Err(format!("Редактор {editor} не объявляет инструмент {tool}"));
    }
    Ok(if is_write(editor, tool) { Some("write") } else { None })
}

fn planned_session<'a>(sessions: &'a BTreeMap<String, Session>, editor: &str, tool: &str, expected: Option<&str>, now: u64) -> Result<&'a str, String> {
    let mut live = sessions.iter().filter(|(_, s)| !s.dedicated && s.editor == editor && now.saturating_sub(s.last_seen) < 30000);
    let (id, session) = live.next().ok_or_else(|| format!("Нет активной сессии {editor}. Сначала выполните подключение отдельным шагом."))?;
    if live.next().is_some() {
        return Err(format!("Открыто несколько сессий {editor}. Оставьте одну для этого поручения."));
    }
    if expected.is_some_and(|planned| planned != id) {
        return Err(format!("Сессия {editor} изменилась после проверки плана. Повторно проверьте проект и план."));
    }
    if !session.tools.iter().any(|name| name == tool) {
        return Err(format!("Активная сессия {editor} не предоставляет {tool}"));
    }
    Ok(id)
}

#[derive(serde::Deserialize)]
pub struct EditorStep { editor: String, tool: String }

#[tauri::command]
pub fn editor_plan_sessions(app: tauri::AppHandle, steps: Vec<EditorStep>, include_revision: Option<bool>) -> Result<Value, String> {
    let (registry, fallback) = crate::core_gate::effective_registry(&app);
    let revision = crate::core_gate::policy_revision(&registry, fallback.is_some());
    for step in &steps {
        let action = editor_action(&step.editor, &step.tool)?;
        crate::core_gate::authorize_snapshot(&app, &registry, "app-agent", &step.tool, action, Some(&revision), None)?;
    }
    let sessions = store();
    let now = now_ms();
    let mut bindings = BTreeMap::new();
    for step in steps {
        let id = planned_session(&sessions, &step.editor, &step.tool, None, now)?;
        bindings.insert(step.editor, id.to_owned());
    }
    if include_revision == Some(true) {
        Ok(json!({"sessions":bindings,"policyRevision":revision}))
    } else {
        Ok(json!(bindings))
    }
}

#[tauri::command]
pub async fn editor_call(app: tauri::AppHandle, editor: String, tool: String, arguments: Value) -> Result<Value, String> {
    dispatch_editor_call(app, editor, tool, arguments, None, None, None).await
}

#[tauri::command]
pub async fn editor_call_planned(app: tauri::AppHandle, editor: String, tool: String, arguments: Value, session: String, policy_revision: Option<String>, roy_guard: Option<crate::roy_editor_guard::Guard>) -> Result<Value, String> {
    dispatch_editor_call(app, editor, tool, arguments, Some(session), policy_revision, roy_guard).await
}

fn assembly_folder(name: &str) -> Result<&str, String> {
    if name.is_empty() || name.len() > 80 || !name.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-') {
        return Err("Имя сборки должно содержать латинские буквы, цифры, дефис или подчёркивание.".into());
    }
    Ok(name)
}

fn assembly_dir(app: &tauri::AppHandle, project: &str, name: &str, category: &str) -> Result<PathBuf, String> {
    let mut dir = crate::files::drawing_directory(app, project)?;
    for part in [assembly_folder(name)?, category] {
        dir.push(part);
        match std::fs::create_dir(&dir) {
            Ok(()) => (),
            Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => (),
            Err(e) => return Err(e.to_string()),
        }
        let canonical = std::fs::canonicalize(&dir).map_err(|e|e.to_string())?;
        let root = std::fs::canonicalize(dir.parent().ok_or("Нет родительского каталога")?).map_err(|e|e.to_string())?;
        if canonical.parent() != Some(root.as_path()) || canonical.file_name() != dir.file_name() {
            return Err("Папка сборки перенаправлена.".into());
        }
        dir = crate::files::drawing_directory(app, dir.to_str().ok_or("Некорректный путь")?)?;
    }
    Ok(dir)
}

async fn dispatch_editor_call(app: tauri::AppHandle, editor: String, tool: String, arguments: Value, expected: Option<String>, planned_revision: Option<String>, roy_guard: Option<crate::roy_editor_guard::Guard>) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        // Присутствие ID сессии меняет проверку адресата, но не права инициатора.
        let actor = "app-agent";
        if let Some(expected_revision) = planned_revision.as_deref() {
            let action = editor_action(&editor, &tool)?;
            let (registry, fallback) = crate::core_gate::effective_registry(&app);
            let revision = crate::core_gate::policy_revision(&registry, fallback.is_some());
            crate::core_gate::authorize_snapshot(&app, &registry, actor, &tool, action, Some(&revision), Some(expected_revision))?;
        } else {
            authorize_editor_tool(&app, &editor, &tool, actor)?;
        }
        let mut arguments = arguments;
        if let Some(guard) = &roy_guard { guard.check()?; }
        let job_name = arguments["name"].as_str().unwrap_or("Assembly").to_owned();
        let mut source = None;
        if editor == "blender" && matches!(tool.as_str(), "blender_assembly" | "blender_export") && arguments.get("project").is_some() {
            let project = arguments["project"].as_str().ok_or("Не указана папка проекта.")?;
            let uid = uuid::Uuid::new_v4();
            if tool == "blender_assembly" {
                let folder = assembly_dir(&app, project, &job_name, "Source")?;
                source = Some(folder.join(format!("{job_name}-{uid}.assembly.json")));
                arguments.as_object_mut().unwrap().remove("project");
            } else {
                let folder = assembly_dir(&app, project, &job_name, "Exports")?;
                let ext = match arguments["format"].as_str().unwrap_or("gltf") {
                    "gltf" => "glb", "obj" => "obj", "fbx" => "fbx", "usd" => "usd",
                    _ => return Err("Неизвестный формат экспорта.".into()),
                };
                arguments["path"] = json!(folder.join(format!("{job_name}-{uid}.{ext}")));
                if ext == "glb" { arguments["options"] = json!({"export_format":"GLB"}); }
            }
        }
        let arguments = if editor == "blender" && tool == "blender_save_copy" {
            let project = arguments["project"].as_str().ok_or("Не указана папка проекта.")?;
            let directory = assembly_dir(&app, project, &job_name, "Blender")?;
            let path = directory.join(format!("{job_name}-{}.blend", uuid::Uuid::new_v4()));
            json!({"path":path})
        } else { arguments };
        let id = format!("call-{}", uuid::Uuid::new_v4());
        let sid = {
            let mut sessions = store();
            let sid = if let Some(planned) = expected.as_deref() {
                planned_session(&sessions, &editor, &tool, Some(planned), now_ms())?.to_owned()
            } else {
                freshest_session(&sessions, &editor)
                    .ok_or_else(|| format!("Плагин {editor} не подключён к реле"))?
            };
            let target = sessions.get_mut(&sid).ok_or("Сессия закрыта")?;
            if let Some(guard) = roy_guard { target.roy_guards.insert(id.clone(), guard); }
            target.queue.push(json!({"session":sid,"id":id,"tool":tool,"arguments":arguments}));
            sid
        };
        let answer = await_answer(&sid, &id, 100).ok_or_else(|| {
            if let Some(target) = store().get_mut(&sid) {
                if target.roy_guards.remove(&id).is_some() {
                    target.queue.retain(|cmd| cmd["id"].as_str() != Some(id.as_str()));
                    return format!("Плагин {editor} не забрал команду Роя. Она снята с очереди.");
                }
            }
            format!("Плагин {editor} не ответил за 20 секунд. Перед повтором проверьте состояние редактора.")
        })?;
        if answer.get("ok").and_then(|v| v.as_bool()) == Some(true) {
            let mut data = answer.get("data").cloned().unwrap_or_else(|| json!({}));
            if let Some(path) = source {
                use std::io::Write;
                let saved = (|| -> Result<(), String> {
                    let bytes = serde_json::to_vec_pretty(&arguments).map_err(|e|e.to_string())?;
                    let mut file = std::fs::OpenOptions::new().create_new(true).write(true).open(&path).map_err(|e|e.to_string())?;
                    file.write_all(&bytes).and_then(|_|file.sync_all()).map_err(|e|e.to_string())?;
                    if std::fs::read(&path).map_err(|e|e.to_string())? != bytes { return Err("Ошибка чтения JSON".into()); }
                    Ok(())
                })();
                if !data.is_object() { data = json!({"result":data}); }
                match saved {
                    Ok(()) => data["sourceFile"] = json!(path),
                    Err(error) => data["sourceError"] = json!(error),
                }
            }
            Ok(data)
        } else {
            Err(answer.get("error").and_then(|v| v.as_str()).unwrap_or("Плагин вернул ошибку").to_string())
        }
    }).await.map_err(|e| e.to_string())?
}

pub fn find_bridge_root(start: &Path) -> Option<PathBuf> {
    for ancestor in start.ancestors() {
        for candidate in [ancestor.join("resources").join("editors"), ancestor.to_path_buf()] {
            if candidate.join("blender-bridge").join("init_blender.py").is_file()
                || candidate.join("figma-bridge").join("code.js").is_file() {
                return Some(candidate);
            }
        }
    }
    None
}

pub fn bridge_root() -> Option<PathBuf> {
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            if let Some(found) = find_bridge_root(dir) { return Some(found); }
        }
    }
    if let Ok(cwd) = std::env::current_dir() {
        if let Some(found) = find_bridge_root(&cwd) { return Some(found); }
    }
    None
}

fn relay_ping(port: u16) -> Value {
    let mut stream = match TcpStream::connect(("127.0.0.1", port)) {
        Ok(s) => s,
        Err(error) => return json!({"reachable": false, "error": error.to_string()}),
    };
    let _ = stream.set_read_timeout(Some(std::time::Duration::from_millis(700)));
    let crlf = std::str::from_utf8(&[13u8, 10u8]).unwrap_or(" ");
    let request = format!("GET /ping HTTP/1.1{c}Host: 127.0.0.1{c}Connection: close{c}{c}", c = crlf);
    if stream.write_all(request.as_bytes()).is_err() { return json!({"reachable": false}); }
    let mut buf = Vec::new();
    let _ = stream.read_to_end(&mut buf);
    let text = String::from_utf8_lossy(&buf).to_string();
    let split = format!("{}{}", crlf, crlf);
    let body = text.split_once(&split).map(|(_, b)| b.to_string()).unwrap_or_default();
    let parsed: Value = serde_json::from_str(body.trim()).unwrap_or(Value::Null);
    json!({"reachable": true, "body": parsed})
}

fn fingerprint(path: &Path) -> String {
    use std::hash::{Hash, Hasher};
    match std::fs::read(path) {
        Ok(bytes) => { let mut h = std::collections::hash_map::DefaultHasher::new(); bytes.hash(&mut h); format!("{:016x}", h.finish()) }
        Err(_) => String::new(),
    }
}

fn plugin_version(editor: &str, _root: &Path) -> String {
    let read = |candidates: &[&str]| -> String {
        resolve_plugin_file(candidates).and_then(|p| std::fs::read_to_string(p).ok()).unwrap_or_default()
    };
    match editor {
        "figma" => {
            let text = read(&["figma-bridge/code.js", "figma/code.js"]);
            text.lines().find_map(|l| l.strip_prefix("const BRIDGE_RELEASE = "))
                .map(|v| v.trim().trim_matches(|c| c == '\'' || c == '"' || c == ';').to_string())
                .unwrap_or_default()
        }
        "blender" => {
            let text = read(&["blender-bridge/streamxr_blender.py"]);
            text.lines().find(|l| l.contains("\"version\""))
                .map(|l| l.chars().filter(|c| c.is_ascii_digit() || *c == '.' || *c == ' ').collect::<String>().trim().replace(' ', "."))
                .unwrap_or_default()
        }
        "unreal" => {
            let text = read(&["unreal-bridge/StreamXRBridge.uplugin"]);
            serde_json::from_str::<Value>(&text).ok()
                .and_then(|v| v["VersionName"].as_str().map(|s| s.to_string())).unwrap_or_default()
        }
        _ => String::new(),
    }
}

fn live_plugin_state(id: &str) -> (usize, Value, Vec<String>) {
    let guard = store();
    let now = now_ms();
    let live: Vec<_> = guard.values().filter(|s| s.editor == id && !s.dedicated
        && now.saturating_sub(s.last_seen) < 30_000).collect();
    let activity = match live.as_slice() { [one] => one.activity(), _ => Value::Null };
    let reported: Vec<String> = live.iter().flat_map(|s| s.tools.iter().cloned()).collect();
    (live.len(), activity, reported)
}

#[tauri::command]
pub fn plugin_activity() -> Value {
    let mut state = json!({});
    for id in ["blender", "unreal"] {
        let (sessions, activity, _) = live_plugin_state(id);
        state[id] = json!({"sessions": sessions, "connected": sessions > 0, "activity": activity});
    }
    state
}

fn plugin_contract(editor: &Value, reported: &[String]) -> Value {
    json!({
        "id": editor["id"], "relayPort": active_port(editor), "tools": editor["tools"],
        "writeTools": editor["write_tools"], "toolsReported": reported,
    })
}

pub fn plugin_contracts() -> Value {
    let rows: Vec<_> = known_editors().iter().map(|editor| {
        let (_, _, reported) = live_plugin_state(editor["id"].as_str().unwrap_or(""));
        plugin_contract(editor, &reported)
    }).collect();
    json!({ "plugins": rows })
}

pub fn plugin_manifest() -> Value {
    let found = discover();
    let root = bridge_root();
    let rows: Vec<Value> = known_editors().iter().map(|e| {
        let id = e["id"].as_str().unwrap_or("");
        let item = found.iter().find(|f| f.editor == id);
        let port = active_port(e);
        let files: Vec<Value> = plugin_file_specs(id).iter().map(|(display, candidates)| {
            let path = resolve_plugin_file(candidates);
            json!({
                "path": display,
                "present": path.is_some(),
                "resolved": path.as_ref().map(|p| p.to_string_lossy().to_string()),
                "bytes": path.as_ref().and_then(|p| std::fs::metadata(p).ok()).map(|m| m.len()).unwrap_or(0),
                "fingerprint": path.as_ref().map(|p| fingerprint(p)).unwrap_or_default(),
            })
        }).collect();
        let (sessions, activity, reported) = live_plugin_state(id);
        let expected: Vec<String> = e["tools"].as_array().cloned().unwrap_or_default()
            .iter().filter_map(|v| v.as_str().map(|s| s.to_string())).collect();
        let tools_new: Vec<String> = reported.iter().filter(|t| !expected.contains(t)).cloned().collect();
        let tools_missing: Vec<String> = if reported.is_empty() { Vec::new() }
            else { expected.iter().filter(|t| !reported.contains(t)).cloned().collect() };
        let tools_ok = !reported.is_empty() && tools_missing.is_empty();
        let mut entry = json!({
            "name": e["name"].as_str().unwrap_or(id),
            "vendor": e["vendor"],
            "download": e["download"],
            "installed": item.is_some(),
            "editorVersion": item.map(|f| f.version.clone()),
            "exe": item.map(|f| f.exe.to_string_lossy().to_string()),
            "origin": item.map(|f| f.origin.clone()),
            "pluginVersion": plugin_version(id, Path::new("")),
            "relayAlive": ping(port),
            "relayInfo": relay_ping(port),
            "sessions": sessions,
            "activity": activity,
            "connected": sessions > 0,
            "toolsNew": tools_new,
            "toolsMissing": tools_missing,
            "toolsOk": tools_ok,
            "launch": e["launch"],
            "bridgeScript": e["bridge"],
            "files": files,
        });
        if let (Some(entry), Value::Object(fields)) = (entry.as_object_mut(), plugin_contract(e, &reported)) {
            entry.extend(fields);
        }
        entry
    }).collect();
    json!({"plugins": rows, "bridgeRoot": root.map(|p| p.to_string_lossy().to_string()), "discoveryAgeMs": discovery_age_ms()})
}

#[tauri::command]
pub fn plugin_state() -> Value { plugin_manifest() }

#[tauri::command]
pub fn plugin_refresh() -> Value {
    refresh_discovery();
    let _ = sync_registry();
    plugin_manifest()
}

/// Корни поиска: упакованные мосты редакторов, упакованные плагины и дерево репозитория.
fn search_roots() -> Vec<PathBuf> {
    let mut out: Vec<PathBuf> = Vec::new();
    let mut push = |base: PathBuf| {
        for sub in ["resources/editors", "resources/plugins", ""] {
            let path = if sub.is_empty() { base.clone() } else { base.join(sub) };
            if path.is_dir() && !out.contains(&path) { out.push(path); }
        }
    };
    if let Ok(exe) = std::env::current_exe() {
        for ancestor in exe.ancestors().take(8) { push(ancestor.to_path_buf()); }
    }
    if let Ok(cwd) = std::env::current_dir() {
        for ancestor in cwd.ancestors().take(8) { push(ancestor.to_path_buf()); }
    }
    out
}

pub fn resolve_in(roots: &[PathBuf], candidates: &[&str]) -> Option<PathBuf> {
    for root in roots {
        for rel in candidates {
            let path = root.join(rel);
            if path.is_file() { return Some(path); }
        }
    }
    None
}

fn resolve_plugin_file(candidates: &[&str]) -> Option<PathBuf> {
    resolve_in(&search_roots(), candidates)
}

/// Файлы плагина: отображаемый путь и допустимые места в упаковке.
fn plugin_file_specs(editor: &str) -> Vec<(&'static str, Vec<&'static str>)> {
    match editor {
        "figma" => vec![
            ("figma-bridge/code.js", vec!["figma-bridge/code.js", "figma/code.js"]),
            ("figma-bridge/ui.html", vec!["figma-bridge/ui.html", "figma/ui.html"]),
            ("figma-bridge/manifest.json", vec!["figma-bridge/manifest.json", "figma/manifest.json"]),
        ],
        "blender" => vec![
            ("blender-bridge/streamxr_blender.py", vec!["blender-bridge/streamxr_blender.py"]),
            ("blender-bridge/init_blender.py", vec!["blender-bridge/init_blender.py"]),
        ],
        "unreal" => vec![
            ("unreal-bridge/streamxr_unreal.py", vec!["unreal-bridge/streamxr_unreal.py"]),
            ("unreal-bridge/init_unreal.py", vec!["unreal-bridge/init_unreal.py"]),
            ("unreal-bridge/StreamXRBridge.uplugin", vec!["unreal-bridge/StreamXRBridge.uplugin"]),
        ],
        _ => Vec::new(),
    }
}

/// Пульс ядра: шлюз, MCP, реле и плагины — всё замером, не описанием.
#[tauri::command]
pub fn core_pulse() -> Value {
    let registry = crate::core_gate::default_registry();
    let manifest = plugin_manifest();
    let rows = manifest["plugins"].as_array().cloned().unwrap_or_default();
    let relays: Vec<Value> = rows.iter().map(|p| json!({
        "editor": p["id"], "port": p["relayPort"], "alive": p["relayAlive"], "sessions": p["sessions"],
    })).collect();
    json!({
        "mcp": {"port": 8766, "alive": ping(8766)},
        "gate": {
            "default": registry["default"],
            "actors": registry["actors"].as_array().map(|a| a.len()).unwrap_or(0),
            "forbiddenAlways": registry["forbiddenAlways"].as_array().cloned().unwrap_or_default(),
        },
        "relays": relays,
        "plugins": {
            "total": rows.len(),
            "installed": rows.iter().filter(|p| p["installed"].as_bool() == Some(true)).count(),
        },
        "discoveryAgeMs": discovery_age_ms(),
        "bridgeRoot": manifest["bridgeRoot"],
    })
}

// Serialize the check and launch until the plugin has actually registered.
static UE_START: Mutex<()> = Mutex::new(());

#[cfg(windows)]
fn unreal_already_open(path: &str) -> Result<bool, String> {
    use std::os::windows::process::CommandExt;
    let script = r#"
$ErrorActionPreference='Stop'
$target=[IO.Path]::GetFullPath($env:SX_EXPECTED_PROJECT)
$editors=Get-CimInstance Win32_Process -Filter "Name='UnrealEditor.exe'"
foreach($editor in $editors){
  $line=$editor.CommandLine
  if(!$line){exit 2}
  if($line -match '(?:^|\s)-(game|run=|server\b)'){continue}
  if($line -match '(?:^|\s)(?:-project=)?(?:"([^"]+\.uproject)"|([^\s"]+\.uproject))(?=\s|$)'){
    $file=if($Matches[1]){$Matches[1]}else{$Matches[2]}
    if([IO.Path]::GetFullPath($file) -eq $target){exit 5}
  }
}
exit 0
"#;
    let shell = PathBuf::from(std::env::var_os("SystemRoot").ok_or("Windows недоступна")?)
        .join("System32/WindowsPowerShell/v1.0/powershell.exe");
    let status = Command::new(shell).args(["-NoProfile","-NonInteractive","-Command",script])
        .env("SX_EXPECTED_PROJECT",path).creation_flags(0x08000000)
        .status().map_err(|e| format!("Проверка окна Unreal не удалась. {e}"))?;
    match status.code() {
        Some(0) => Ok(false),
        Some(5) => Ok(true),
        _ => Err("Не удалось проверить активный проект Unreal. Повторный запуск отменён.".into()),
    }
}

/// Полное подключение редактора с диагностикой по шагам.Каждый шаг виден в ответе.
#[tauri::command]
pub async fn editor_connect(editor: String, project: Option<String>) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let _launch_guard = if editor == "unreal" {
            Some(UE_START.lock().map_err(|_| "Ошибка ожидания запуска Unreal")?)
        } else { None };
        if editor == "unreal" && live_plugin_state("unreal").0 > 1 {
            return Err("Открыто несколько сессий Unreal. Проверьте проект в редакторе.".into());
        }
        let mut steps: Vec<Value> = Vec::new();
        if let Some(live) = session_of(&editor) {
            steps.push(json!({"step":"плагин на реле","ok":true,"detail":format!("уже подключён: {live}")}));
            return confirm_connection(&editor, &live, project.as_deref(), true, steps);
        }
        let mut note = |step: &str, ok: bool, detail: String| {
            steps.push(json!({"step": step, "ok": ok, "detail": detail}));
        };
        let item = match discover().into_iter().find(|f| f.editor == editor) {
            Some(v) => v,
            None => {
                note("найти редактор", false, "Редактор не найден в реестре Windows, каталогах программ и PATH".into());
                return Ok(json!({"connected": false, "editor": editor, "steps": steps}));
            }
        };
        note("найти редактор", true, format!("{} {}", item.exe.to_string_lossy(), item.version));
        let root = match bridge_root() {
            Some(v) => v,
            None => {
                note("найти мосты", false, "Каталог resources/editors не найден рядом с приложением".into());
                return Ok(json!({"connected": false, "editor": editor, "steps": steps}));
            }
        };
        note("найти мосты", true, root.to_string_lossy().to_string());
        let cfg = match known_editors().into_iter().find(|e| e["id"].as_str() == Some(editor.as_str())) {
            Some(v) => v,
            None => { note("конфигурация", false, "Редактор не объявлен".into()); return Ok(json!({"connected": false, "steps": steps})); }
        };
        let bridge = cfg["bridge"].as_str().unwrap_or("");
        let script = root.join(bridge);
        if !script.is_file() {
            note("скрипт моста", false, format!("Нет файла {}", script.to_string_lossy()));
            return Ok(json!({"connected": false, "editor": editor, "steps": steps}));
        }
        note("скрипт моста", true, script.to_string_lossy().to_string());
        let mut args = launch_arguments(&cfg, &script);
        if editor == "unreal" {
            let path = project.clone().unwrap_or_default();
            if path.is_empty() || !Path::new(&path).is_file() {
                note("проект Unreal", false, "Unreal не запускает Python без проекта. Укажи путь к .uproject.".into());
                return Ok(json!({"connected": false, "editor": editor, "needsProject": true, "steps": steps}));
            }
            #[cfg(windows)]
            if unreal_already_open(&path)? {
                if let Some(live) = session_of(&editor) {
                    return confirm_connection(&editor, &live, project.as_deref(), true, steps);
                }
                note("ожидание моста", false, "Проект уже открыт. Дождитесь загрузки или нажмите «Переподключить» на панели СТРИМ в UE.".into());
                return Ok(json!({"connected":false,"editor":editor,"alreadyOpen":true,"steps":steps}));
            }
            note("проект Unreal", true, path.clone());
            args.insert(0, path);
        }
        let mut cmd = editor_command(&item.exe, &editor)?;
        cmd.args(&args);
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000);
        }
        let mut child = match cmd.spawn() {
            Ok(child) => { note("запуск процесса", true, format!("pid {}", child.id())); child },
            Err(error) => {
                note("запуск процесса", false, format!("{error}"));
                return Ok(json!({"connected": false, "editor": editor, "steps": steps}));
            }
        };
        let mut sid = None;
        let seconds = if editor == "unreal" { 240 } else { 90 };
        for _ in 0..seconds {
            std::thread::sleep(std::time::Duration::from_millis(1000));
            if let Some(found) = session_of(&editor) { sid = Some(found); break; }
            if let Ok(Some(status)) = child.try_wait() {
                note("процесс редактора", false, format!("Редактор завершился: {status}"));
                return Ok(json!({"connected":false,"editor":editor,"steps":steps}));
            }
        }
        let sid = match sid {
            Some(v) => v,
            None => {
                note("плагин на реле", false, format!("Не подключился за {seconds} с. Журнал: {}", plugin_log_tail(&editor)));
                return Ok(json!({"connected": false, "editor": editor, "steps": steps}));
            }
        };
        note("плагин на реле", true, sid.clone());
        confirm_connection(&editor, &sid, project.as_deref(), false, steps)
    }).await.map_err(|e| e.to_string())?
}

fn confirm_connection(editor: &str, sid: &str, project: Option<&str>, reused: bool, mut steps: Vec<Value>) -> Result<Value, String> {
        let tool = if editor == "blender" { "blender_session" } else { "ue_session" };
        let id = format!("connect-{}", uuid::Uuid::new_v4());
        let request = json!({"token": relay_secret(), "session": sid, "id": id, "tool": tool, "arguments": {}}).to_string();
        let ack: Value = serde_json::from_str(&route(&editor, "POST", "/enqueue", &request)).map_err(|e|e.to_string())?;
        if let Some(error) = ack["error"].as_str() { return Err(error.to_owned()); }
        match await_answer(&sid, &id, 60) {
            Some(answer) => {
                let mut good = answer["ok"] == true;
                steps.push(json!({"step":"ответ плагина","ok":good,"detail":answer}));
                if let Some(expected) = project.filter(|p| !p.trim().is_empty()) {
                    let reported = answer["data"][if editor == "unreal" { "project" } else { "file" }].as_str().unwrap_or("");
                    let matches = std::fs::canonicalize(expected).ok().zip(std::fs::canonicalize(reported).ok())
                        .is_some_and(|(a,b)| a == b);
                    steps.push(json!({"step":"проект редактора","ok":matches,"detail":format!("Ожидался {expected}, редактор сообщил {reported}")}));
                    good &= matches;
                }
                Ok(json!({"connected": good, "editor": editor, "session": sid, "data": answer.get("data"), "reused":reused, "steps": steps}))
            }
            None => {
                steps.push(json!({"step":"ответ плагина","ok":false,"detail":"Плагин подключён, но не ответил за 12 секунд"}));
                Ok(json!({"connected": false, "editor": editor, "steps": steps}))
            }
        }
}

const PROJECT_SKIP: [&str; 9] = ["target", "node_modules", ".git", "intermediate", "saved", "binaries", "deriveddatacache", "build", ".venv"];

pub fn safe_name(name: &str) -> bool {
    let n = name.trim();
    !n.is_empty() && n.len() <= 48 && n.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-')
}

pub fn scan_projects(roots: &[String]) -> Vec<Value> {
    let mut out: Vec<Value> = Vec::new();
    let mut budget: u32 = 60000;
    fn walk(dir: &Path, depth: u32, out: &mut Vec<Value>, budget: &mut u32) {
        if depth == 0 || *budget == 0 { return; }
        let entries = match std::fs::read_dir(dir) { Ok(e) => e, Err(_) => return };
        for entry in entries.flatten() {
            if *budget == 0 { return; }
            *budget -= 1;
            let path = entry.path();
            let name = path.file_name().map(|n| n.to_string_lossy().to_lowercase()).unwrap_or_default();
            if path.is_dir() {
                if PROJECT_SKIP.contains(&name.as_str()) { continue; }
                walk(&path, depth - 1, out, budget);
            } else if name.ends_with(".blend") || name.ends_with(".uproject") {
                let editor = if name.ends_with(".blend") { "blender" } else { "unreal" };
                out.push(json!({
                    "editor": editor,
                    "name": path.file_stem().map(|n| n.to_string_lossy().to_string()).unwrap_or_default(),
                    "path": path.to_string_lossy().to_string(),
                    "bytes": std::fs::metadata(&path).map(|m| m.len()).unwrap_or(0),
                }));
            }
        }
    }
    for root in roots {
        let path = PathBuf::from(root);
        if path.is_dir() { walk(&path, 5, &mut out, &mut budget); }
    }
    out.sort_by(|a, b| a["name"].as_str().unwrap_or("").cmp(b["name"].as_str().unwrap_or("")));
    out
}

#[tauri::command]
pub async fn editor_projects(app: tauri::AppHandle) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let roots = crate::files::granted_roots(&app);
        let projects = scan_projects(&roots);
        Ok(json!({"roots": roots.len(), "projects": projects}))
    }).await.map_err(|e| e.to_string())?
}

const BLENDER_NEW: &str = r#"
import bpy, sys
path = sys.argv[-1]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 1.0
col = bpy.data.collections.new('StreamXR')
scene.collection.children.link(col)
bpy.ops.wm.save_as_mainfile(filepath=path)
print('STREAMXR_SAVED', path)
"#;

/// Новый чистый проект в указанной папке. Вызывается агентом по просьбе в чате.
#[tauri::command]
pub async fn editor_new_project(editor: String, directory: String, name: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        if !safe_name(&name) {
            return Err("Имя проекта: латиница, цифры, дефис и подчёркивание, до 48 символов".into());
        }
        let base = PathBuf::from(directory.trim());
        std::fs::create_dir_all(&base).map_err(|e| format!("Не удалось создать папку {}: {e}", base.display()))?;
        let dir = base.join(name.trim());
        std::fs::create_dir_all(&dir).map_err(|e| format!("Не удалось создать папку: {e}"))?;
        let item = discover().into_iter().find(|f| f.editor == editor)
            .ok_or_else(|| format!("Редактор {editor} не найден в системе"))?;
        if editor == "blender" {
            let file = dir.join(format!("{}.blend", name.trim()));
            let script = std::env::temp_dir().join(format!("sx-new-{}.py", now_ms()));
            std::fs::write(&script, BLENDER_NEW).map_err(|e| e.to_string())?;
            let output = Command::new(&item.exe)
                .args(["--background", "--python", &script.to_string_lossy(), "--", &file.to_string_lossy()])
                .output().map_err(|e| format!("Blender не запустился: {e}"))?;
            let _ = std::fs::remove_file(&script);
            if !file.is_file() {
                let tail: String = String::from_utf8_lossy(&output.stderr).chars().take(400).collect();
                return Err(format!("Blender не сохранил проект: {tail}"));
            }
            Ok(json!({"editor": editor, "project": file.to_string_lossy(), "directory": dir.to_string_lossy()}))
        } else if editor == "unreal" {
            let file = dir.join(format!("{}.uproject", name.trim()));
            let manifest = json!({
                "FileVersion": 3,
                "EngineAssociation": item.version,
                "Category": "",
                "Description": "StreamXR",
                "Modules": [],
                "Plugins": [
                    {"Name": "PythonScriptPlugin", "Enabled": true},
                    {"Name": "EditorScriptingUtilities", "Enabled": true}
                ]
            });
            std::fs::write(&file, serde_json::to_vec_pretty(&manifest).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
            std::fs::create_dir_all(dir.join("Content")).map_err(|e| e.to_string())?;
            std::fs::create_dir_all(dir.join("Config")).map_err(|e| e.to_string())?;
            let crlf = std::str::from_utf8(&[13u8, 10u8]).unwrap_or(" ");
            let engine = format!("[/Script/PythonScriptPlugin.PythonScriptPluginSettings]{c}bDeveloperMode=True{c}", c = crlf);
            std::fs::write(dir.join("Config").join("DefaultEngine.ini"), engine).map_err(|e| e.to_string())?;
            let game = format!("[/Script/EngineSettings.GeneralProjectSettings]{c}ProjectName={n}{c}", c = crlf, n = name.trim());
            std::fs::write(dir.join("Config").join("DefaultGame.ini"), game).map_err(|e| e.to_string())?;
            Ok(json!({"editor": editor, "project": file.to_string_lossy(), "directory": dir.to_string_lossy()}))
        } else {
            Err(format!("Создание проекта для {editor} не поддержано"))
        }
    }).await.map_err(|e| e.to_string())?
}

/// Описания инструментов редакторов для агента. Синхронно, чтобы покрыть тестом.
pub fn editor_tool_specs() -> Vec<Value> {
    use crate::files::tool;
    vec![
        tool(
            "editor_projects",
            "Чтение: проекты Blender (.blend) и Unreal (.uproject) в разрешённых папках. Автосохранения в Saved пропускаются.",
            json!({}),
            &[],
        ),
        tool(
            "editor_new_project",
            "Создание: чистый проект редактора в указанной папке. Blender сохраняет пустую сцену .blend, Unreal получает .uproject с включённым Python. Имя латиницей до 48 символов.",
            json!({
                "editor": {"type": "string", "enum": ["blender", "unreal"]},
                "directory": {"type": "string"},
                "name": {"type": "string"}
            }),
            &["editor", "directory", "name"],
        ),
        tool(
            "editor_connect",
            "Подключение: запускает редактор с мостом, ждёт сессию плагина и возвращает шаги с диагнозом. Для Unreal обязателен путь к .uproject, иначе Python не выполнится.",
            json!({
                "editor": {"type": "string", "enum": ["blender", "unreal"]},
                "project": {"type": "string"}
            }),
            &["editor"],
        ),
        tool(
            "editor_call",
            "Исполнение в сцене подключённого редактора. Blender: blender_session, blender_tree, blender_create, blender_tank(name, diameter, height, wall, roof_height), blender_material, blender_update, blender_delete, blender_render, blender_export. Unreal: ue_session, ue_guide(query), ue_api(class,query), ue_blueprint(path), ue_create_widget(path,parent) создаёт новый WBP без перезаписи, ue_dependencies(path), ue_play_state, ue_tree, ue_spawn, ue_update. Сверяй возможности с подключённым мостом. Для Blueprint и UMG указывай путь пакета /Game/... без расширения. Проверяй результат Play отдельным ue_play_state. Аргументы передаются объектом в поле arguments.",
            json!({
                "editor": {"type": "string", "enum": ["blender", "unreal"]},
                "tool": {"type": "string"},
                "arguments": {"type": "object"}
            }),
            &["editor", "tool"],
        ),
        tool(
            "plugin_state",
            "Чтение: состояние плагинов редакторов — версия, реле, сессии, сверка инструментов, найденные файлы моста.",
            json!({}),
            &[],
        ),
    ]
}

#[tauri::command]
pub async fn editor_tools() -> Result<Vec<Value>, String> {
    Ok(editor_tool_specs())
}

/// Диспетчер инструментов редакторов: та же форма вызова, что у файловых.
#[tauri::command]
pub async fn editor_tool(app: tauri::AppHandle, tool: String, arguments: Option<Value>) -> Result<Value, String> {
    let a = arguments.unwrap_or_else(|| json!({}));
    {
        let envlp = a.get("envelope").cloned().unwrap_or(Value::Null);
        if !envlp.is_null() {
            let project = envlp["project"].as_str().unwrap_or("").to_string();
            if !project.is_empty() {
                let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)
                    .map(|d| d.as_millis() as u64).unwrap_or(0);
                let target = a.get("path").and_then(|v| v.as_str())
                    .or_else(|| a.get("project").and_then(|v| v.as_str()))
                    .map(|s| s.to_string())
                    .unwrap_or_else(|| project.clone());
                let v = crate::task_runner::envelope_allows(&envlp, &target, now);
                if v["allowed"].as_bool() != Some(true) {
                    return Err(format!("Конверт остановил вызов: {}", v["reason"].as_str().unwrap_or("причина не указана")));
                }
            }
        }
    }
    let text = |key: &str| -> String { a.get(key).and_then(|v| v.as_str()).unwrap_or("").to_string() };
    match tool.as_str() {
        "editor_projects" => editor_projects(app).await,
        "editor_new_project" => editor_new_project(text("editor"), text("directory"), text("name")).await,
        "editor_connect" => {
            let project = a.get("project").and_then(|v| v.as_str()).map(|s| s.to_string());
            let editor = text("editor");
            let tool = if editor == "unreal" { "ue_session" } else { "blender_session" };
            authorize_editor_tool(&app, &editor, tool, "app-agent")?;
            let result = editor_connect(editor.clone(), project.clone()).await?;
            if editor == "unreal" && project.is_some() && result["connected"] == true {
                if let (Some(file), Some(level)) = (result["data"]["project"].as_str(), result["data"]["level"].as_str()) {
                    let name = Path::new(file).file_name().and_then(|n| n.to_str()).unwrap_or(file);
                    crate::journal_append(app, json!({
                        "t":now_ms(),"type":"editor_observation","actor":"app-agent","tool":"ue_session",
                        "status":"ok","eventId":uuid::Uuid::new_v4().to_string(),"session":result["session"],
                        "label":format!("Unreal · {name} · открыта карта {level}"),"project":file,"level":level
                    }))?;
                }
            }
            Ok(result)
        }
        "editor_call" => {
            let inner = a.get("arguments").cloned().unwrap_or_else(|| json!({}));
            editor_call(app, text("editor"), text("tool"), inner).await
        }
        "plugin_state" => Ok(plugin_state()),
        other => Err(format!("Неизвестный инструмент редактора: {other}")),
    }
}

/// Последние строки журнала плагина: без них отказ выглядел как «не подключён» без причины.
fn plugin_log_tail(editor: &str) -> String {
    let name = format!("streamxr-{}-plugin.log", editor);
    let path = std::env::temp_dir().join(name);
    match std::fs::read_to_string(&path) {
        Ok(text) => text.lines().rev().take(12).collect::<Vec<&str>>().into_iter().rev().collect::<Vec<&str>>().join(" | "),
        Err(_) => "Журнал плагина не создан: скрипт не запустился внутри редактора".to_string(),
    }
}

/// Самопроверка моста: ядро запускает редактор без окна со своим допуском и читает журнал плагина.
#[tauri::command]
pub async fn editor_selftest(editor: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let item = discover().into_iter().find(|f| f.editor == editor)
            .ok_or_else(|| format!("Редактор {editor} не найден"))?;
        let root = bridge_root().ok_or_else(|| "Корень мостов не найден")?;
        let rel = if editor == "blender" { "blender-bridge/init_blender.py" } else { "unreal-bridge/init_unreal.py" };
        let script = root.join(rel);
        if !script.is_file() { return Err(format!("Нет скрипта {}", script.display())); }
        if editor != "blender" {
            return Err("Самопроверка без окна поддержана только для Blender: Unreal требует проект".into());
        }
        let log = std::env::temp_dir().join("streamxr-blender-plugin.log");
        let _ = std::fs::remove_file(&log);
        let output = Command::new(&item.exe)
            .arg("--background")
            .arg("--python")
            .arg(&script)
            .env("STREAMXR_RELAY_TOKEN", relay_secret())
            .output()
            .map_err(|e| format!("Не удалось запустить {}: {e}", item.exe.display()))?;
        let tail: String = String::from_utf8_lossy(&output.stdout).lines().rev().take(8)
            .collect::<Vec<&str>>().into_iter().rev().collect::<Vec<&str>>().join(" | ");
        let journal = plugin_log_tail("blender");
        let hello_ok = journal.contains("HELLO REPLY") && journal.contains("session");
        Ok(json!({
            "editor": editor,
            "exe": item.exe.to_string_lossy(),
            "script": script.to_string_lossy(),
            "hello_ok": hello_ok,
            "journal": journal,
            "stdout_tail": tail,
        }))
    }).await.map_err(|e| e.to_string())?
}
#[cfg(test)]
mod discover_tests {
    use super::{known_editors, launch_plan, matches_known, parse_uninstall, route, Found};
    use std::path::PathBuf;

    #[test]
    fn card_activity_follows_dispatch_and_matched_receipt() {
        let mut session = super::Session::default();
        session.queue.push(serde_json::json!({"id":"harvest-1","tool":"ue_session"}));
        session.queue.push(serde_json::json!({"id":"step","tool":"ue_tree"}));
        assert_eq!(session.activity()["queued"], "ue_tree");
        assert_eq!(session.dispatch().len(), 2);
        session.receive("harvest-1".into(), serde_json::json!({"ok":true}));
        session.receive("unrelated".into(), serde_json::json!({"ok":true}));
        assert_eq!(session.activity()["sent"], "ue_tree");
        assert!(session.activity()["last"].is_null());
        session.receive("step".into(), serde_json::json!({"ok":false,"ms":15}));
        assert!(session.activity()["sent"].is_null());
        assert_eq!(session.activity()["last"]["ok"], false);
        assert_eq!(session.activity()["last"]["tool"], "ue_tree");
    }

    #[test]
    fn known_names_resolve_to_editors() {
        assert_eq!(matches_known("blender.exe").as_deref(), Some("blender"));
        assert_eq!(matches_known("UnrealEditor.exe").as_deref(), Some("unreal"));
        assert_eq!(matches_known("Figma.exe").as_deref(), Some("figma"));
        assert_eq!(matches_known("notepad.exe"), None);
    }

    #[test]
    fn uninstall_json_parses_single_and_array() {
        let one = r#"{"DisplayName":"Blender 5.2","InstallLocation":"C:\\Apps\\Blender 5.2\\","DisplayIcon":"C:\\Apps\\Blender 5.2\\blender.exe","DisplayVersion":"5.2.0"}"#;
        let rows = parse_uninstall(one);
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0].0, "Blender 5.2");
        let many = format!("[{},{}]", one, one);
        assert_eq!(parse_uninstall(&many).len(), 2);
        assert_eq!(parse_uninstall("not json").len(), 0);
    }

    #[test]
    fn config_has_no_absolute_install_paths() {
        for editor in known_editors() {
            let text = editor.to_string();
            assert!(!text.contains("Program Files"), "в конфигурации каталог программ: {}", text);
            assert!(!text.contains(":\\\\") && !text.contains(":\\"), "в конфигурации абсолютный путь: {}", text);
        }
    }

    #[test]
    fn unreal_script_argument_preserves_spaces_and_has_no_escape_sequences() {
        let config = serde_json::json!({"launch":["-ExecutePythonScript={bridge}"]});
        let path = std::path::Path::new(r"C:\Users\Имя пользователя\resources\init_unreal.py");
        assert_eq!(super::launch_arguments(&config, path), ["-ExecutePythonScript=C:/Users/Имя пользователя/resources/init_unreal.py"]);
    }

    #[test]
    fn launch_plan_substitutes_bridge_script() {
        let dir = std::env::temp_dir().join(format!("sx-launch-{}", std::process::id()));
        std::fs::create_dir_all(dir.join("blender-bridge")).unwrap();
        std::fs::write(dir.join("blender-bridge").join("init_blender.py"), "# init").unwrap();
        let item = Found { editor: "blender".into(), exe: PathBuf::from("blender.exe"), version: "5.2".into(), origin: "test".into() };
        let (exe, args) = launch_plan(&item, &dir).unwrap();
        assert_eq!(exe, PathBuf::from("blender.exe"));
        assert_eq!(args[0], "--python");
        assert!(args[1].ends_with("init_blender.py"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn relay_roundtrip_and_unknown_session() {
        let token = super::relay_secret();
        assert!(route("blender", "POST", "/hello", r#"{"editor":"blender"}"#).contains("нет допуска"));
        let hello = route("blender", "POST", "/hello", &format!(r#"{{"token":"{}","editor":"blender","tools":["blender_session"]}}"#, token));
        let session: serde_json::Value = serde_json::from_str(&hello).unwrap();
        let sid = session["session"].as_str().unwrap().to_string();
        assert!(route("blender", "POST", "/enqueue", &format!(r#"{{"session":"{}","id":"x","tool":"blender_session"}}"#, sid)).contains("нет допуска"));
        let queued = super::route_checked("blender", "POST", "/enqueue",
            &format!(r#"{{"token":"{}","session":"{}","id":"c1","tool":"blender_session","arguments":{{}}}}"#, token, sid),
            |tool, action| { assert_eq!(tool, "blender_session"); assert_eq!(action, None); Ok(()) });
        assert!(queued.contains("queued"));
        let polled: serde_json::Value = serde_json::from_str(&route("blender", "GET", &format!("/poll?token={}&session={}", token, sid), "")).unwrap();
        assert_eq!(polled["commands"].as_array().unwrap().len(), 1);
        assert!(polled["commands"][0].get("token").is_none());
        let receipt = serde_json::json!({"token": token, "session": sid, "id":"c1", "ok":true});
        route("blender", "POST", "/result", &receipt.to_string());
        assert!(super::store()[&sid].results["c1"].get("token").is_none());
        let again: serde_json::Value = serde_json::from_str(&route("blender", "GET", &format!("/poll?token={}&session={}", token, sid), "")).unwrap();
        assert_eq!(again["commands"].as_array().unwrap().len(), 0);
        assert!(route("blender", "GET", "/ping", "").contains("ok"));
        route("unreal", "POST", "/disconnect", &receipt.to_string());
        assert!(super::store().contains_key(&sid));
        route("blender", "POST", "/disconnect", &receipt.to_string());
        assert!(!super::store().contains_key(&sid));
    }

    #[test]
    fn relay_rejects_ungranted_or_unadvertised_blender_commands() {
        use serde_json::{json, Value};
        let token = super::relay_secret();
        let hello: Value = serde_json::from_str(&route("blender", "POST", "/hello", &json!({
            "editor":"blender", "token":token, "tools":["blender_tank","blender_tool_add","blender_clear",
                "blender_delete","blender_render","blender_session","blender_custom"]
        }).to_string())).unwrap();
        let sid = hello["session"].as_str().unwrap();
        let call = |tool: &str, grant: &str| -> Value {
            let body = json!({"token":token,"session":sid,"id":"request","tool":tool,
                "actor":"operator","arguments":{}});
            let registry = json!({"default":"deny","actors":[{"id":"app-agent","grants":[grant]},
                {"id":"operator","grants":["*"]}]});
            let result = super::route_checked("blender","POST","/enqueue",&body.to_string(), |name, action| {
                let capability = crate::core_gate::capability_of(name,action);
                let (allowed, reason) = crate::core_gate::decide_in(&registry,"app-agent",&capability);
                if allowed { Ok(()) } else { Err(reason) }
            });
            serde_json::from_str(&result).unwrap()
        };
        assert_eq!(crate::core_gate::capability_of("blender_tank",None),"blender.write.scoped");
        for name in ["blender_custom","blender_tool_add","blender_clear","blender_delete","blender_render",
                     "blender_export","blender_save_copy","blender_create","ue_session"] {
            assert!(call(name,"blender.*")["error"].is_string(), "{name}");
        }
        assert!(call("blender_tank","blender.read")["error"].is_string());
        assert!(call("blender_session","blender.write.scoped")["error"].is_string());
        assert!(super::store()[sid].queue.is_empty());
        assert_eq!(call("blender_tank","blender.write.scoped")["queued"],true);
        let task = super::store()[sid].queue[0].clone();
        assert_eq!(task["tool"],"blender_tank");
        assert!(task.get("actor").is_none() && task.get("token").is_none());
        super::store().get_mut(sid).unwrap().dedicated = true;
        assert!(call("blender_session","blender.read")["error"].is_string());
        super::store().remove(sid);
    }

    #[test]
    fn registry_lists_all_editors_without_baked_paths() {
        let reg = super::registry_entries();
        let editors = reg["editors"].as_array().unwrap();
        assert_eq!(editors.len(), 3);
        let ids: Vec<&str> = editors.iter().map(|e| e["id"].as_str().unwrap()).collect();
        assert!(ids.contains(&"blender") && ids.contains(&"unreal") && ids.contains(&"figma"));
        for e in editors {
            assert!(e["capabilities"].as_array().unwrap().len() > 0);
            assert!(e["relayPort"].as_u64().unwrap() > 0);
        }
    }

    #[test]
    fn write_tools_are_declared_not_guessed() {
        assert!(super::is_write("blender", "blender_create"));
        assert!(!super::is_write("blender", "blender_session"));
        assert!(super::is_write("unreal", "ue_spawn"));
        assert!(!super::is_write("unreal", "ue_tree"));
        assert!(super::declares("blender", "blender_stats"));
        assert!(!super::declares("blender", "ue_spawn"), "чужой инструмент не объявлен");
    }

    #[test]
    fn newest_version_wins() {
        assert!(super::newer("5.2", "5.1"));
        assert!(super::newer("5.10", "5.9"));
        assert!(!super::newer("4.2", "5.1"));
        assert!(!super::newer("5.1", "5.1"));
    }

    #[test]
    fn deep_tree_is_scanned() {
        let dir = std::env::temp_dir().join(format!("sx-deep-{}", std::process::id()));
        let deep = dir.join("Epic Games").join("UE_9.9").join("Engine").join("Binaries").join("Win64");
        std::fs::create_dir_all(&deep).unwrap();
        std::fs::write(deep.join("UnrealEditor.exe"), "x").unwrap();
        assert_eq!(super::scan_dirs(&[dir.clone()], 4).len(), 0);
        assert_eq!(super::scan_dirs(&[dir.clone()], 6).len(), 1);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn manifest_describes_every_plugin() {
        let m = super::plugin_manifest();
        let plugins = m["plugins"].as_array().unwrap();
        assert_eq!(plugins.len(), 3);
        for p in plugins {
            assert!(p["tools"].as_array().unwrap().len() > 0);
            assert!(p["files"].as_array().unwrap().len() > 0);
            assert!(p["download"].as_str().unwrap_or("").starts_with("https://"));
            assert!(p["relayPort"].as_u64().unwrap() > 0);
        }
    }

    #[test]
    fn name_index_covers_every_editor() {
        let index = super::name_index();
        assert_eq!(index.get("blender.exe").map(|s| s.as_str()), Some("blender"));
        assert_eq!(index.get("unrealeditor.exe").map(|s| s.as_str()), Some("unreal"));
        assert_eq!(index.get("figma.exe").map(|s| s.as_str()), Some("figma"));
    }

    #[test]
    fn discovery_result_is_cached() {
        let first = super::discover();
        assert!(super::discovery_age_ms().is_some(), "после обнаружения кэш заполнен");
        let second = super::discover();
        assert_eq!(first, second);
        let refreshed = super::refresh_discovery();
        // Повторное сканирование может увидеть другой набор установок.
        assert_eq!(refreshed, super::discover());
    }

    #[test]
    fn version_comes_from_directory_not_extension() {
        let blender = std::path::Path::new("C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe");
        assert_eq!(super::version_from(blender, ""), "5.2");
        let ue = std::path::Path::new("C:\\Program Files\\Epic Games\\UE_5.8\\Engine\\Binaries\\Win64\\UnrealEditor.exe");
        assert_eq!(super::version_from(ue, ""), "5.8");
        let plain = std::path::Path::new("C:\\Users\\x\\AppData\\Local\\Figma\\Figma.exe");
        assert_eq!(super::version_from(plain, "124.5.6"), "124.5.6");
    }

    #[test]
    fn drive_roots_are_absolute() {
        for root in super::program_roots() {
            let text = root.to_string_lossy().to_string();
            assert!(text.len() >= 3, "корень короткий: {}", text);
            assert!(text.as_bytes()[1] == b':', "нет диска: {}", text);
            assert!(text.as_bytes()[2] == b'\\', "путь драйв-относительный: {}", text);
        }
    }

    #[test]
    fn packed_plugin_layout_is_resolved() {
        let dir = std::env::temp_dir().join(format!("sx-resolve-{}", std::process::id()));
        let packed = dir.join("resources").join("plugins").join("figma");
        std::fs::create_dir_all(&packed).unwrap();
        std::fs::write(packed.join("code.js"), "const BRIDGE_RELEASE = '9.9.9';").unwrap();
        let roots = vec![dir.join("resources").join("editors"), dir.join("resources").join("plugins")];
        let found = super::resolve_in(&roots, &["figma-bridge/code.js", "figma/code.js"]).unwrap();
        assert!(found.ends_with("figma/code.js"), "найден упакованный путь: {}", found.display());
        assert!(super::resolve_in(&roots, &["figma-bridge/absent.js"]).is_none());
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn project_names_are_safe() {
        assert!(super::safe_name("DemoXR"));
        assert!(super::safe_name("Line_01-A"));
        assert!(!super::safe_name(""));
        assert!(!super::safe_name("../escape"));
        assert!(!super::safe_name(&"x".repeat(60)));
    }

    #[test]
    fn projects_are_found_and_autosaves_skipped() {
        let dir = std::env::temp_dir().join(format!("sx-proj-{}", std::process::id()));
        std::fs::create_dir_all(dir.join("Work")).unwrap();
        std::fs::create_dir_all(dir.join("Saved")).unwrap();
        std::fs::write(dir.join("Work").join("Scene.blend"), "x").unwrap();
        std::fs::write(dir.join("Work").join("Game.uproject"), "{}").unwrap();
        std::fs::write(dir.join("Saved").join("Auto.blend"), "x").unwrap();
        let found = super::scan_projects(&[dir.to_string_lossy().to_string()]);
        assert_eq!(found.len(), 2);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn agent_sees_four_editor_tools_with_schemas() {
        let specs = super::editor_tool_specs();
        assert_eq!(specs.len(), 5);
        let names: Vec<&str> = specs.iter().map(|t| t["name"].as_str().unwrap()).collect();
        assert!(names.contains(&"editor_projects"));
        assert!(names.contains(&"editor_new_project"));
        assert!(names.contains(&"editor_connect"));
        assert!(names.contains(&"plugin_state"));
        let create = specs.iter().find(|t| t["name"] == "editor_new_project").unwrap();
        let required = create["inputSchema"]["required"].as_array().unwrap();
        assert_eq!(required.len(), 3, "создание требует редактор, папку и имя");
        assert_eq!(create["inputSchema"]["properties"]["editor"]["enum"][0], "blender");
        for spec in &specs {
            assert!(spec["description"].as_str().unwrap().len() > 20, "описание нужно модели");
            assert_eq!(spec["inputSchema"]["type"], "object");
        }
    }

    #[test]
    fn path_with_spaces_stays_one_argument() {
        let dir = std::env::temp_dir().join(format!("sx space {}", std::process::id()));
        std::fs::create_dir_all(dir.join("blender-bridge")).unwrap();
        std::fs::write(dir.join("blender-bridge").join("init_blender.py"), "# init").unwrap();
        let item = super::Found {
            editor: "blender".into(),
            exe: std::path::PathBuf::from("C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe"),
            version: "5.2".into(),
            origin: "test".into(),
        };
        let (exe, args) = super::launch_plan(&item, &dir).unwrap();
        assert!(exe.to_string_lossy().contains(' '), "exe с пробелом остаётся целым");
        assert_eq!(args.len(), 2, "ровно два аргумента, путь не расщеплён");
        assert_eq!(args[0], "--python");
        assert!(args[1].contains(' '), "путь с пробелом одним аргументом");
        assert!(std::path::Path::new(&args[1]).is_file(), "аргумент указывает на существующий файл");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn agent_can_reach_scene_tools() {
        let tools = tauri::async_runtime::block_on(super::editor_tools()).unwrap();
        let call = tools.iter().find(|t| t["name"] == "editor_call").expect("агент обязан видеть editor_call");
        assert_eq!(call["inputSchema"]["required"].as_array().unwrap().len(), 2);
        assert!(call["description"].as_str().unwrap().contains("blender_create"));
    }

    #[test]
    fn assembly_names_are_single_segments() {
        assert!(super::assembly_folder("Pump_Training_01").is_ok());
        for name in ["", ".", "..", "../A", "a/b", "D:dir"] {
            assert!(super::assembly_folder(name).is_err());
        }
    }

    #[test]
    fn planned_call_requires_same_live_session_and_advertised_tool() {
        use super::{planned_session, Session};
        let tool = "blender_tree";
        let live = || Session { editor: "blender".into(), last_seen: 90, tools: vec![tool.into()], ..Default::default() };
        let mut sessions = std::collections::BTreeMap::from([("A".into(), live())]);
        assert_eq!(planned_session(&sessions, "blender", tool, None, 100).unwrap(), "A");
        assert!(planned_session(&sessions, "blender", tool, Some("A"), 100).is_ok());
        assert!(planned_session(&sessions, "blender", "blender_create", None, 100).is_err());
        sessions.insert("B".into(), live());
        assert!(planned_session(&sessions, "blender", tool, Some("A"), 100).is_err());
        sessions.remove("A");
        assert!(planned_session(&sessions, "blender", tool, Some("A"), 100).is_err());
        assert!(planned_session(&sessions, "blender", tool, None, 31000).is_err());
        assert!(sessions["B"].queue.is_empty());
    }

    #[test]
    fn session_picks_freshest_alive() {
        let now = super::now_ms();
        let mut sessions = std::collections::BTreeMap::new();
        sessions.insert("old".into(), super::Session { editor: "blender".into(), last_seen: now.saturating_sub(60000), ..Default::default() });
        sessions.insert("fresh".into(), super::Session { editor: "blender".into(), last_seen: now, ..Default::default() });
        assert_eq!(super::freshest_session(&sessions, "blender").as_deref(), Some("fresh"));
        sessions.remove("fresh");
        assert!(super::freshest_session(&sessions, "blender").is_none());
    }

    #[test]
    fn harvest_is_rate_limited() {
        assert!(super::harvest_due("test-editor"), "первый сбор разрешён");
        assert!(!super::harvest_due("test-editor"), "повторный сразу — запрещён");
        assert!(super::harvest_due("other-editor"), "другой редактор независим");
    }

    #[test]
    fn uninstall_script_is_valid_powershell() {
        let script = super::UNINSTALL_PS;
        assert!(script.contains("Get-ItemProperty -Path"), "без -Path PowerShell спросит параметр интерактивно");
        assert!(!script.contains("=@("), "имя переменной съедено интерполяцией");
        assert!(!script.contains('$'), "в скрипте не должно быть подставляемых переменных");
        assert!(script.contains("ConvertTo-Json"));
        assert!(script.contains("-ErrorAction SilentlyContinue"));
    }

    #[test]
    fn powershell_large_output_does_not_deadlock() {
        let script = "1..400 | ForEach-Object { Write-Output ('abcdefghij' * 20) }";
        let answer = super::ps_hidden(script).expect("большой вывод обязан вернуться, а не зависнуть");
        assert!(answer.len() > 60000, "ожидалось больше 60 КБ, получено {}", answer.len());
        assert_eq!(answer.lines().count(), 400);
    }
}
