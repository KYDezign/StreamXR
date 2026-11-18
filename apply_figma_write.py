# -*- coding: utf-8 -*-
"""apply_figma_write.py — запись в Figma через мост: создание, правка, стили, переменные, eval."""
import datetime, shutil, subprocess, sys, os, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'frontend' / 'src-tauri' / 'src'
MOD = SRC / 'figma_bridge.rs'
CHAT = ROOT / 'frontend' / 'src' / 'agentChat.js'
PLUG = ROOT / 'figma-bridge'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'figma_write_report.txt'

RUST = r'''// figma_bridge.rs v2 — локальный мост StreamXR <-> плагин Figma.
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
'''

MANIFEST = r'''{
  "name": "StreamXR Bridge",
  "id": "streamxr-bridge",
  "api": "1.0.0",
  "main": "code.js",
  "ui": "ui.html",
  "editorType": ["figma"],
  "documentAccess": "dynamic-page",
  "networkAccess": {
    "allowedDomains": ["none"],
    "devAllowedDomains": ["http://localhost:8765"],
    "reasoning": "Локальный мост StreamXR на этом же компьютере"
  }
}
'''

UI_HTML = r'''<!doctype html>
<meta charset="utf-8">
<script>
var BASE = 'http://localhost:8765';
var lastErr = '';
var connected = false;
function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
function report(text) {
  if (text === lastErr) return;
  lastErr = text;
  parent.postMessage({ pluginMessage: { note: text } }, '*');
}
window.onmessage = async function (ev) {
  var m = ev.data && ev.data.pluginMessage;
  if (!m || !m.id) return;
  try {
    await fetch(BASE + '/result', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(m)
    });
  } catch (e) { report('Bridge: не отправлен результат: ' + e); }
};
async function loop() {
  for (;;) {
    try {
      var r = await fetch(BASE + '/poll');
      var j = await r.json();
      if (!connected) { connected = true; report('Bridge: связь с StreamXR есть'); }
      if (j && j.id) parent.postMessage({ pluginMessage: { id: j.id, cmd: j.cmd } }, '*');
      await sleep(250);
    } catch (e) {
      connected = false;
      report('Bridge: нет связи с ' + BASE + ': ' + e);
      await sleep(1500);
    }
  }
}
loop();
</script>
'''

