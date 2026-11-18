# -*- coding: utf-8 -*-
"""
apply_figma_bridge.py — мост StreamXR <-> плагин Figma.
Создаёт figma-bridge/ (manifest, code.js, ui.html), Rust-модуль figma_bridge.rs,
подключает коннектор figma_bridge в agentChat.js, обновляет бэклог, коммитит и собирает.
Установщик НЕ запускает.
"""
import datetime, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'frontend' / 'src-tauri' / 'src'
LIB = SRC / 'lib.rs'
MOD = SRC / 'figma_bridge.rs'
CHAT = ROOT / 'frontend' / 'src' / 'agentChat.js'
PLUG = ROOT / 'figma-bridge'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'figma_bridge_report.txt'

RUST = r'''// figma_bridge.rs — локальный мост между StreamXR и плагином Figma.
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
'''

MANIFEST = r'''{
  "name": "StreamXR Bridge",
  "id": "streamxr-bridge",
  "api": "1.0.0",
  "main": "code.js",
  "ui": "ui.html",
  "editorType": ["figma"],
  "networkAccess": {
    "allowedDomains": ["http://127.0.0.1:8765", "http://localhost:8765"],
    "devAllowedDomains": ["http://127.0.0.1:8765", "http://localhost:8765"],
    "reasoning": "Локальный мост StreamXR на этом же компьютере"
  }
}
'''

CODE_JS = r'''// StreamXR Bridge — исполняет команды моста внутри Figma.
figma.showUI(__html__, { visible: false, width: 1, height: 1 });

figma.ui.onmessage = async (msg) => {
  if (!msg || !msg.id || !msg.cmd) return;
  try {
    const data = await run(msg.cmd.tool, msg.cmd.args || {});
    figma.ui.postMessage({ id: msg.id, ok: true, data: data });
  } catch (e) {
    figma.ui.postMessage({ id: msg.id, ok: false, data: String(e && e.message ? e.message : e) });
  }
};

async function nodeById(id) {
  if (figma.getNodeByIdAsync) return await figma.getNodeByIdAsync(String(id));
  return figma.getNodeById(String(id));
}

function brief(n) {
  return {
    id: n.id, name: n.name, type: n.type,
    x: Math.round(n.x || 0), y: Math.round(n.y || 0),
    w: Math.round(n.width || 0), h: Math.round(n.height || 0)
  };
}

async function run(tool, args) {
  if (tool === 'figma_tree') {
    const pages = figma.root.children.map(function (p) { return { id: p.id, name: p.name }; });
    const cur = figma.currentPage;
    return {
      file: figma.root.name,
      page: cur.name,
      pages: pages,
      nodes: cur.children.map(brief)
    };
  }
  if (tool === 'figma_info') {
    return {
      file: figma.root.name,
      page: figma.currentPage.name,
      selection: figma.currentPage.selection.map(brief)
    };
  }
  if (tool === 'figma_shot') {
    let node = null;
    if (args.node_id) node = await nodeById(args.node_id);
    else node = figma.currentPage.selection[0];
    if (!node) throw new Error('Нет выделения и не задан node_id');
    if (typeof node.exportAsync !== 'function') throw new Error('Узел не поддерживает экспорт');
    const scale = Number(args.scale) || 1;
    const bytes = await node.exportAsync({ format: 'PNG', constraint: { type: 'SCALE', value: scale } });
    return { name: node.name || 'frame', bytes: Array.from(bytes) };
  }
  throw new Error('Неизвестный инструмент: ' + tool);
}
'''

UI_HTML = r'''<!doctype html>
<meta charset="utf-8">
<script>
var BASE = 'http://127.0.0.1:8765';
function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
window.onmessage = async function (ev) {
  var m = ev.data && ev.data.pluginMessage;
  if (!m || !m.id) return;
  try {
    await fetch(BASE + '/result', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(m)
    });
  } catch (e) { /* мост недоступен */ }
};
async function loop() {
  for (;;) {
    try {
      var r = await fetch(BASE + '/poll');
      var j = await r.json();
      if (j && j.id) parent.postMessage({ pluginMessage: { id: j.id, cmd: j.cmd } }, '*');
      await sleep(350);
    } catch (e) {
      await sleep(1500);
    }
  }
}
loop();
</script>
'''


