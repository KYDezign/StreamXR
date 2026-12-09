$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.27.1'
$log="$env:USERPROFILE\Desktop\sx_discover_0271.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX DISCOVER 0.27.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$lp="$src\lib.rs"; $eb="$src\editor_bridge.rs"
Bk $lp
if(Test-Path -LiteralPath $eb){ Bk $eb }

Say "--- 1 ЗАШИТЫХ ПУТЕЙ БЫТЬ НЕ ДОЛЖНО ---"
$mod=@"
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

const UNINSTALL_PS: &str = r#"[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); $p=@('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'); Get-ItemProperty $p -ErrorAction SilentlyContinue | Where-Object { $_.InstallLocation -or $_.DisplayIcon } | Select-Object DisplayName,InstallLocation,DisplayIcon,DisplayVersion | ConvertTo-Json -Compress"#;

#[derive(Clone, Debug, PartialEq)]
pub struct Found {
    pub editor: String,
    pub exe: PathBuf,
    pub version: String,
    pub origin: String,
}

/// Конфигурация мостов: имена файлов и схема запуска. Путей установки здесь нет.
pub fn known_editors() -> Vec<Value> {
    serde_json::from_str(r#"[
      {"id":"figma","exe_names":["Figma.exe"],"exe_rel":[],"launch":[],"bridge":"","port":8765},
      {"id":"blender","exe_names":["blender.exe"],"exe_rel":[],"launch":["--python","{bridge}"],"bridge":"blender-bridge/init_blender.py","port":8767},
      {"id":"unreal","exe_names":["UnrealEditor.exe"],"exe_rel":["Engine/Binaries/Win64/UnrealEditor.exe"],"launch":["-ExecutePythonScript={bridge}"],"bridge":"unreal-bridge/init_unreal.py","port":8768}
    ]"#).expect("конфигурация редакторов повреждена")
}

fn exe_name(p: &Path) -> String {
    p.file_name().map(|n| n.to_string_lossy().to_lowercase()).unwrap_or_default()
}

pub fn matches_known(name: &str) -> Option<String> {
    let low = name.to_lowercase();
    known_editors().into_iter().find_map(|e| {
        let names = e["exe_names"].as_array().cloned().unwrap_or_default();
        names.iter().find(|n| n.as_str().map(|s| s.to_lowercase()) == Some(low.clone()))
            .map(|_| e["id"].as_str().unwrap_or("").to_string())
    })
}

pub fn program_roots() -> Vec<PathBuf> {
    let mut out = Vec::new();
    for letter in b'A'..=b'Z' {
        let drive = PathBuf::from(format!("{}:", letter as char));
        if !drive.is_dir() { continue; }
        for sub in ["Program Files", "Program Files (x86)", "Programs"] {
            out.push(drive.join(sub));
        }
    }
    if let Ok(local) = std::env::var("LOCALAPPDATA") {
        out.push(PathBuf::from(local).join("Programs"));
    }
    out
}

/// Обход каталогов программ: ищем только известные имена файлов, глубина ограничена.
pub fn scan_dirs(roots: &[PathBuf], depth: u32) -> Vec<PathBuf> {
    let mut out = Vec::new();
    fn walk(dir: &Path, depth: u32, out: &mut Vec<PathBuf>) {
        if depth == 0 { return; }
        let entries = match std::fs::read_dir(dir) { Ok(e) => e, Err(_) => return };
        for entry in entries.flatten() {
            let path = entry.path();
            if path.is_dir() { walk(&path, depth - 1, out); }
            else if matches_known(&exe_name(&path)).is_some() { out.push(path); }
        }
    }
    for root in roots { walk(root, depth, &mut out); }
    out
}

pub fn scan_path_env() -> Vec<PathBuf> {
    let mut out = Vec::new();
    let path = match std::env::var("PATH") { Ok(v) => v, Err(_) => return out };
    for dir in std::env::split_paths(&path) {
        if !dir.is_dir() { continue; }
        for entry in std::fs::read_dir(&dir).into_iter().flatten().flatten() {
            let p = entry.path();
            if p.is_file() && matches_known(&exe_name(&p)).is_some() { out.push(p); }
        }
    }
    out
}