CODE_JS = r'''// StreamXR Bridge v2 — выполняет команды моста внутри Figma.
figma.showUI(__html__, { visible: false, width: 1, height: 1 });

figma.ui.onmessage = async function (msg) {
  if (msg && msg.note) { figma.notify(String(msg.note), { timeout: 6000 }); return; }
  if (!msg || !msg.id || !msg.cmd) return;
  try {
    const data = await run(msg.cmd.tool, msg.cmd.args || {});
    figma.ui.postMessage({ id: msg.id, ok: true, data: data });
  } catch (e) {
    figma.ui.postMessage({ id: msg.id, ok: false, data: String(e && e.message ? e.message : e) });
  }
};

const HELP = [
  'FIGMA_CREATE: nodes = массив спецификаций, у каждой поле type и свойства. children вкладывает узлы.',
  'type: FRAME, RECTANGLE, ELLIPSE, LINE, TEXT, COMPONENT, INSTANCE (component_id), CLONE (source_id).',
  'Общие: name, x, y, width, height, rotation, opacity, visible, cornerRadius (число или [tl,tr,br,bl]), clipsContent.',
  'Цвет: строка #RRGGBB или #RRGGBBAA. fills: цвет, массив цветов, null (без заливки), либо {type:"GRADIENT_LINEAR", angle:90, stops:[["#000000",0],["#FFFFFF",1]]}.',
  'Обводка: stroke (цвет), strokeWeight, strokeAlign (INSIDE|OUTSIDE|CENTER). Тень: shadow {x,y,blur,spread,color}.',
  'Авто-раскладка (FRAME, COMPONENT): layout "row"|"column"|"none", gap, padding (число или [верх,право,низ,лево]), primaryAlign и counterAlign (MIN|CENTER|MAX|SPACE_BETWEEN), wrap.',
  'Размер внутри авто-раскладки: layoutSizingHorizontal и layoutSizingVertical (FIXED|HUG|FILL). Без width/height рамка с раскладкой получает HUG.',
  'TEXT: characters (или text), fontSize, fontFamily (по умолчанию Inter), fontStyle ("Regular","Medium","Semi Bold","Bold") или fontWeight 400-700, color, textAlign (LEFT|CENTER|RIGHT), lineHeight (px), letterSpacing (px). Если задан width, высота подстраивается.',
  'Стили: fillStyle (id стиля заливки), textStyle (id текстового стиля).',
  'FRAME без fills создаётся прозрачным. Верхнеуровневые узлы без x ставятся правее существующих. После создания узлы выделяются.',
  'FIGMA_UPDATE: props принимает те же свойства, плюс parent_id и index для переноса в другой фрейм.',
  'Шрифты: figma_info {fonts:"Inter"}. Всё нестандартное: figma_eval.'
].join('\n');

async function nodeById(id) {
  const n = figma.getNodeByIdAsync ? await figma.getNodeByIdAsync(String(id)) : figma.getNodeById(String(id));
  if (!n) throw new Error('Узел не найден: ' + id);
  return n;
}

function brief(n) {
  return {
    id: n.id, name: n.name, type: n.type,
    x: Math.round(n.x || 0), y: Math.round(n.y || 0),
    w: Math.round(n.width || 0), h: Math.round(n.height || 0)
  };
}

function tree(n, depth) {
  const o = brief(n);
  if (n.type === 'TEXT') o.text = String(n.characters || '').slice(0, 80);
  if ('children' in n) {
    if (depth > 0) {
      o.children = n.children.slice(0, 100).map(function (c) { return tree(c, depth - 1); });
      if (n.children.length > 100) o.more = n.children.length - 100;
    } else {
      o.childCount = n.children.length;
    }
  }
  return o;
}

function hex(h) {
  let s = String(h).replace('#', '').trim();
  if (s.length === 3) s = s.split('').map(function (c) { return c + c; }).join('');
  if (s.length !== 6 && s.length !== 8) throw new Error('Цвет должен быть #RRGGBB или #RRGGBBAA: ' + h);
  const r = parseInt(s.slice(0, 2), 16) / 255;
  const g = parseInt(s.slice(2, 4), 16) / 255;
  const b = parseInt(s.slice(4, 6), 16) / 255;
  const a = s.length === 8 ? parseInt(s.slice(6, 8), 16) / 255 : 1;
  if (isNaN(r + g + b + a)) throw new Error('Неверный цвет: ' + h);
  return { color: { r: r, g: g, b: b }, a: a };
}

function paint(v) {
  if (v && typeof v === 'object' && v.type && String(v.type).indexOf('GRADIENT') === 0 && v.stops) {
    const ang = (Number(v.angle) || 0) * Math.PI / 180;
    const c = Math.cos(ang), s = Math.sin(ang);
    return {
      type: v.type,
      gradientTransform: [[c, s, 0.5 - 0.5 * c - 0.5 * s], [-s, c, 0.5 + 0.5 * s - 0.5 * c]],
      gradientStops: v.stops.map(function (st) {
        const col = hex(Array.isArray(st) ? st[0] : st.color);
        const pos = Array.isArray(st) ? st[1] : st.pos;
        return { position: Number(pos), color: { r: col.color.r, g: col.color.g, b: col.color.b, a: col.a } };
      })
    };
  }
  if (v && typeof v === 'object' && v.type === 'SOLID') return v;
  if (v && typeof v === 'object' && v.color) {
    const c = hex(v.color);
    return { type: 'SOLID', color: c.color, opacity: v.opacity !== undefined ? Number(v.opacity) : c.a };
  }
  const c2 = hex(v);
  return { type: 'SOLID', color: c2.color, opacity: c2.a };
}

function paints(v) {
  if (v === null || v === false) return [];
  return (Array.isArray(v) ? v : [v]).map(paint);
}

function up(v) { return String(v).toUpperCase(); }
function num(v, d) { return v === undefined || v === null ? d : Number(v); }

function trySet(n, k, v, ctx) {
  try { n[k] = v; } catch (e) { ctx.warn.push(k + ': ' + (e && e.message ? e.message : e)); }
}

function styleOf(p) {
  if (p.fontStyle) return String(p.fontStyle);
  if (p.fontWeight !== undefined) {
    const m = { 100: 'Thin', 200: 'Extra Light', 300: 'Light', 400: 'Regular', 500: 'Medium', 600: 'Semi Bold', 700: 'Bold', 800: 'Extra Bold', 900: 'Black' };
    return m[Number(p.fontWeight)] || 'Regular';
  }
  return null;
}

async function loadNodeFonts(n) {
  if (n.fontName !== figma.mixed) { await figma.loadFontAsync(n.fontName); return; }
  const fonts = n.getRangeAllFontNames(0, n.characters.length);
  for (const f of fonts) await figma.loadFontAsync(f);
}

async function prepareText(n, p) {
  await loadNodeFonts(n);
  if (p.fontFamily || p.fontStyle || p.fontWeight !== undefined) {
    const cur = n.fontName === figma.mixed ? { family: 'Inter', style: 'Regular' } : n.fontName;
    const target = { family: p.fontFamily || cur.family, style: styleOf(p) || cur.style };
    try { await figma.loadFontAsync(target); }
    catch (e) { throw new Error('Шрифт недоступен: ' + target.family + ' ' + target.style + '. Проверьте имя через figma_info {fonts:"..."}'); }
    n.fontName = target;
  }
}

function setPadding(n, p, ctx) {
  const pd = p.padding;
  if (typeof pd === 'number') {
    n.paddingTop = pd; n.paddingRight = pd; n.paddingBottom = pd; n.paddingLeft = pd;
  } else if (Array.isArray(pd) && pd.length === 4) {
    n.paddingTop = Number(pd[0]); n.paddingRight = Number(pd[1]); n.paddingBottom = Number(pd[2]); n.paddingLeft = Number(pd[3]);
  } else if (Array.isArray(pd) && pd.length === 2) {
    n.paddingTop = Number(pd[0]); n.paddingBottom = Number(pd[0]); n.paddingLeft = Number(pd[1]); n.paddingRight = Number(pd[1]);
  }
  if (p.paddingTop !== undefined) n.paddingTop = Number(p.paddingTop);
  if (p.paddingRight !== undefined) n.paddingRight = Number(p.paddingRight);
  if (p.paddingBottom !== undefined) n.paddingBottom = Number(p.paddingBottom);
  if (p.paddingLeft !== undefined) n.paddingLeft = Number(p.paddingLeft);
}

async function applyProps(n, p, ctx) {
  const isText = n.type === 'TEXT';
  if (isText) {
    await prepareText(n, p);
    if (p.characters !== undefined || p.text !== undefined) n.characters = String(p.characters !== undefined ? p.characters : p.text);
    if (p.fontSize !== undefined) n.fontSize = Number(p.fontSize);
    if (p.textAlign) n.textAlignHorizontal = up(p.textAlign);
    if (p.textAlignVertical) n.textAlignVertical = up(p.textAlignVertical);
    if (p.lineHeight !== undefined) n.lineHeight = p.lineHeight === 'auto' ? { unit: 'AUTO' } : { unit: 'PIXELS', value: Number(p.lineHeight) };
    if (p.letterSpacing !== undefined) n.letterSpacing = { unit: 'PIXELS', value: Number(p.letterSpacing) };
    if (p.textCase) n.textCase = up(p.textCase);
    if (p.textAutoResize) n.textAutoResize = up(p.textAutoResize);
    else if (ctx.create && p.width !== undefined) n.textAutoResize = 'HEIGHT';
    if (p.color !== undefined && p.fills === undefined) n.fills = paints(p.color);
  }
  if (p.name !== undefined) n.name = String(p.name);

  const lm = p.layoutMode !== undefined ? p.layoutMode : p.layout;
  if ('layoutMode' in n) {
    if (lm !== undefined) {
      const map = { row: 'HORIZONTAL', horizontal: 'HORIZONTAL', column: 'VERTICAL', vertical: 'VERTICAL', none: 'NONE' };
      n.layoutMode = map[String(lm).toLowerCase()] || up(lm);
    }
    if (p.gap !== undefined) n.itemSpacing = Number(p.gap);
    setPadding(n, p, ctx);
    if (p.primaryAlign) trySet(n, 'primaryAxisAlignItems', up(p.primaryAlign), ctx);
    if (p.counterAlign) trySet(n, 'counterAxisAlignItems', up(p.counterAlign), ctx);
    if (p.wrap !== undefined) trySet(n, 'layoutWrap', p.wrap ? 'WRAP' : 'NO_WRAP', ctx);
    if (p.clipsContent !== undefined) n.clipsContent = !!p.clipsContent;
  }

  if ((p.width !== undefined || p.height !== undefined) && 'resize' in n) {
    const w = p.width !== undefined ? Number(p.width) : n.width;
    const h = p.height !== undefined ? Number(p.height) : n.height;
    n.resize(Math.max(w, 0.01), Math.max(h, 0.01));
  }
  if (ctx.create && 'layoutMode' in n && n.layoutMode !== 'NONE') {
    if (p.width === undefined && p.layoutSizingHorizontal === undefined) trySet(n, 'layoutSizingHorizontal', 'HUG', ctx);
    if (p.height === undefined && p.layoutSizingVertical === undefined) trySet(n, 'layoutSizingVertical', 'HUG', ctx);
  }
  if (p.x !== undefined) trySet(n, 'x', Number(p.x), ctx);
  if (p.y !== undefined) trySet(n, 'y', Number(p.y), ctx);
  if (p.rotation !== undefined && 'rotation' in n) n.rotation = Number(p.rotation);

  if (p.visible !== undefined) n.visible = !!p.visible;
  if (p.opacity !== undefined && 'opacity' in n) n.opacity = Number(p.opacity);
  if (p.fills !== undefined && 'fills' in n) n.fills = paints(p.fills);
  if (p.stroke !== undefined && 'strokes' in n) n.strokes = paints(p.stroke);
  if (p.strokeWeight !== undefined && 'strokeWeight' in n) n.strokeWeight = Number(p.strokeWeight);
  if (p.strokeAlign !== undefined && 'strokeAlign' in n) trySet(n, 'strokeAlign', up(p.strokeAlign), ctx);
  if (p.cornerRadius !== undefined) {
    const cr = p.cornerRadius;
    if (Array.isArray(cr) && cr.length === 4 && 'topLeftRadius' in n) {
      n.topLeftRadius = Number(cr[0]); n.topRightRadius = Number(cr[1]);
      n.bottomRightRadius = Number(cr[2]); n.bottomLeftRadius = Number(cr[3]);
    } else if ('cornerRadius' in n) {
      n.cornerRadius = Number(Array.isArray(cr) ? cr[0] : cr);
    }
  }
  if (p.shadow && 'effects' in n) {
    const s = p.shadow;
    const c = hex(s.color || '#00000040');
    n.effects = [{
      type: 'DROP_SHADOW',
      color: { r: c.color.r, g: c.color.g, b: c.color.b, a: c.a },
      offset: { x: num(s.x, 0), y: num(s.y, 4) },
      radius: num(s.blur, 8), spread: num(s.spread, 0),
      visible: true, blendMode: 'NORMAL'
    }];
  }
  if (p.fillStyle && n.setFillStyleIdAsync) await n.setFillStyleIdAsync(String(p.fillStyle));
  if (p.textStyle && n.setTextStyleIdAsync) await n.setTextStyleIdAsync(String(p.textStyle));

  if (p.layoutSizingHorizontal) trySet(n, 'layoutSizingHorizontal', up(p.layoutSizingHorizontal), ctx);
  if (p.layoutSizingVertical) trySet(n, 'layoutSizingVertical', up(p.layoutSizingVertical), ctx);
  if (p.layoutGrow !== undefined) trySet(n, 'layoutGrow', Number(p.layoutGrow), ctx);
  if (p.layoutAlign) trySet(n, 'layoutAlign', up(p.layoutAlign), ctx);
}

function container(n) {
  if (!('appendChild' in n)) throw new Error('В узел ' + n.id + ' (' + n.type + ') нельзя вкладывать другие узлы');
  return n;
}

async function build(spec, parent, ctx) {
  const t = up(spec.type || 'FRAME');
  let n;
  if (t === 'FRAME') { n = figma.createFrame(); n.fills = []; }
  else if (t === 'RECTANGLE' || t === 'RECT') n = figma.createRectangle();
  else if (t === 'ELLIPSE') n = figma.createEllipse();
  else if (t === 'LINE') n = figma.createLine();
  else if (t === 'TEXT') n = figma.createText();
  else if (t === 'COMPONENT') { n = figma.createComponent(); n.fills = []; }
  else if (t === 'INSTANCE') {
    const c = await nodeById(spec.component_id);
    if (c.type !== 'COMPONENT') throw new Error('component_id не указывает на компонент: ' + spec.component_id);
    n = c.createInstance();
  }
  else if (t === 'CLONE') n = (await nodeById(spec.source_id)).clone();
  else throw new Error('Неизвестный type: ' + spec.type);

  if (parent === figma.currentPage && spec.x === undefined && figma.currentPage.children.length) {
    let maxX = -1e9;
    figma.currentPage.children.forEach(function (c) { maxX = Math.max(maxX, c.x + c.width); });
    spec = Object.assign({}, spec, { x: maxX + 100, y: spec.y !== undefined ? spec.y : 0 });
  }
  container(parent).appendChild(n);
  await applyProps(n, spec, ctx);
  if (Array.isArray(spec.children)) {
    for (const ch of spec.children) await build(ch, n, ctx);
  }
  return n;
}

function result(n) {
  const o = brief(n);
  if ('children' in n && n.children.length) o.children = n.children.map(result);
  return o;
}

function plain(v) {
  if (v === undefined) return null;
  try { return JSON.parse(JSON.stringify(v)); } catch (e) { return String(v); }
}

async function run(tool, args) {
  if (tool === 'figma_help') return HELP;

  if (tool === 'figma_info') {
    const o = {
      file: figma.root.name,
      page: figma.currentPage.name,
      selection: figma.currentPage.selection.map(brief)
    };
    if (args.fonts !== undefined) {
      const q = String(args.fonts).toLowerCase();
      const all = await figma.listAvailableFontsAsync();
      const by = {};
      all.forEach(function (f) {
        if (f.fontName.family.toLowerCase().indexOf(q) >= 0) {
          (by[f.fontName.family] = by[f.fontName.family] || []).push(f.fontName.style);
        }
      });
      o.fonts = Object.keys(by).slice(0, 30).map(function (k) { return { family: k, styles: by[k] }; });
    }
    return o;
  }

  if (tool === 'figma_tree') {
    const depth = Math.min(Math.max(num(args.depth, 1), 0), 4);
    const root = args.node_id ? await nodeById(args.node_id) : figma.currentPage;
    const o = {
      file: figma.root.name,
      page: figma.currentPage.name,
      pages: figma.root.children.map(function (p) { return { id: p.id, name: p.name }; })
    };
    if (root === figma.currentPage) o.nodes = root.children.slice(0, 100).map(function (c) { return tree(c, depth - 1); });
    else o.node = tree(root, depth);
    return o;
  }

  if (tool === 'figma_shot') {
    const node = args.node_id ? await nodeById(args.node_id) : figma.currentPage.selection[0];
    if (!node) throw new Error('Нет выделения и не задан node_id');
    if (typeof node.exportAsync !== 'function') throw new Error('Узел не поддерживает экспорт');
    const scale = Number(args.scale) || 1;
    const bytes = await node.exportAsync({ format: 'PNG', constraint: { type: 'SCALE', value: scale } });
    return { name: node.name || 'frame', b64: figma.base64Encode(bytes) };
  }

  if (tool === 'figma_create') {
    const parent = args.parent_id ? await nodeById(args.parent_id) : figma.currentPage;
    const specs = Array.isArray(args.nodes) ? args.nodes : (args.nodes ? [args.nodes] : []);
    if (!specs.length) throw new Error('nodes пуст');
    const ctx = { create: true, warn: [] };
    const made = [];
    for (const s of specs) made.push(await build(s, parent, ctx));
    if (parent === figma.currentPage || made.length) {
      figma.currentPage.selection = made;
      figma.viewport.scrollAndZoomIntoView(made);
    }
    figma.commitUndo();
    return { created: made.map(result), warnings: ctx.warn };
  }

  if (tool === 'figma_update') {
    const list = Array.isArray(args.updates) && args.updates.length ? args.updates : [{ node_id: args.node_id, props: args.props }];
    const ctx = { create: false, warn: [] };
    const out = [];
    for (const u of list) {
      if (!u || !u.node_id) throw new Error('Не задан node_id');
      const n = await nodeById(u.node_id);
      const p = u.props || {};
      if (p.parent_id) {
        const np = container(await nodeById(p.parent_id));
        if (p.index !== undefined && 'insertChild' in np) np.insertChild(Number(p.index), n);
        else np.appendChild(n);
      }
      await applyProps(n, p, ctx);
      out.push(brief(n));
    }
    figma.commitUndo();
    return { updated: out, warnings: ctx.warn };
  }

  if (tool === 'figma_delete') {
    const ids = Array.isArray(args.node_ids) ? args.node_ids : [];
    if (!ids.length) throw new Error('node_ids пуст');
    let count = 0;
    for (const id of ids) { const n = await nodeById(id); n.remove(); count += 1; }
    figma.commitUndo();
    return { removed: count };
  }

  if (tool === 'figma_select') {
    const nodes = [];
    for (const id of (args.node_ids || [])) nodes.push(await nodeById(id));
    figma.currentPage.selection = nodes;
    if (args.zoom !== false && nodes.length) figma.viewport.scrollAndZoomIntoView(nodes);
    return { selected: nodes.map(brief) };
  }

  if (tool === 'figma_page') {
    const act = String(args.action || 'list');
    const cur = figma.currentPage;
    const find = function () {
      return figma.root.children.find(function (p) { return p.id === args.id || p.name === args.name; });
    };
    if (act === 'create') {
      const pg = figma.createPage();
      pg.name = String(args.name || 'Новая страница');
      await figma.setCurrentPageAsync(pg);
    } else if (act === 'switch') {
      const pg = find();
      if (!pg) throw new Error('Страница не найдена');
      await figma.setCurrentPageAsync(pg);
    } else if (act === 'rename') {
      const pg = find();
      if (!pg) throw new Error('Страница не найдена');
      pg.name = String(args.new_name || pg.name);
    } else if (act !== 'list') throw new Error('action: list, switch, create, rename');
    return {
      current: figma.currentPage.name,
      pages: figma.root.children.map(function (p) { return { id: p.id, name: p.name }; }),
      previous: cur.name
    };
  }

  if (tool === 'figma_styles') {
    const act = String(args.action || 'list');
    if (act === 'list') {
      const ps = await figma.getLocalPaintStylesAsync();
      const ts = await figma.getLocalTextStylesAsync();
      const es = await figma.getLocalEffectStylesAsync();
      return {
        paint: ps.map(function (s) { return { id: s.id, name: s.name }; }),
        text: ts.map(function (s) { return { id: s.id, name: s.name, size: s.fontSize }; }),
        effect: es.map(function (s) { return { id: s.id, name: s.name }; })
      };
    }
    if (act === 'create_paint') {
      const s = figma.createPaintStyle();
      s.name = String(args.name);
      s.paints = paints(args.color);
      figma.commitUndo();
      return { id: s.id, name: s.name };
    }
    if (act === 'create_text') {
      const s = figma.createTextStyle();
      const font = { family: args.fontFamily || 'Inter', style: args.fontStyle || 'Regular' };
      await figma.loadFontAsync(font);
      s.name = String(args.name);
      s.fontName = font;
      if (args.fontSize !== undefined) s.fontSize = Number(args.fontSize);
      if (args.lineHeight !== undefined) s.lineHeight = { unit: 'PIXELS', value: Number(args.lineHeight) };
      figma.commitUndo();
      return { id: s.id, name: s.name };
    }
    throw new Error('action: list, create_paint, create_text');
  }

  if (tool === 'figma_vars') {
    const act = String(args.action || 'list');
    if (act === 'list') {
      const cols = await figma.variables.getLocalVariableCollectionsAsync();
      const vars = await figma.variables.getLocalVariablesAsync();
      return {
        collections: cols.map(function (c) { return { id: c.id, name: c.name, modes: c.modes.map(function (m) { return m.name; }) }; }),
        variables: vars.slice(0, 300).map(function (v) { return { id: v.id, name: v.name, type: v.resolvedType, collection: v.variableCollectionId }; })
      };
    }
    if (act === 'create') {
      const col = figma.variables.createVariableCollection(String(args.name || 'Tokens'));
      const modes = Array.isArray(args.modes) && args.modes.length ? args.modes : ['Default'];
      col.renameMode(col.modes[0].modeId, String(modes[0]));
      for (let i = 1; i < modes.length; i += 1) col.addMode(String(modes[i]));
      const modeId = {};
      col.modes.forEach(function (m) { modeId[m.name] = m.modeId; });
      const made = [];
      for (const v of (args.variables || [])) {
        const type = up(v.type || 'COLOR');
        const vr = figma.variables.createVariable(String(v.name), col, type);
        const vals = v.values || (v.value !== undefined ? (function () { const o = {}; o[modes[0]] = v.value; return o; })() : {});
        for (const k of Object.keys(vals)) {
          if (!modeId[k]) continue;
          let val = vals[k];
          if (type === 'COLOR') { const c = hex(val); val = { r: c.color.r, g: c.color.g, b: c.color.b, a: c.a }; }
          vr.setValueForMode(modeId[k], val);
        }
        made.push({ id: vr.id, name: vr.name });
      }
      figma.commitUndo();
      return { collection: { id: col.id, name: col.name }, variables: made };
    }
    throw new Error('action: list, create');
  }

  if (tool === 'figma_eval') {
    const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
    let fn;
    try { fn = new AsyncFunction('figma', String(args.code || '')); }
    catch (e) { throw new Error('Не удалось разобрать код: ' + (e && e.message ? e.message : e)); }
    const r = await fn(figma);
    figma.commitUndo();
    return plain(r);
  }

  throw new Error('Неизвестный инструмент: ' + tool);
}
'''


