#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Мост StreamXR <-> MCP-клиент v2: чтение проекта + поручения СТРИМу.

  python mcp_bridge.py            -> папки очереди + сервер v2 + проверка + JSON
  python mcp_bridge.py --probe    -> состояние очереди и heartbeat
  python mcp_bridge.py --remove   -> убрать сервер и конфиг
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\XR\StreamXR")
SERVER = ROOT / "tools" / "streamxr_mcp_server.js"
CONFIG = ROOT / "mcp_qwen.json"
PROFILE = Path(os.environ.get("APPDATA", "")) / "com.streamxr.desktop"
BRIDGE = PROFILE / "mcp"
NOTES = []

SERVER_JS = r'''#!/usr/bin/env node
// StreamXR MCP server v2: чтение проекта + поручения через очередь mcp (core_store.rs).
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const readline = require('readline');

const ROOT = 'D:/XR/StreamXR';
const PROFILE = path.join(process.env.APPDATA || '', 'com.streamxr.desktop');
const BRIDGE = path.join(PROFILE, 'mcp');
const SKIP = new Set(['node_modules', 'target', '.git', '.venv', '__pycache__', 'dist', '.quarantine']);
const SIGNS = ['Статус из: todo', "reading 'map'", "reading 'name'",
  'Критерий приёмки не подтверждён', 'вне поручения', 'Нет подтверждённой области Figma',
  'сначала проверьте зависимости', 'некорректный формат вызова'];

function ensureDirs() {
  for (const sub of ['', 'inbox', 'active', 'results']) {
    const p = path.join(BRIDGE, sub);
    if (!fs.existsSync(p)) fs.mkdirSync(p, { recursive: true });
  }
}
function readJson(p, fallback) {
  try { return JSON.parse(fs.readFileSync(p, 'utf8')); } catch (e) { return fallback; }
}
function safe(rel) {
  const full = path.resolve(ROOT, String(rel || ''));
  if (!full.toLowerCase().startsWith(path.resolve(ROOT).toLowerCase())) throw new Error('путь вне проекта');
  return full;
}
function text(full, limit) {
  const rows = fs.readFileSync(full, 'utf8').split(/\r?\n/);
  const max = Number(limit) || 400;
  return rows.length <= max ? rows.join('\n')
    : rows.slice(0, max).join('\n') + '\n… строк всего: ' + rows.length;
}
function walk(folder, out, depth) {
  if (depth > 6 || out.length > 4000) return;
  let items = [];
  try { items = fs.readdirSync(folder, { withFileTypes: true }); } catch (e) { return; }
  for (const item of items) {
    if (SKIP.has(item.name)) continue;
    const full = path.join(folder, item.name);
    if (item.isDirectory()) walk(full, out, depth + 1); else out.push(full);
  }
}
function hex32() { return crypto.randomBytes(16).toString('hex'); }
function heartbeat() { return readJson(path.join(BRIDGE, 'desktop.json'), null); }
function writeJob(job) {
  ensureDirs();
  const final = path.join(BRIDGE, 'inbox', job.id + '.json');
  const tmp = final + '.tmp';
  fs.writeFileSync(tmp, JSON.stringify(job, null, 2), 'utf8');
  fs.renameSync(tmp, final);
  return final;
}
function listDir(sub) {
  try {
    return fs.readdirSync(path.join(BRIDGE, sub)).filter((n) => /^[0-9a-f]{32}\.json$/.test(n));
  } catch (e) { return []; }
}
function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }

const TOOLS = [
  { name: 'sx_brief', description: 'Бриф и правила проекта StreamXR (читать первым)',
    inputSchema: { type: 'object', properties: {} } },
  { name: 'sx_atlas', description: 'Карта репозитория PROJECT_ATLAS.md, можно фильтр',
    inputSchema: { type: 'object', properties: { filter: { type: 'string' } } } },
  { name: 'sx_read', description: 'Прочитать файл проекта по относительному пути',
    inputSchema: { type: 'object', properties: { path: { type: 'string' }, max_lines: { type: 'number' } }, required: ['path'] } },
  { name: 'sx_backlog', description: 'Задачи: live=профиль приложения, repo=репозиторий',
    inputSchema: { type: 'object', properties: { source: { type: 'string' }, status: { type: 'string' } } } },
  { name: 'sx_journal', description: 'Журнал агента: счётчики ошибок и последние записи',
    inputSchema: { type: 'object', properties: { minutes: { type: 'number' }, limit: { type: 'number' } } } },
  { name: 'sx_grep', description: 'Поиск по исходникам регулярным выражением',
    inputSchema: { type: 'object', properties: { pattern: { type: 'string' }, folder: { type: 'string' } }, required: ['pattern'] } },
  { name: 'sx_state', description: 'Версия, установщики, пути профиля и очереди',
    inputSchema: { type: 'object', properties: {} } },
  { name: 'sx_desktop', description: 'Heartbeat приложения: проект, готовность, версия, интерфейс',
    inputSchema: { type: 'object', properties: {} } },
  { name: 'sx_jobs', description: 'Состояние очереди поручений: inbox, active, results',
    inputSchema: { type: 'object', properties: {} } },
  { name: 'sx_submit', description: 'Дать СТРИМу поручение текстом (выполнит агент приложения)',
    inputSchema: { type: 'object', properties: { request: { type: 'string' }, project: { type: 'string' } }, required: ['request'] } },
  { name: 'sx_action', description: 'Вызвать действие интерфейса StreamXR (ui.inspect, open и др.)',
    inputSchema: { type: 'object', properties: { action: { type: 'string' }, arguments: { type: 'object' } }, required: ['action'] } },
  { name: 'sx_result', description: 'Получить результат поручения по id (можно ждать)',
    inputSchema: { type: 'object', properties: { id: { type: 'string' }, wait_seconds: { type: 'number' } }, required: ['id'] } }
];

async function dispatch(name, args) {
  if (name === 'sx_brief') {
    const parts = [];
    for (const rel of ['AI_BRIEF.md', 'REPO_RULES.md', 'REPO_STATE.md']) {
      const full = safe(rel);
      if (fs.existsSync(full)) parts.push('=== ' + rel + ' ===\n' + text(full, 200));
    }
    return parts.join('\n\n') || 'бриф не найден';
  }
  if (name === 'sx_atlas') {
    const full = safe('PROJECT_ATLAS.md');
    if (!fs.existsSync(full)) return 'PROJECT_ATLAS.md нет — запусти repo_warden.py';
    const rows = fs.readFileSync(full, 'utf8').split(/\r?\n/);
    const needle = String(args.filter || '').toLowerCase();
    if (!needle) return rows.slice(0, 400).join('\n') + '\n… всего строк: ' + rows.length;
    return rows.filter((r) => r.toLowerCase().includes(needle)).slice(0, 200).join('\n') || 'совпадений нет';
  }
  if (name === 'sx_read') {
    const full = safe(args.path);
    if (!fs.existsSync(full)) return 'файл не найден: ' + args.path;
    return text(full, args.max_lines);
  }
  if (name === 'sx_backlog') {
    const live = path.join(PROFILE, 'projects', 'streamxr', 'backlog.json');
    const repo = safe('backlog.json');
    const useLive = String(args.source || 'live') !== 'repo';
    const full = useLive && fs.existsSync(live) ? live : repo;
    if (!fs.existsSync(full)) return 'бэклог не найден: ' + full;
    const data = readJson(full, {});
    const list = Array.isArray(data.tasks) ? data.tasks : [];
    const want = String(args.status || '').toLowerCase();
    const rows = list.filter((t) => !want || String(t.status || 'todo').toLowerCase() === want);
    const head = 'источник: ' + full + '\nвсего ' + list.length + ', показано ' + rows.length;
    return head + '\n' + rows.slice(0, 120).map((t) =>
      [t.id, t.pri || '-', t.status || 'todo', String(t.title || '').slice(0, 110)].join(' · ')).join('\n');
  }
  if (name === 'sx_journal') {
    const full = path.join(PROFILE, 'journal.jsonl');
    if (!fs.existsSync(full)) return 'журнал не найден: ' + full;
    const minutes = Number(args.minutes) || 30;
    const since = Date.now() - minutes * 60000;
    const counts = {};
    for (const s of SIGNS) counts[s] = 0;
    const tail = [];
    let total = 0;
    for (const line of fs.readFileSync(full, 'utf8').split(/\r?\n/)) {
      if (!line.trim()) continue;
      let row;
      try { row = JSON.parse(line); } catch (e) { continue; }
      const stamp = Date.parse(String(row.ts || row.time || '').replace(' ', 'T'));
      if (stamp && stamp < since) continue;
      total += 1;
      const blob = JSON.stringify(row);
      for (const s of SIGNS) if (blob.includes(s)) counts[s] += 1;
      tail.push(row);
    }
    const marks = SIGNS.map((s) => (counts[s] ? '!! ' : 'ok ') + s + ' = ' + counts[s]).join('\n');
    const last = tail.slice(-(Number(args.limit) || 25)).map((r) =>
      [r.ts, r.type, r.connector, r.tool, r.status].filter(Boolean).join(' ')).join('\n');
    return 'записей за ' + minutes + ' мин: ' + total + '\n' + marks + '\n\n--- последние ---\n' + last;
  }
  if (name === 'sx_grep') {
    const folder = safe(args.folder || 'frontend/src');
    const rx = new RegExp(String(args.pattern), 'i');
    const files = [];
    walk(folder, files, 0);
    const hits = [];
    for (const full of files) {
      if (!/\.(js|jsx|rs|py|json|md|css|toml)$/i.test(full)) continue;
      let rows;
      try { rows = fs.readFileSync(full, 'utf8').split(/\r?\n/); } catch (e) { continue; }
      for (let i = 0; i < rows.length; i += 1) {
        if (rx.test(rows[i])) {
          hits.push(path.relative(ROOT, full).replace(/\\/g, '/') + ':' + (i + 1) + ': ' + rows[i].trim().slice(0, 160));
          if (hits.length >= 80) return hits.join('\n');
        }
      }
    }
    return hits.join('\n') || 'совпадений нет';
  }
  if (name === 'sx_state') {
    const out = [];
    const conf = safe('frontend/src-tauri/tauri.conf.json');
    if (fs.existsSync(conf)) out.push('версия исходников: ' + (readJson(conf, {}).version || '?'));
    const rel = path.join(ROOT, 'release');
    if (fs.existsSync(rel)) {
      const list = fs.readdirSync(rel).filter((n) => n.endsWith('-setup.exe')).sort();
      out.push('установщиков: ' + list.length + ', последний: ' + (list[list.length - 1] || 'нет'));
    }
    out.push('профиль: ' + PROFILE);
    out.push('очередь: ' + BRIDGE);
    const hb = heartbeat();
    out.push('версия приложения: ' + (hb ? hb.version : 'heartbeat нет'));
    return out.join('\n');
  }
  if (name === 'sx_desktop') {
    const hb = heartbeat();
    if (!hb) return 'desktop.json нет. Открой StreamXR и выбери проект — приложение пишет heartbeat каждые 2 с.';
    const age = Math.round(Date.now() / 1000 - Number(hb.seen || 0));
    const iface = hb.interface || {};
    return ['проект: ' + hb.project, 'готов: ' + hb.ready, 'действия: ' + hb.actionsReady,
      'версия: ' + hb.version, 'heartbeat: ' + age + ' с назад',
      'вид: ' + (iface.view || '?'), 'модель: ' + (iface.model || '?'),
      'провайдер: ' + (iface.provider || '?')].join('\n');
  }
  if (name === 'sx_jobs') {
    ensureDirs();
    const inbox = listDir('inbox');
    const active = listDir('active');
    const results = listDir('results');
    return ['inbox: ' + inbox.length, 'active: ' + active.length, 'results: ' + results.length,
      'последние результаты: ' + results.slice(-8).join(', ')].join('\n');
  }
  if (name === 'sx_submit') {
    const request = String(args.request || '').trim();
    if (!request) throw new Error('пустое поручение');
    if (request.length > 12000) throw new Error('поручение длиннее 12000 символов');
    const hb = heartbeat();
    const project = String(args.project || (hb ? hb.project : '') || '').trim();
    if (!project) throw new Error('неизвестен проект: открой проект в StreamXR или передай project');
    const id = hex32();
    const job = { id, project, request, submittedAt: Date.now() / 1000 };
    writeJob(job);
    return 'поручение поставлено: ' + id + '\nпроект: ' + project +
      '\nготовность приложения: ' + (hb ? hb.ready : 'нет heartbeat') +
      '\nрезультат: sx_result {"id":"' + id + '","wait_seconds":120}';
  }
  if (name === 'sx_action') {
    const action = String(args.action || '').trim();
    if (!action || action.length > 60) throw new Error('недопустимое имя действия');
    const payload = args.arguments && typeof args.arguments === 'object' ? args.arguments : {};
    if (JSON.stringify(payload).length > 120000) throw new Error('аргументы слишком большие');
    const id = hex32();
    writeJob({ id, action, arguments: payload, submittedAt: Date.now() / 1000 });
    return 'действие поставлено: ' + id + ' (' + action + ')';
  }
  if (name === 'sx_result') {
    const id = String(args.id || '').trim();
    if (!/^[0-9a-f]{32}$/.test(id)) throw new Error('id должен быть 32 hex-символа');
    const wait = Math.min(Math.max(Number(args.wait_seconds) || 0, 0), 300);
    const deadline = Date.now() + wait * 1000;
    const resultPath = path.join(BRIDGE, 'results', id + '.json');
    while (true) {
      if (fs.existsSync(resultPath)) return JSON.stringify(readJson(resultPath, {}), null, 2);
      if (Date.now() >= deadline) break;
      await sleep(2000);
    }
    const inInbox = fs.existsSync(path.join(BRIDGE, 'inbox', id + '.json'));
    const inActive = fs.existsSync(path.join(BRIDGE, 'active', id + '.json'));
    const state = inActive ? 'принято приложением, выполняется'
      : inInbox ? 'в очереди, приложение ещё не забрало' : 'не найдено ни в очереди, ни в результатах';
    const hb = heartbeat();
    return 'результата пока нет: ' + state +
      (hb ? '\nпроект: ' + hb.project + ', готов: ' + hb.ready : '\nheartbeat нет — открой StreamXR');
  }
  throw new Error('неизвестный инструмент: ' + name);
}

function send(obj) { process.stdout.write(JSON.stringify(obj) + '\n'); }

async function handle(msg) {
  const method = msg.method;
  if (method === 'initialize') {
    send({ jsonrpc: '2.0', id: msg.id, result: {
      protocolVersion: '2024-11-05', capabilities: { tools: {} },
      serverInfo: { name: 'streamxr', version: '2.0.0' } } });
    return;
  }
  if (method === 'notifications/initialized' || method === 'initialized') return;
  if (method === 'ping') { send({ jsonrpc: '2.0', id: msg.id, result: {} }); return; }
  if (method === 'tools/list') { send({ jsonrpc: '2.0', id: msg.id, result: { tools: TOOLS } }); return; }
  if (method === 'tools/call') {
    const params = msg.params || {};
    let body;
    try { body = await dispatch(params.name, params.arguments || {}); }
    catch (e) { body = 'Ошибка: ' + String((e && e.message) || e); }
    send({ jsonrpc: '2.0', id: msg.id, result: { content: [{ type: 'text', text: String(body) }] } });
    return;
  }
  if (msg.id !== undefined) {
    send({ jsonrpc: '2.0', id: msg.id, error: { code: -32601, message: 'unknown method: ' + method } });
  }
}

ensureDirs();
const rl = readline.createInterface({ input: process.stdin });
rl.on('line', (line) => {
  const raw = line.trim();
  if (!raw) return;
  let msg;
  try { msg = JSON.parse(raw); } catch (e) { return; }
  handle(msg);
});
'''