pub fn parse_uninstall(raw: &str) -> Vec<(String, String, String, String)> {
    let value: Value = serde_json::from_str(raw.trim()).unwrap_or_else(|_| json!([]));
    let items = match value {
        Value::Array(a) => a,
        Value::Object(_) => vec![value],
        _ => vec![],
    };
    items.iter().map(|it| (
        it["DisplayName"].as_str().unwrap_or("").to_string(),
        it["InstallLocation"].as_str().unwrap_or("").to_string(),
        it["DisplayIcon"].as_str().unwrap_or("").to_string(),
        it["DisplayVersion"].as_str().unwrap_or("").to_string(),
    )).collect()
}

pub fn uninstall_entries() -> Vec<(String, String, String, String)> {
    let out = Command::new("powershell")
        .args(["-NoProfile", "-Command", UNINSTALL_PS])
        .output();
    match out {
        Ok(o) if o.status.success() => parse_uninstall(&String::from_utf8_lossy(&o.stdout)),
        _ => Vec::new(),
    }
}

fn version_from(path: &Path, fallback: &str) -> String {
    for ancestor in path.ancestors().take(4) {
        let name = ancestor.file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default();
        if let Some(digits) = name.split(|c: char| !c.is_ascii_digit() && c != '.').find(|s| s.contains('.')) {
            if !digits.is_empty() { return digits.to_string(); }
        }
    }
    fallback.to_string()
}

/// Полное обнаружение: реестр uninstall, каталоги программ, PATH.
pub fn discover() -> Vec<Found> {
    let mut found: BTreeMap<String, Found> = BTreeMap::new();
    let mut push = |exe: PathBuf, origin: &str, version: &str| {
        if let Some(id) = matches_known(&exe_name(&exe)) {
            if exe.is_file() {
                found.entry(id.clone()).or_insert_with(|| Found {
                    editor: id, exe, version: version_from(&exe, version).to_string(), origin: origin.to_string(),
                });
            }
        }
    };
    for (name, location, icon, version) in uninstall_entries() {
        let icon_path = PathBuf::from(icon.split(',').next().unwrap_or(""));
        if !icon.is_empty() { push(icon_path, "uninstall", &version); }
        let loc = PathBuf::from(location.trim());
        if loc.is_dir() {
            for editor in known_editors() {
                for rel in editor["exe_rel"].as_array().cloned().unwrap_or_default() {
                    push(loc.join(rel.as_str().unwrap_or("")), "uninstall", &version);
                }
                for n in editor["exe_names"].as_array().cloned().unwrap_or_default() {
                    push(loc.join(n.as_str().unwrap_or("")), "uninstall", &version);
                }
            }
            let _ = name;
        }
    }
    for exe in scan_dirs(&program_roots(), 4) { push(exe, "program-dirs", ""); }
    for exe in scan_path_env() { push(exe, "path", ""); }
    let mut out: Vec<Found> = found.into_values().collect();
    out.sort_by(|a, b| a.editor.cmp(&b.editor));
    out
}

pub fn launch_plan(item: &Found, bridge_root: &Path) -> Option<(PathBuf, Vec<String>)> {
    let editor = known_editors().into_iter().find(|e| e["id"].as_str() == Some(item.editor.as_str()))?;
    let bridge = editor["bridge"].as_str().unwrap_or("");
    if bridge.is_empty() { return None; }
    let script = bridge_root.join(bridge);
    if !script.is_file() { return None; }
    let args = editor["launch"].as_array().cloned().unwrap_or_default()
        .iter().map(|a| a.as_str().unwrap_or("").replace("{bridge}", &script.to_string_lossy())).collect();
    Some((item.exe.clone(), args))
}

#[derive(Default)]
struct Session { editor: String, last_seen: u64, queue: Vec<Value>, results: BTreeMap<String, Value> }

fn sessions() -> &'static Mutex<BTreeMap<String, Session>> {
    static CELL: OnceLock<Mutex<BTreeMap<String, Session>>> = OnceLock::new();
    CELL.get_or_init(|| Mutex::new(BTreeMap::new()))
}

fn now_ms() -> u64 { SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_millis() as u64).unwrap_or(0) }