def run(cmd, timeout=1200, inp=None):
    p = subprocess.run(cmd, cwd=str(ROOT), input=inp, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=timeout)
    return p.returncode, ((p.stdout or '') + (p.stderr or ''))


def finish(rep, code):
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return code


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Figma: запись, стили, переменные ===', '']
    for p in (MOD, CHAT, PLUG):
        if not p.exists():
            return finish(rep + ['Не найден: ' + str(p)], 1)

    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    bdir = LOGS / ('figma_write_' + ts)
    bdir.mkdir(parents=True, exist_ok=True)
    for f in (MOD, CHAT, PLUG / 'code.js', PLUG / 'ui.html', PLUG / 'manifest.json'):
        if f.exists():
            shutil.copy2(f, bdir / f.name)
    rep.append('Копии: ' + str(bdir))

    (PLUG / 'manifest.json').write_text(MANIFEST, encoding='utf-8')
    (PLUG / 'ui.html').write_text(UI_HTML, encoding='utf-8')
    (PLUG / 'code.js').write_text(CODE_JS, encoding='utf-8')
    MOD.write_text(RUST, encoding='utf-8')
    rep.append('Плагин и Rust-модуль записаны')

    chat = CHAT.read_text(encoding='utf-8-sig', errors='replace')
    if 'figma_bridge_start' not in chat:
        a = "invoke('journal_info').then(setJournalPath).catch(() => {});"
        if a in chat:
            chat = chat.replace(a, a + "\n    invoke('figma_bridge_start').catch(() => {});", 1)
            CHAT.write_text(chat, encoding='utf-8')
            rep.append('agentChat.js: автозапуск моста добавлен')
        else:
            rep.append('agentChat.js: якорь journal_info не найден, мост поднимется после первого сообщения в чате')
    else:
        rep.append('agentChat.js: автозапуск уже есть')

    node = shutil.which('node')
    if node:
        with tempfile.TemporaryDirectory() as tmp:
            for src, name in ((CHAT, 'a.mjs'), (PLUG / 'code.js', 'b.js')):
                cp = Path(tmp) / name
                shutil.copyfile(src, cp)
                code, out = run([node, '--check', str(cp)], timeout=120)
                if code != 0:
                    shutil.copy2(bdir / CHAT.name, CHAT)
                    shutil.copy2(bdir / MOD.name, MOD)
                    return finish(rep + ['Синтаксис ' + src.name + ' сломан, откат. ' + out[-600:]], 1)
        rep.append('node --check: ок')

    rep.append('cargo check...')
    code, out = run(['cargo', 'check', '--manifest-path', 'frontend/src-tauri/Cargo.toml'], timeout=2400)
    if code != 0:
        shutil.copy2(bdir / MOD.name, MOD)
        rep.append('cargo check: ОШИБКА, figma_bridge.rs возвращён из копии. Плагин уже новый, но Rust старый.')
        rep.append(out[-3000:])
        return finish(rep, 1)
    rep.append('cargo check: ок')

    if shutil.which('git'):
        run(['git', 'add', '-A'], timeout=300)
        code, out = run(['git', 'commit', '-m', 'figma bridge v2: запись, стили, переменные'], timeout=300)
        rep.append('Коммит: ' + ('сделан' if code == 0 else out.strip()[-200:]))

    subprocess.run(['taskkill', '/IM', 'streamxr.exe', '/F'], capture_output=True)
    rep.append('Сборка: python auto_builder.py')
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    pr = subprocess.Popen([sys.executable, 'auto_builder.py'], cwd=str(ROOT), stdin=subprocess.PIPE,
                          text=True, encoding='utf-8', errors='replace', env=env)
    pr.communicate(input='да\ny\nyes\n\n\n', timeout=5400)
    rep.append('Код сборки: ' + str(pr.returncode))
    setups = sorted((ROOT / 'release').glob('*setup.exe'), key=lambda f: f.stat().st_mtime)
    rep.append('Последний установщик: ' + (setups[-1].name if setups else 'нет'))
    rep += ['', 'Дальше: установить новую версию, запустить StreamXR, в Figma нажать Cancel на плашке плагина и запустить StreamXR Bridge заново.']
    return finish(rep, pr.returncode)


if __name__ == '__main__':
    sys.exit(main() or 0)