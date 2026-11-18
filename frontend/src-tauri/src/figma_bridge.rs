// figma_bridge.rs — локальный мост между StreamXR и плагином Figma.
// Плагин опрашивает /poll, исполняет команду в Figma и присылает /result.
use std::collections::HashMap;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, Instant};
use tauri::Manager;

const PORT: u16 = 8765;

struct State {
    started: bool,
    seq: u64,
    queue: Vec<(u64, String)>,
    results: HashMap<u64, (bool, String)>,
    last_poll: Option<Instant>,
}

fn st() -> &'static Mutex<State> {
    static S: OnceLock<Mutex<State>> = OnceLock::new();
    S.get_or_init(|| {
        Mutex::new(State { started: false, seq: 0, queue: Vec::new(), results: HashMap::new(), last_poll: None })
    })
}

fn find_sub(h: &[u8], n: &[u8]) -> Option<usize> {
    if h.len() < n.len() { return None; }
    (0..=h.len() - n.len()).find(|&i| &h[i..i + n.len()] == n)
}

fn resp(code: &str, body: &str) -> String {
    format!(
        "HTTP/1.1 {}\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: {}\r\nAccess-Control-Allow-Origin: *\r\nAccess-Control-Allow-Headers: Content-Type\r\nAccess-Control-Allow-Methods: GET,POST,OPTIONS\r\nConnection: close\r\n\r\n{}",
        code, body.len(), body
    )
}

fn route(method: &str, path: &str, body: &str) -> String {
    if method == "OPTIONS" { return resp("204 No Content", ""); }
    if path.starts_with("/ping") {
        let g = st().lock().unwrap();
        let seen = g.last_poll.map(|t| t.elapsed().as_secs() < 12).unwrap_or(false);
        return resp("200 OK", &serde_json::json!({"ok": true, "plugin": seen}).to_string());
    }
    if path.starts_with("/poll") {
        let mut g = st().lock().unwrap();
        g.last_poll = Some(Instant::now());
        if g.queue.is_empty() { return resp("200 OK", "{\"id\":0}"); }
        let (id, cmd) = g.queue.remove(0);
        let raw: serde_json::Value = serde_json::from_str(&cmd).unwrap_or(serde_json::Value::Null);
        return resp("200 OK", &serde_json::json!({"id": id, "cmd": raw}).to_string());
    }
    if path.starts_with("/result") && method == "POST" {
        let v: serde_json::Value = match serde_json::from_str(body) {
            Ok(v) => v,
            Err(e) => return resp("400 Bad Request", &serde_json::json!({"error": e.to_string()}).to_string()),
        };
        let id = v.get("id").and_then(|x| x.as_u64()).unwrap_or(0);
        let ok = v.get("ok").and_then(|x| x.as_bool()).unwrap_or(false);
        let data = v.get("data").cloned().unwrap_or(serde_json::Value::Null);
        st().lock().unwrap().results.insert(id, (ok, data.to_string()));
        return resp("200 OK", "{\"ok\":true}");
    }
    resp("404 Not Found", "{\"error\":\"unknown path\"}")
}

fn handle(mut s: TcpStream) {
    let _ = s.set_read_timeout(Some(Duration::from_secs(10)));
    let mut buf: Vec<u8> = Vec::new();
    let mut tmp = [0u8; 4096];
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

fn ensure_started() {
    {
        let mut g = st().lock().unwrap();
        if g.started { return; }
        g.started = true;
    }
    std::thread::spawn(|| {
        let l = match TcpListener::bind(("127.0.0.1", PORT)) { Ok(l) => l, Err(_) => return };
        for s in l.incoming() {
            if let Ok(s) = s { std::thread::spawn(move || handle(s)); }
        }
    });
}

fn plugin_alive() -> bool {
    st().lock().unwrap().last_poll.map(|t| t.elapsed().as_secs() < 12).unwrap_or(false)
}

#[tauri::command]
pub fn figma_bridge_start() -> Result<String, String> {
    ensure_started();
    Ok(format!("http://127.0.0.1:{}", PORT))
}

#[tauri::command]
pub fn figma_bridge_status() -> Result<serde_json::Value, String> {
    ensure_started();
    let g = st().lock().unwrap();
    Ok(serde_json::json!({
        "running": true,
        "plugin": plugin_alive(),
        "queued": g.queue.len(),
        "url": format!("http://127.0.0.1:{}", PORT)
    }))
}

#[tauri::command]
pub fn figma_tools() -> Result<serde_json::Value, String> {
    ensure_started();
    Ok(serde_json::json!([
        {"name":"figma_tree","description":"Структура открытого файла Figma: страницы и узлы текущей страницы с id, типом и размерами.","inputSchema":{"type":"object","properties":{}}},
        {"name":"figma_info","description":"Имя файла Figma, текущая страница и что выделено.","inputSchema":{"type":"object","properties":{}}},
        {"name":"figma_shot","description":"Экспорт выделенного узла или node_id в PNG. Возвращает путь к сохранённому файлу.","inputSchema":{"type":"object","properties":{"node_id":{"type":"string"},"scale":{"type":"number"}}}}
    ]))
}

#[tauri::command]
pub async fn figma_call(app: tauri::AppHandle, tool: String, arguments: serde_json::Value) -> Result<String, String> {
    ensure_started();
    if !plugin_alive() {
        return Err("Плагин StreamXR Bridge не запущен в Figma. Откройте файл и Plugins -> Development -> StreamXR Bridge.".to_string());
    }
    let id = {
        let mut g = st().lock().unwrap();
        g.seq += 1;
        let id = g.seq;
        let cmd = serde_json::json!({"tool": tool, "args": arguments}).to_string();
        g.queue.push((id, cmd));
        id
    };
    let deadline = Instant::now() + Duration::from_secs(60);
    loop {
        std::thread::sleep(Duration::from_millis(80));
        let got = { st().lock().unwrap().results.remove(&id) };
        if let Some((ok, data)) = got {
            if !ok { return Err(data); }
            if tool == "figma_shot" {
                let v: serde_json::Value = serde_json::from_str(&data).unwrap_or(serde_json::Value::Null);
                let bytes: Vec<u8> = v.get("bytes").and_then(|x| x.as_array())
                    .map(|a| a.iter().filter_map(|n| n.as_u64().map(|n| n as u8)).collect())
                    .unwrap_or_default();
                if bytes.is_empty() { return Err("Плагин не вернул изображение.".to_string()); }
                let dir = app.path().app_data_dir().map_err(|e| e.to_string())?.join("figma");
                std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
                let raw_name = v.get("name").and_then(|x| x.as_str()).unwrap_or("frame");
                let name: String = raw_name.chars().map(|c| if c.is_alphanumeric() { c } else { '_' }).take(40).collect();
                let p = dir.join(format!("{}_{}.png", name, id));
                std::fs::write(&p, bytes).map_err(|e| e.to_string())?;
                return Ok(p.to_string_lossy().to_string());
            }
            return Ok(data);
        }
        if Instant::now() > deadline {
            st().lock().unwrap().queue.retain(|(qid, _)| *qid != id);
            return Err("Плагин Figma не ответил за 60 с.".to_string());
        }
    }
}