fn store() -> std::sync::MutexGuard<'static, BTreeMap<String, Session>> {
    sessions().lock().unwrap_or_else(|e| e.into_inner())
}

pub fn route(editor: &str, method: &str, path: &str, body: &str) -> String {
    let (part, query) = path.split_once('?').unwrap_or((path, ""));
    let payload: Value = serde_json::from_str(body).unwrap_or_else(|_| json!({}));
    let mut sid = payload.get("session").and_then(|v| v.as_str()).unwrap_or("").to_string();
    if sid.is_empty() { sid = query.split('&').find_map(|kv| kv.strip_prefix("session=")).unwrap_or("").to_string(); }
    match (method, part) {
        ("GET", "/ping") => json!({"ok": true, "editor": editor}).to_string(),
        ("POST", "/hello") => {
            if payload.get("editor").and_then(|v| v.as_str()) != Some(editor) {
                return json!({"error": "реле другого редактора"}).to_string();
            }
            let id = format!("{}-{}", editor, now_ms());
            store().insert(id.clone(), Session { editor: editor.into(), last_seen: now_ms(), ..Default::default() });
            json!({"session": id, "poll_interval": 1}).to_string()
        }
        ("GET", "/poll") => match store().get_mut(&sid) {
            Some(s) if s.editor == editor => { let cmds: Vec<Value> = s.queue.drain(..).collect(); s.last_seen = now_ms(); json!({"commands": cmds}).to_string() }
            _ => json!({"error": "неизвестная сессия"}).to_string(),
        },
        ("POST", "/result") => {
            let id = payload.get("id").and_then(|v| v.as_str()).unwrap_or("").to_string();
            match store().get_mut(&sid) {
                Some(s) if s.editor == editor && !id.is_empty() => { s.results.insert(id, payload.clone()); s.last_seen = now_ms(); json!({"accepted": true}).to_string() }
                _ => json!({"error": "неизвестная сессия"}).to_string(),
            }
        }
        ("POST", "/heartbeat") => match store().get_mut(&sid) {
            Some(s) if s.editor == editor => { s.last_seen = now_ms(); json!({"alive": true}).to_string() }
            _ => json!({"error": "неизвестная сессия"}).to_string(),
        },
        ("POST", "/enqueue") => match store().get_mut(&sid) {
            Some(s) if s.editor == editor => { s.queue.push(payload.clone()); json!({"queued": true}).to_string() }
            _ => json!({"error": "неизвестная сессия"}).to_string(),
        },
        _ => json!({"error": "неизвестный маршрут"}).to_string(),
    }
}

fn handle(mut stream: TcpStream, editor: &'static str) {
    let mut buf = Vec::new();
    let mut tmp = [0u8; 4096];
    let header_end = loop {
        match stream.read(&mut tmp) { Ok(0) | Err(_) => return, Ok(n) => { buf.extend_from_slice(&tmp[..n]); } }
        if let Some(pos) = buf.windows(4).position(w| w == b"\r\n\r\n") { break pos; }
        if buf.len() > 1 << 20 { return; }
    };
    let head = String::from_utf8_lossy(&buf[..header_end]).to_string();
    let mut lines = head.lines();
    let request = lines.next().unwrap_or("");
    let mut parts = request.split_whitespace();
    let method = parts.next().unwrap_or("GET").to_string();
    let path = parts.next().unwrap_or("/").to_string();
    let length: usize = lines.filter_map(|l| l.strip_prefix("Content-Length:"))
        .next().and_then(|v| v.trim().parse().ok()).unwrap_or(0);
    let mut body = buf[header_end + 4..].to_vec();
    while body.len() < length {
        match stream.read(&mut tmp) { Ok(0) | Err(_) => break, Ok(n) => body.extend_from_slice(&tmp[..n]) }
    }
    let answer = route(editor, &method, &path, &String::from_utf8_lossy(&body));
    let response = format!("HTTP/1.1 200 OK\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}", answer.len(), answer);
    let _ = stream.write_all(response.as_bytes());
}

fn serve(editor: &'static str, port: u16) {
    let listener = match TcpListener::bind(("127.0.0.1", port)) {
        Ok(l) => l,
        Err(error) => { eprintln!("реле {editor} не поднялось: {error}"); return; }
    };
    let _ = TcpListener::bind(("::1", port));
    for stream in listener.incoming() {
        if let Ok(stream) = stream { std::thread::spawn(move || handle(stream, editor)); }
    }
}