def run(cmd, cwd=None, timeout=300):
    try:
        line = subprocess.list2cmdline(cmd) if isinstance(cmd, list) and os.name == "nt" else cmd
        proc = subprocess.run(line, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, shell=isinstance(line, str))
        return proc.returncode == 0, (proc.stdout + proc.stderr)
    except (OSError, subprocess.SubprocessError) as err:
        NOTES.append(str(err))
        return False, str(err)


def make_dirs():
    made = []
    for sub in ("", "inbox", "active", "results"):
        target = BRIDGE / sub if sub else BRIDGE
        if not target.exists():
            target.mkdir(parents=True, exist_ok=True)
            made.append(str(target))
    return made


def install():
    node = shutil.which("node")
    if not node:
        print("  Node.js не найден в PATH")
        return False
    SERVER.parent.mkdir(parents=True, exist_ok=True)
    if SERVER.exists():
        shutil.copy2(SERVER, SERVER.with_suffix(".js.bak"))
    SERVER.write_text(SERVER_JS, encoding="utf-8", newline="\n")
    ok, out = run([node, "--check", str(SERVER)])
    print("  синтаксис сервера:", "OK" if ok else "FAIL " + out[-300:])
    if not ok:
        return False
    payload = {"mcpServers": {"streamxr": {
        "command": "node", "args": [str(SERVER).replace("\\", "/")]}}}
    CONFIG.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("  сервер:", SERVER)
    print("  конфиг:", CONFIG)
    print("\n== JSON ДЛЯ КЛИЕНТА ==")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return True