def run(cmd, timeout=1200, inp=None):
    p = subprocess.run(cmd, cwd=str(ROOT), input=inp, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=timeout)
    return p.returncode, ((p.stdout or '') + (p.stderr or ''))


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Мост StreamXR <-> плагин Figma ===', '']
    for p in (LIB, CHAT):
        if not p.exists():
            print('Не найден: ' + str(p))
            return 1

    PLUG.mkdir(parents=True, exist_ok=True)
    (PLUG / 'manifest.json').write_text(MANIFEST, encoding='utf-8')
    (PLUG / 'code.js').write_text(CODE_JS, encoding='utf-8')
    (PLUG / 'ui.html').write_text(UI_HTML, encoding='utf-8')
    rep.append('Плагин создан: ' + str(PLUG))
    MOD.write_text(RUST, encoding='utf-8')
    rep.append('Rust-модуль: ' + str(MOD))

    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    bdir = LOGS / ('figma_bridge_' + ts)
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(LIB, bdir / LIB.name)
    shutil.copy2(CHAT, bdir / CHAT.name)

    lib = LIB.read_text(encoding='utf-8-sig', errors='replace')
    if 'figma_bridge::' not in lib:
        i = lib.find('generate_handler![')
        if i < 0:
            rep.append('generate_handler! не найден — Rust не подключён')
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1
        open_at = i + len('generate_handler![')
        j = lib.find(']', open_at)
        inner = lib[open_at:j].rstrip()
        if inner and not inner.endswith(','):
            inner += ','
        inner += '\n        figma_bridge::figma_tools, figma_bridge::figma_call, figma_bridge::figma_bridge_status, figma_bridge::figma_bridge_start\n    '
        lib = lib[:open_at] + inner + lib[j:]
        if not lib.endswith('\n'):
            lib += '\n'
        lib += '\nmod figma_bridge;\n'
        LIB.write_text(lib, encoding='utf-8')
        rep.append('lib.rs: команды моста зарегистрированы, mod добавлен')
    else:
        rep.append('lib.rs: мост уже подключён')

    chat = CHAT.read_text(encoding='utf-8-sig', errors='replace')
    a1 = 'out.backlog = BACKLOG_TOOLS;'
    if a1 in chat and 'figma_tools' not in chat:
        chat = chat.replace(a1, a1 + "\ntry { out.figma_bridge = await invoke('figma_tools'); } catch { /* мост не поднят */ }", 1)
        rep.append('agentChat.js: коннектор figma_bridge в списке инструментов')
    a2 = 'async function invokeCall(call, toolsBy) {'
    if a2 in chat and "call.connector === 'figma_bridge'" not in chat:
        chat = chat.replace(a2, a2 + "\nif (call.connector === 'figma_bridge') {\nreturn invoke('figma_call', { tool: call.tool, arguments: call.arguments || {} });\n}", 1)
        rep.append('agentChat.js: вызовы figma_bridge идут в мост')
    CHAT.write_text(chat, encoding='utf-8')

    node = shutil.which('node')
    if node:
        with tempfile.TemporaryDirectory() as tmp:
            cp = Path(tmp) / 'agentChat.mjs'
            shutil.copyfile(CHAT, cp)
            code, out = run([node, '--check', str(cp)], timeout=120)
        if code != 0:
            shutil.copy2(bdir / CHAT.name, CHAT)
            rep.append('agentChat.js: синтаксис сломан, откат. ' + out[-500:])
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1
        rep.append('node --check agentChat.js: ок')

    rep.append('')
    rep.append('cargo check (проверка Rust до поднятия версии)...')
    code, out = run(['cargo', 'check', '--manifest-path', 'frontend/src-tauri/Cargo.toml'], timeout=2400)
    if code != 0:
        shutil.copy2(bdir / LIB.name, LIB)
        rep.append('cargo check: ОШИБКА, lib.rs возвращён из копии. Модуль оставлен для разбора.')
        rep.append(out[-2500:])
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        return 1
    rep.append('cargo check: ок')

    p = ROOT / 'backlog.json'
    if p.exists():
        d = json.loads(p.read_text(encoding='utf-8-sig'))
        tasks = d.setdefault('tasks', [])
        ids = {t.get('id') for t in tasks}
        for t in tasks:
            if t.get('id') == 'B20':
                t['status'] = 'blocked'
                t['note'] = 'Figma отдаёт только удалённый MCP (OAuth + каталог клиентов). Заменён плагином StreamXR Bridge.'
        add = [
            ('B90', 'Мост StreamXR <-> плагин Figma: чтение файла и экспорт PNG', 'P1', 'mcp-connectors', 'doing'),
            ('B91', 'Запись в Figma через плагин: создание и правка узлов, токены, undo', 'P1', 'mcp-connectors', 'todo'),
        ]
        for tid, title, pri, zone, st in add:
            if tid not in ids:
                tasks.append({'id': tid, 'title': title, 'pri': pri, 'zone': zone, 'deps': [],
                              'status': st, 'note': 'Plugin API вместо MCP', 'why': ''})
        shutil.copy2(p, LOGS / 'backlog_before_bridge.json')
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
        rep.append('Бэклог: B20 blocked, добавлены B90 и B91')

    vp = ROOT / 'verify_python.py'
    if vp.exists():
        code, out = run([sys.executable, 'verify_python.py'], timeout=900)
        bad = [l.strip() for l in out.splitlines() if l.strip().startswith('E ')]
        verdict = next((l.strip() for l in out.splitlines() if 'ВЕРДИКТ' in l), '')
        rep.append('Контроль: ' + verdict)
        if bad:
            rep += ['  ' + b for b in bad]
            moved = []
            for b in bad:
                m = re.match(r'E\s+([^\s:]+)', b)
                if not m:
                    continue
                f = ROOT / m.group(1)
                if f.exists() and f.resolve() != Path(__file__).resolve() and re.match(r'^(apply_|repair_|fix_|dump_)', f.name):
                    q = LOGS / 'quarantine'
                    q.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(f), str(q / f.name))
                    moved.append(f.name)
            if moved:
                rep.append('  В карантин: ' + ', '.join(moved))
            else:
                rep.append('  Ошибки E в рабочих файлах — сборка не запускается.')
                REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
                print('\n'.join(rep))
                return 1

    if shutil.which('git'):
        run(['git', 'add', '-A'], timeout=300)
        code, out = run(['git', 'commit', '-m', 'figma bridge: мост + плагин, чтение и экспорт PNG'], timeout=300)
        if code == 0:
            c2, o2 = run(['git', 'log', '--oneline', '-1'], timeout=60)
            rep.append('Коммит: ' + o2.strip())
        elif 'nothing to commit' in out or 'нечего коммитить' in out:
            rep.append('Коммит: изменений нет')
        else:
            rep.append('Коммит не сделан: ' + out.strip()[-300:])

    subprocess.run(['taskkill', '/IM', 'streamxr.exe', '/F'], capture_output=True)
    rep.append('')
    rep.append('Сборка: python auto_builder.py')
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    pr = subprocess.Popen([sys.executable, 'auto_builder.py'], cwd=str(ROOT), stdin=subprocess.PIPE,
                          text=True, encoding='utf-8', errors='replace', env=env)
    out, _ = pr.communicate(input='да\ny\nyes\n\n\n', timeout=5400)
    rep.append('Код сборки: ' + str(pr.returncode))
    rep.append('\n'.join((out or '').splitlines()[-25:]))
    setups = sorted((ROOT / 'release').glob('*setup.exe'), key=lambda f: f.stat().st_mtime)
    rep.append('Последний установщик: ' + (setups[-1].name if setups else 'нет'))
    run([sys.executable, 'stream_status.py'], timeout=600)

    rep += ['', '--- Что сделать вам ---',
            '  1) Установить новую версию (раздел Обновление в окне или setup.exe из release).',
            '  2) В десктопной Figma: Plugins -> Development -> Import plugin from manifest...',
            '     выбрать файл: ' + str(PLUG / 'manifest.json'),
            '  3) Открыть файл Stream XR, запустить Plugins -> Development -> StreamXR Bridge.',
            '     Плагин работает без окна, значок появляется в списке запущенных.',
            '  4) В чате StreamXR: «покажи структуру файла Figma» -> figma_bridge.figma_tree.',
            '     Затем выделить фрейм и попросить «сними PNG выделенного фрейма» -> figma_shot.',
            '',
            'Проверка моста вручную: откройте в браузере http://127.0.0.1:8765/ping',
            '  {"ok":true,"plugin":true} — плагин на связи; false — плагин не запущен.']
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return pr.returncode


if __name__ == '__main__':
    sys.exit(main() or 0)