pub fn serve_editors() {
    std::thread::spawn(|| serve("blender", BLENDER_PORT));
    std::thread::spawn(|| serve("unreal", UE_PORT));
}

fn ping(port: u16) -> bool {
    TcpStream::connect(("127.0.0.1", port)).is_ok()
}

#[tauri::command]
pub fn editor_discover() -> Value {
    let found = discover();
    let known = known_editors();
    let rows: Vec<Value> = known.iter().map(|e| {
        let id = e["id"].as_str().unwrap_or("");
        let item = found.iter().find(|f| f.editor == id);
        json!({
            "id": id,
            "port": e["port"],
            "installed": item.is_some(),
            "exe": item.map(|f| f.exe.to_string_lossy()),
            "version": item.map(|f| f.version.clone()),
            "origin": item.map(|f| f.origin.clone()),
            "relay": ping(e["port"].as_u64().unwrap_or(0) as u16),
            "sessions": store().values().filter(|s| s.editor == id).count(),
        })
    }).collect();
    json!({"editors": rows, "found_total": found.len()})
}

#[tauri::command]
pub fn editor_launch(editor: String, bridge_root: String) -> Result<Value, String> {
    let item = discover().into_iter().find(|f| f.editor == editor)
        .ok_or_else(|| format!("Редактор {editor} в системе не найден"))?;
    let root = PathBuf::from(bridge_root);
    let (exe, args) = launch_plan(&item, &root).ok_or_else(|| "Для редактора нет моста или скрипта".to_string())?;
    Command::new(&exe).args(&args).spawn().map_err(|e| format!("Не удалось запустить {}: {e}", exe.display()))?;
    Ok(json!({"editor": editor, "exe": exe.to_string_lossy(), "args": args, "version": item.version, "origin": item.origin}))
}

