// figma_bridge.rs v2 — локальный мост StreamXR <-> плагин Figma.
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
        "HTTP/1.1 {}\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: {}\r\nAccess-Control-Allow-Origin: *\r\nAccess-Control-Allow-Headers: Content-Type\r\nAccess-Control-Allow-Methods: GET,POST,OPTIONS\r\nAccess-Control-Allow-Private-Network: true\r\nConnection: close\r\n\r\n{}",
        code, body.len(), body
    )
}

fn plugin_alive() -> bool {
    st().lock().unwrap().last_poll.map(|t| t.elapsed().as_secs() < 12).unwrap_or(false)
}

fn route(method: &str, path: &str, body: &str) -> String {
    if method == "OPTIONS" { return resp("204 No Content", ""); }
    if path.starts_with("/ping") {
        return resp("200 OK", &serde_json::json!({"ok": true, "plugin": plugin_alive()}).to_string());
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

fn ensure_started() {
    {
        let mut g = st().lock().unwrap();
        if g.started { return; }
        g.started = true;
    }
    std::thread::spawn(|| match TcpListener::bind(("127.0.0.1", PORT)) {
        Ok(l) => serve(l),
        Err(e) => {
            eprintln!("figma_bridge: порт {} занят: {}", PORT, e);
            st().lock().unwrap().started = false;
        }
    });
    std::thread::spawn(|| {
        if let Ok(l) = TcpListener::bind(("::1", PORT)) { serve(l); }
    });
}

#[tauri::command]
pub fn figma_bridge_start() -> Result<String, String> {
    ensure_started();
    Ok(format!("http://localhost:{}", PORT))
}

#[tauri::command]
pub fn figma_bridge_status() -> Result<serde_json::Value, String> {
    ensure_started();
    let alive = plugin_alive();
    let queued = st().lock().unwrap().queue.len();
    Ok(serde_json::json!({
        "running": true,
        "plugin": alive,
        "queued": queued,
        "url": format!("http://localhost:{}", PORT)
    }))
}

#[tauri::command]
pub fn figma_tools() -> Result<serde_json::Value, String> {
    ensure_started();
    Ok(serde_json::json!([
        {"name":"figma_help","description":"Справка по формату узлов и свойств для figma_create и figma_update. Прочитай перед первым созданием.","inputSchema":{"type":"object","properties":{}}},
        {"name":"figma_info","description":"Файл, страница, выделение. С аргументом fonts возвращает доступные шрифты по подстроке.","inputSchema":{"type":"object","properties":{"fonts":{"type":"string"}}}},
        {"name":"figma_tree","description":"Дерево узлов: страницы и узлы с id, типом, размерами. node_id задаёт корень, depth глубину (по умолчанию 1, максимум 4).","inputSchema":{"type":"object","properties":{"node_id":{"type":"string"},"depth":{"type":"number"}}}},
        {"name":"figma_shot","description":"Экспорт узла (node_id или выделение) в PNG. Возвращает путь к реальному файлу.","inputSchema":{"type":"object","properties":{"node_id":{"type":"string"},"scale":{"type":"number"}}}},
        {"name":"figma_create","description":"Создаёт узлы по спецификации. nodes: массив объектов {type, name, x, y, width, height, fills, children, ...}. parent_id: куда вложить (по умолчанию текущая страница). Формат в figma_help.","inputSchema":{"type":"object","properties":{"parent_id":{"type":"string"},"nodes":{"type":"array","items":{"type":"object"}}},"required":["nodes"]}},
        {"name":"figma_update","description":"Меняет свойства узла: node_id и props (имя, размер, позиция, заливка, текст, раскладка, parent_id для переноса). Для нескольких узлов массив updates из {node_id, props}.","inputSchema":{"type":"object","properties":{"node_id":{"type":"string"},"props":{"type":"object"},"updates":{"type":"array","items":{"type":"object"}}}}},
        {"name":"figma_delete","description":"Удаляет узлы по id.","inputSchema":{"type":"object","properties":{"node_ids":{"type":"array","items":{"type":"string"}}},"required":["node_ids"]}},
        {"name":"figma_select","description":"Выделяет узлы и наводит на них камеру.","inputSchema":{"type":"object","properties":{"node_ids":{"type":"array","items":{"type":"string"}},"zoom":{"type":"boolean"}},"required":["node_ids"]}},
        {"name":"figma_page","description":"Страницы: action list, switch, create, rename (поля id, name, new_name).","inputSchema":{"type":"object","properties":{"action":{"type":"string"},"id":{"type":"string"},"name":{"type":"string"},"new_name":{"type":"string"}},"required":["action"]}},
        {"name":"figma_styles","description":"Стили: action list, create_paint (name, color), create_text (name, fontFamily, fontStyle, fontSize, lineHeight).","inputSchema":{"type":"object","properties":{"action":{"type":"string"},"name":{"type":"string"},"color":{"type":"string"},"fontFamily":{"type":"string"},"fontStyle":{"type":"string"},"fontSize":{"type":"number"},"lineHeight":{"type":"number"}},"required":["action"]}},
        {"name":"figma_vars","description":"Переменные и токены: action list или create. Для create: name коллекции, modes (имена режимов), variables [{name, type COLOR|FLOAT|STRING|BOOLEAN, values {режим: значение}}].","inputSchema":{"type":"object","properties":{"action":{"type":"string"},"name":{"type":"string"},"modes":{"type":"array","items":{"type":"string"}},"variables":{"type":"array","items":{"type":"object"}}},"required":["action"]}},
        {"name":"figma_eval","description":"Выполняет JavaScript Plugin API внутри Figma (async, доступен объект figma, результат через return). Для всего, чего нет в других инструментах.","inputSchema":{"type":"object","properties":{"code":{"type":"string"}},"required":["code"]}}
    ]))
}

#[tauri::command]
pub async fn figma_call(app: tauri::AppHandle, tool: String, arguments: serde_json::Value) -> Result<String, String> {
    ensure_started();
    if !plugin_alive() {
        return Err("Плагин StreamXR Bridge не запущен в Figma. Откройте файл и запустите Plugins -> Development -> StreamXR Bridge.".to_string());
    }
    let id = {
        let mut g = st().lock().unwrap();
        g.seq += 1;
        let id = g.seq;
        let cmd = serde_json::json!({"tool": tool, "args": arguments}).to_string();
        g.queue.push((id, cmd));
        id
    };
    let tid = id;
    let waited = tauri::async_runtime::spawn_blocking(move || -> Result<(bool, String), String> {
        let deadline = Instant::now() + Duration::from_secs(90);
        loop {
            std::thread::sleep(Duration::from_millis(60));
            let got = { st().lock().unwrap().results.remove(&tid) };
            if let Some(r) = got { return Ok(r); }
            if Instant::now() > deadline {
                st().lock().unwrap().queue.retain(|(q, _)| *q != tid);
                return Err("Плагин Figma не ответил за 90 с. Окно Figma должно быть открыто и видимо.".to_string());
            }
        }
    })
    .await
    .map_err(|e| e.to_string())??;
    let (ok, data) = waited;
    if !ok { return Err(data); }
    if tool == "figma_shot" {
        let v: serde_json::Value = serde_json::from_str(&data).unwrap_or(serde_json::Value::Null);
        let bytes: Vec<u8> = v.get("b64").and_then(|x| x.as_str()).map(b64).unwrap_or_default();
        if bytes.is_empty() { return Err("Плагин не вернул изображение.".to_string()); }
        let dir = app.path().app_data_dir().map_err(|e| e.to_string())?.join("figma");
        std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
        let raw_name = v.get("name").and_then(|x| x.as_str()).unwrap_or("frame");
        let name: String = raw_name.chars().map(|c| if c.is_alphanumeric() { c } else { '_' }).take(40).collect();
        let p = dir.join(format!("{}_{}.png", name, id));
        std::fs::write(&p, &bytes).map_err(|e| e.to_string())?;
        return Ok(format!("PNG сохранён: {} ({} байт)", p.to_string_lossy(), bytes.len()));
    }
    Ok(data)
}