def smoke():
    node = shutil.which("node")
    if not node:
        return
    request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n"
    try:
        proc = subprocess.run([node, str(SERVER)], input=request, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.SubprocessError) as err:
        NOTES.append(str(err))
        return
    names = []
    for chunk in proc.stdout.splitlines():
        try:
            row = json.loads(chunk)
        except ValueError:
            continue
        for tool in (row.get("result") or {}).get("tools", []):
            names.append(tool.get("name"))
    print("  смоук-тест tools/list:", ", ".join(names) if names else "нет ответа")


def probe():
    print("\n== ОЧЕРЕДЬ ==")
    print("  путь:", BRIDGE)
    for sub in ("inbox", "active", "results"):
        folder = BRIDGE / sub
        items = sorted(folder.glob("*.json")) if folder.exists() else []
        print("  " + sub + ":", len(items))
        for item in items[-5:]:
            print("    ", item.name)
    heart = BRIDGE / "desktop.json"
    if heart.exists():
        try:
            data = json.loads(heart.read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            NOTES.append(str(err))
            data = {}
        print("  heartbeat: проект=" + str(data.get("project")) +
              " готов=" + str(data.get("ready")) +
              " версия=" + str(data.get("version")))
    else:
        print("  heartbeat нет — открой StreamXR и выбери проект")
    live = PROFILE / "projects" / "streamxr" / "backlog.json"
    print("  живой бэклог:", live, "существует" if live.exists() else "нет")


def selfcheck():
    ok, out = run([sys.executable, "verify_python.py"], cwd=ROOT, timeout=600)
    mine = [row for row in out.splitlines() if "mcp_bridge.py" in row]
    print("  verify_python:", "OK" if ok else "FAIL")
    for row in mine:
        print("   ", row)


def remove():
    for path in (SERVER, CONFIG):
        if path.exists():
            path.unlink()
            print("  убран:", path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--remove", action="store_true")
    args = parser.parse_args()
    print("Мост StreamXR ↔ MCP-клиент v2 |", ROOT)
    if args.remove:
        remove()
        return
    if args.probe:
        probe()
        return
    print("\n== ОЧЕРЕДЬ ==")
    made = make_dirs()
    print("  создано:", ", ".join(made) if made else "папки уже есть")
    print("\n== УСТАНОВКА ==")
    if install():
        smoke()
    print("\n== КОНТРОЛЁР ==")
    selfcheck()
    print("\n== ДАЛЬШЕ ==")
    print("  1) Qwen → Настройки → MCP → Добавить с использованием JSON → JSON выше")
    print("  2) открой StreamXR, выбери проект StreamXR (приложение пишет heartbeat)")
    print("  3) в чате Qwen: попроси sx_desktop, затем sx_submit с задачей и sx_result")
    if NOTES:
        print("Замечания:", len(NOTES))


if __name__ == "__main__":
    main()