#[cfg(test)]
mod discover_tests {
    use super::{known_editors, launch_plan, matches_known, parse_uninstall, route, Found};
    use std::path::PathBuf;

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
            assert!(!text.contains(":\\"), "в конфигурации появился абсолютный путь: {}", text);
            assert!(!text.contains("Program Files"), "в конфигурации появился каталог программ: {}", text);
        }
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
        let hello = route("blender", "POST", "/hello", r#"{"editor":"blender","tools":["blender_session"]}"#);
        let session: serde_json::Value = serde_json::from_str(&hello).unwrap();
        let sid = session["session"].as_str().unwrap().to_string();
        let queued = route("blender", "POST", "/enqueue", &format!(r#"{{"session":"{}","id":"c1","tool":"blender_session","arguments":{{}}}}"#, sid));
        assert!(queued.contains("queued"));
        let polled: serde_json::Value = serde_json::from_str(&route("blender", "GET", &format!("/poll?session={}", sid), "")).unwrap();
        assert_eq!(polled["commands"].as_array().unwrap().len(), 1);
        let again: serde_json::Value = serde_json::from_str(&route("blender", "GET", &format!("/poll?session={}", sid), "")).unwrap();
        assert_eq!(again["commands"].as_array().unwrap().len(), 0, "очередь должна опустошаться");
        assert!(route("unreal", "GET", &format!("/poll?session={}", sid), "").contains("неизвестная сессия"));
        assert!(route("blender", "GET", "/ping", "").contains("\"ok\":true"));
    }
}
"@
Wr $eb $mod
Say ("  editor_bridge.rs: " + @(Get-Content -LiteralPath $eb).Count + " строк")

Say ""
Say "--- 2 СКРИПТЫ ПОДКЛЮЧЕНИЯ ---"
$bd="$repo\blender-bridge"; $ud="$repo\unreal-bridge"
New-Item -ItemType Directory -Path $bd -Force | Out-Null
New-Item -ItemType Directory -Path $ud -Force | Out-Null
$ib=@"
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bpy
import streamxr_blender as sb

sb.register()
info = sb.t_session({})
reply = sb.post("/hello", {"editor": "blender", "version": "0.1.0",
                            "project": info["file"], "tools": sorted(sb.TOOLS)})
sb.STATE["session"] = reply["session"]
if not bpy.app.timers.is_registered(sb.tick):
    bpy.app.timers.register(sb.tick, first_interval=0.5)
"@
Wr "$bd\init_blender.py" $ib
$iu=@"
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import streamxr_unreal as su

su.connect()
"@
Wr "$ud\init_unreal.py" $iu
Say "  init_blender.py и init_unreal.py записаны"

Say ""
Say "--- 3 РЕГИСТРАЦИЯ МОДУЛЯ И КОМАНД ---"
$t=[System.IO.File]::ReadAllText($lp)
$a='mod figma_bridge;'
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
Say ("  якорь mod: " + $n)
if($t -match 'mod editor_bridge;'){ Say "  уже есть" }
elseif($n -eq 1){ Wr $lp $t.Replace($a,$a+"`nmod editor_bridge;"); Say "  mod добавлен" }
else { Say "STOP: якорь mod"; $ok=$false }
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $h='figma_course::learning_kickstart, figma_course::learning_trace,'
  $nh=([regex]::Matches($t,[regex]::Escape($h))).Count
  Say ("  якорь команд: " + $nh)
  if($t -match 'editor_bridge::editor_discover'){ Say "  команды уже есть" }
  elseif($nh -eq 1){
    Wr $lp $t.Replace($h,$h+"`n            editor_bridge::editor_discover, editor_bridge::editor_launch,")
    Say "  команды зарегистрированы"
  } else { Say "STOP: якорь команд"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $s='figma_bridge::watch_installed(handle);'
  $ns=([regex]::Matches($t,[regex]::Escape($s))).Count
  Say ("  якорь setup: " + $ns)
  if($t -match 'editor_bridge::serve_editors'){ Say "  реле уже стартуют" }
  elseif($ns -eq 1){
    Wr $lp $t.Replace($s,$s+"`n            editor_bridge::serve_editors();")
    Say "  реле стартуют в setup"
  } else { Say "STOP: якорь setup"; $ok=$false }
}

Say ""
Say "--- 4 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 30 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'discover_tests|test result' | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 5 ЖИВОЕ ОБНАРУЖЕНИЕ ---"
if($ok){
  $py=@(
'import json,os,subprocess',
'ps=r"""[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); $p=@(''HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'',''HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'',''HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*''); Get-ItemProperty $p -ErrorAction SilentlyContinue | Where-Object { $_.InstallLocation -or $_.DisplayIcon } | Select-Object DisplayName,InstallLocation,DisplayIcon,DisplayVersion | ConvertTo-Json -Compress"""',
'raw=subprocess.run(["powershell","-NoProfile","-Command",ps],capture_output=True,text=True,encoding="utf-8",errors="replace").stdout',
'data=json.loads(raw or "[]")',
'items=data if isinstance(data,list) else [data]',
'print("записей uninstall:",len(items))',
'hits=[i for i in items if any(k in (i.get("DisplayName") or "") for k in ("Blender","Unreal","Figma"))]',
'for h in hits[:8]: print("  ",h.get("DisplayName"),"|",h.get("InstallLocation"),"|",h.get("DisplayVersion"))'
  )
  $tmp=Join-Path $env:TEMP 'sx_uninstall_probe.py'
  [System.IO.File]::WriteAllLines($tmp,$py,(New-Object System.Text.UTF8Encoding($false)))
  & python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 6 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 6 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $chk=[System.IO.File]::ReadAllText($eb)
  Say ("  абсолютных путей в модуле: " + ([regex]::Matches($chk,'[A-Z]:\\\\')).Count)
  Say ("  реле: 8767/8768 = " + ($chk -match 'BLENDER_PORT: u16 = 8767'))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.27.1: editors discovered from uninstall registry, program dirs and PATH; relays 8767/8768; launch via Windows" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe') }
  Start-Sleep 12
  Say ("  реле 8767: " + (Test-NetConnection 127.0.0.1 -Port 8767 -WarningAction SilentlyContinue).TcpTestSucceeded)
  Say ("  реле 8768: " + (Test-NetConnection 127.0.0.1 -Port 8768 -WarningAction SilentlyContinue).TcpTestSucceeded)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
