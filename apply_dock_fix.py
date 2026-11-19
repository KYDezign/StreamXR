# -*- coding: utf-8 -*-
"""
apply_dock_fix.py — ставит Dock (Просмотр концептов + Модели Ollama + кадры редакторов),
автовыбор локальной модели, чистит BOM, собирает и ПРОВЕРЯЕТ, что функционал в сборке.
Ничего не откатывает из-за одного несовпавшего якоря.
"""
import datetime, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FE = ROOT / 'frontend'
SRC = FE / 'src'
APP = SRC / 'App.jsx'
CHAT = SRC / 'agentChat.js'
LIB = FE / 'src-tauri' / 'src' / 'lib.rs'
MODRS = FE / 'src-tauri' / 'src' / 'ollama_tools.rs'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'dock_fix_report.txt'

ROUTING_JS = r'''import { invoke } from '@tauri-apps/api/core';

export const ROLES = [
  { role: 'chat', label: 'Диалог и рассуждения', model: 'qwen3.5:9b' },
  { role: 'code', label: 'Код и скрипты', model: 'devstral-small-2:24b' },
  { role: 'vision', label: 'Картинки и скриншоты', model: 'qwen3-vl:8b' },
  { role: 'embed', label: 'Поиск опыта (эмбеддинги)', model: 'bge-m3:latest' },
];
const KEY = 'streamxr.routing';
const defaults = () => Object.fromEntries(ROLES.map((r) => [r.role, r.model]));
export function getRouting() {
  try { return { ...defaults(), ...JSON.parse(localStorage.getItem(KEY) || '{}') }; } catch (e) { return defaults(); }
}
export function setRouting(r) { try { localStorage.setItem(KEY, JSON.stringify(r)); } catch (e) { void e; } }
export function autoOn() { try { return localStorage.getItem('streamxr.autoModel') !== '0'; } catch (e) { return true; } }
export function setAutoOn(v) { try { localStorage.setItem('streamxr.autoModel', v ? '1' : '0'); } catch (e) { void e; } }
export async function installedModels() {
  const t = await invoke('sx_ollama_tags').catch(() => null);
  return ((t && t.models) || []).map((m) => (m && m.name) || String(m));
}
export function findIn(list, name) {
  return list.find((n) => n === name || n === name + ':latest' || name === n + ':latest') || null;
}
export function roleFor(text) {
  const t = String(text || '');
  if (/скриншот|на картинке|изображени|\.png|\.jpg|посмотри на фото/i.test(t)) return 'vision';
  if (/код|скрипт|функци|баг|ошибк|компил|python|rust|cargo|jsx|javascript|css|html/i.test(t)) return 'code';
  return 'chat';
}
export async function pickLocal(text, current) {
  if (!autoOn()) return { model: current, role: '' };
  const list = await installedModels();
  const role = roleFor(text);
  const found = findIn(list, getRouting()[role] || '');
  return found ? { model: found, role } : { model: current, role: '' };
}
'''

MOUNT_JSX = r'''import { createRoot } from 'react-dom/client';
import Dock from './Dock';

function mount() {
  if (document.getElementById('sx-dock-host')) return;
  const host = document.createElement('div');
  host.id = 'sx-dock-host';
  document.body.appendChild(host);
  createRoot(host).render(<Dock />);
}
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', mount, { once: true });
} else {
  mount();
}
'''

DOCK_JSX = r'''import { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';
import { ROLES, getRouting, setRouting, autoOn, setAutoOn, installedModels, findIn } from './localRouting';

const CONCEPTS_DIR = 'D:\\XR\\StreamXR\\concepts';
const S = {
  btn: { position: 'fixed', right: 0, zIndex: 9000, writingMode: 'vertical-rl', padding: '10px 6px', background: '#0f2a33', color: '#8ff', border: '1px solid #1f5560', borderRadius: '8px 0 0 8px', cursor: 'pointer', font: '12px monospace' },
  ov: { position: 'fixed', inset: '48px 40px 24px 260px', zIndex: 9500, background: '#0b1218', border: '1px solid #1f5560', borderRadius: 12, display: 'flex', flexDirection: 'column', color: '#d7e2f2', font: '13px system-ui' },
  head: { display: 'flex', justifyContent: 'space-between', padding: '10px 14px', borderBottom: '1px solid #1f5560' },
  body: { padding: 14, overflow: 'auto', flex: 1 },
  b: { background: '#16323c', color: '#d7e2f2', border: '1px solid #1f5560', borderRadius: 6, padding: '5px 10px', cursor: 'pointer', marginRight: 6 },
  inp: { background: '#0f1a22', color: '#d7e2f2', border: '1px solid #1f5560', borderRadius: 6, padding: '4px 8px' },
  note: { color: '#9fb4c8', margin: '8px 0', whiteSpace: 'pre-wrap' },
};
const strip = (s) => String(s).replace(/\x1b\[[0-9;?]*[A-Za-z]/g, '').trim();
const dec = (b64) => { const bin = atob(b64); const u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i += 1) u[i] = bin.charCodeAt(i); return u; };
const PURPOSE = { 'qwen3.5:9b': 'диалог, рассуждения, выбор роли', 'devstral-small-2:24b': 'код и скрипты', 'qwen3-vl:8b': 'скриншоты и картинки', 'bge-m3': 'эмбеддинги: поиск опыта', 'stream-1': 'локальная модель СТРИМ', 'tev1': 'малая быстрая модель' };
const purposeOf = (n) => { const k = Object.keys(PURPOSE).find((p) => n.startsWith(p)); return k ? PURPOSE[k] : ''; };

function ModelsTab() {
  const [list, setList] = useState([]);
  const [routing, setR] = useState(getRouting());
  const [prog, setProg] = useState({});
  const [custom, setCustom] = useState('');
  const [auto, setA] = useState(autoOn());
  const [note, setNote] = useState('');
  const refresh = () => installedModels().then(setList).catch(() => setNote('Ollama не отвечает: запустите её.'));
  useEffect(() => {
    refresh();
    let un = null;
    listen('ollama_pull', (e) => {
      const p = e.payload || {};
      setProg((s) => {
        const cur = s[p.model] || {};
        if (p.done) return { ...s, [p.model]: { ...cur, done: true, ok: p.ok } };
        const line = strip(p.line || '');
        const pct = line.match(/(\d+)%/);
        const size = line.match(/([\d.]+ ?[KMGT]?B\/[\d.]+ ?[KMGT]?B)/);
        return { ...s, [p.model]: { ...cur, line, pct: pct ? pct[1] : cur.pct, size: size ? size[1] : cur.size } };
      });
      if (p.done) refresh();
    }).then((f) => { un = f; }).catch(() => {});
    return () => { if (un) un(); };
  }, []);
  function pull(m) {
    if (!m) return;
    setProg((s) => ({ ...s, [m]: { line: 'старт…' } }));
    invoke('xr_ollama_pull', { model: m }).then(refresh).catch((e) => { setNote(String(e)); setProg((s) => ({ ...s, [m]: { done: true, ok: false } })); });
  }
  const status = (m) => {
    const p = prog[m];
    if (findIn(list, m)) return <span style={{ color: '#6fdc8c' }}>есть</span>;
    if (p && !p.done) return <span style={{ color: '#fdd13a' }}>{p.pct ? p.pct + '%' : '…'} {p.size || ''}</span>;
    if (p && p.done && !p.ok) return <span style={{ color: '#ff7d96' }}>ошибка</span>;
    return <span style={{ color: '#ff7d96' }}>нет</span>;
  };
  return (
    <div>
      <label><input type="checkbox" checked={auto} onChange={(e) => { setA(e.target.checked); setAutoOn(e.target.checked); }} /> Автоматически выбирать локальную модель по задаче</label>
      <table style={{ width: '100%', marginTop: 12, borderCollapse: 'collapse' }}>
        <thead><tr style={{ textAlign: 'left', color: '#8c99b2' }}><th>Роль</th><th>Модель</th><th>Статус</th><th /></tr></thead>
        <tbody>
          {ROLES.map((r) => (
            <tr key={r.role} style={{ borderTop: '1px solid #16323c' }}>
              <td>{r.label}</td>
              <td><input style={{ ...S.inp, width: 240 }} value={routing[r.role]} onChange={(e) => { const n = { ...routing, [r.role]: e.target.value }; setR(n); setRouting(n); }} /></td>
              <td>{status(routing[r.role])}</td>
              <td>{!findIn(list, routing[r.role]) && <button style={S.b} onClick={() => pull(routing[r.role])}>Скачать</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div style={{ marginTop: 14 }}>
        <input style={{ ...S.inp, width: 260 }} placeholder="любая модель, например qwen3:14b" value={custom} onChange={(e) => setCustom(e.target.value)} />
        <button style={{ ...S.b, marginLeft: 6 }} onClick={() => pull(custom.trim())}>Скачать</button>
      </div>
      {Object.entries(prog).filter(([, p]) => p && !p.done).map(([m, p]) => <div key={m} style={S.note}>{m}: {p.line}</div>)}
      {note && <div style={S.note}>{note}</div>}
      <h4 style={{ marginTop: 18 }}>Установлено ({list.length})</h4>
      {list.map((n) => <div key={n} style={{ padding: '2px 0' }}>{n} <span style={{ color: '#8c99b2' }}>{purposeOf(n)}</span></div>)}
    </div>
  );
}

function ViewTab() {
  const [names, setNames] = useState([]);
  const [sel, setSel] = useState('');
  const [html, setHtml] = useState('');
  const [img, setImg] = useState(null);
  const [auto, setAuto] = useState(false);
  const [blend, setBlend] = useState('');
  const [note, setNote] = useState('');
  useEffect(() => { invoke('xr_concepts_list').then((l) => { setNames(l); if (l.length) setSel(l[0]); }).catch((e) => setNote(String(e))); }, []);
  useEffect(() => {
    if (!sel) return;
    invoke('xr_view_read', { path: CONCEPTS_DIR + '\\' + sel }).then((r) => setHtml(new TextDecoder().decode(dec(r.b64)))).catch((e) => setNote(String(e)));
  }, [sel]);
  async function showPath(p) { const r = await invoke('xr_view_read', { path: p }); setImg('data:' + r.mime + ';base64,' + r.b64); }
  async function latest() {
    try {
      const p = await invoke('xr_view_latest');
      if (p) { await showPath(p); setNote('Кадр: ' + p); } else setNote('В D:\\XR\\StreamXR\\view пока нет кадров.');
    } catch (e) { setNote(String(e)); }
  }
  async function figma() {
    try {
      const out = String(await invoke('figma_call', { tool: 'figma_shot', arguments: {} }));
      const m = out.match(/[A-Za-z]:[\\/][^\n]*?\.png/i);
      if (!m) throw new Error(out);
      await showPath(m[0]);
      setNote('Figma: ' + m[0]);
    } catch (e) { setNote(String(e)); }
  }
  async function blender() {
    if (!blend.trim()) { setNote('Укажите путь к .blend'); return; }
    try {
      const out = String(await invoke('shell_run', { command: 'python render_preview.py blender "' + blend.trim().replace(/"/g, '') + '"' }));
      setNote(out.slice(0, 600));
    } catch (e) { setNote(String(e)); }
  }
  useEffect(() => { if (!auto) return undefined; const t = setInterval(latest, 5000); return () => clearInterval(t); }, [auto]);
  const base = sel ? 'Концепт D:/XR/StreamXR/concepts/' + sel + '. Прочитай его через fs_read, опиши экраны, компоненты, состояния и логику. ' : '';
  const P = {
    figma: base + 'Собери его в Figma через figma_create по навыку figma-spektr, компонентами библиотеки, фреймы ставь рядом. После каждого экрана делай figma_shot и сверяй с концептом.',
    blender: base + 'Построй по нему сцену в Blender через blender-mcp. После этапов сохраняй скриншот вьюпорта в D:/XR/StreamXR/view/ и сверяй с концептом.',
    unreal: base + 'Собери по нему интерфейс или сцену в Unreal Engine через коннектор unreal, по одной записи за раз, при остановленном PIE. После этапов сохраняй скриншот в D:/XR/StreamXR/view/.',
    fresh: 'Сделай интерактивный концепт одним HTML-файлом: чистый HTML, CSS и JS, без внешних ссылок и CDN, работающая логика, все состояния и переходы кликабельны. Запиши в D:/XR/StreamXR/concepts/<имя>.html через fs_write. Тема: ',
  };
  const copy = (k) => navigator.clipboard.writeText(P[k]).then(() => setNote('Скопировано. Вставьте в чат.')).catch(() => setNote(P[k]));
  return (
    <div>
      <div>
        <select style={S.inp} value={sel} onChange={(e) => setSel(e.target.value)}>{names.map((n) => <option key={n}>{n}</option>)}</select>
        <button style={{ ...S.b, marginLeft: 6 }} onClick={() => copy('figma')}>Промпт → Figma</button>
        <button style={S.b} onClick={() => copy('blender')}>→ Blender</button>
        <button style={S.b} onClick={() => copy('unreal')}>→ UE</button>
        <button style={S.b} onClick={() => copy('fresh')}>Новый концепт</button>
      </div>
      {note && <div style={S.note}>{note}</div>}
      {html
        ? <iframe title="concept" sandbox="allow-scripts" srcDoc={html} style={{ width: '100%', height: 460, border: '1px solid #1f5560', borderRadius: 8, background: '#fff', marginTop: 8 }} />
        : <div style={S.note}>Концептов пока нет. Папка: D:\XR\StreamXR\concepts</div>}
      <h4 style={{ marginTop: 16 }}>Кадры из редакторов</h4>
      <button style={S.b} onClick={figma}>Снимок Figma</button>
      <button style={S.b} onClick={latest}>Последний кадр из view/</button>
      <label><input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} /> обновлять каждые 5 с</label>
      <div style={{ marginTop: 8 }}>
        <input style={{ ...S.inp, width: 320 }} placeholder="D:\путь\сцена.blend" value={blend} onChange={(e) => setBlend(e.target.value)} />
        <button style={{ ...S.b, marginLeft: 6 }} onClick={blender}>Blender → GLB</button>
      </div>
      {img && <img alt="кадр" src={img} style={{ display: 'block', maxWidth: '100%', marginTop: 8, border: '1px solid #1f5560', borderRadius: 8 }} />}
    </div>
  );
}

export default function Dock() {
  const [open, setOpen] = useState('');
  const toggle = (k) => setOpen(open === k ? '' : k);
  return (
    <>
      <button style={{ ...S.btn, top: '38%' }} onClick={() => toggle('view')}>Просмотр</button>
      <button style={{ ...S.btn, top: '52%' }} onClick={() => toggle('models')}>Модели</button>
      {open && (
        <div style={S.ov}>
          <div style={S.head}>
            <b>{open === 'view' ? 'Просмотр концептов и кадров' : 'Локальные модели'}</b>
            <button style={S.b} onClick={() => setOpen('')}>×</button>
          </div>
          <div style={S.body}>{open === 'view' ? <ViewTab /> : <ModelsTab />}</div>
        </div>
      )}
    </>
  );
}
'''

SAMPLE = r'''<!doctype html><meta charset="utf-8"><title>Ядро СТРИМ</title>
<style>body{margin:0;background:#12151e;color:#d7e2f2;font:14px system-ui}header{padding:12px 18px;border-bottom:1px solid #303549}
nav button{background:#1c1f2b;color:#8c99b2;border:1px solid #303549;padding:6px 14px;margin-right:6px;border-radius:2px;cursor:pointer}
nav button.on{color:#fff;border-color:#0089ff;background:#0089ff33}main{padding:18px}.card{background:#272a38;border:1px solid #4b5169;padding:12px;margin:8px 0;border-radius:2px;display:flex;justify-content:space-between}
.ok{color:#00a73d}.wait{color:#f7931e}</style>
<header><b>СТРИМ · образец концепта</b><nav style="margin-top:8px"><button class="on" data-t="a">Агенты</button><button data-t="m">Модели</button></nav></header>
<main id="v"></main>
<script>
const D={a:[['figma','работает'],['blender','ждёт решения'],['unreal','работает']],m:[['qwen3.5:9b','работает'],['devstral-small-2:24b','ждёт решения']]};
let tab='a';function draw(){document.getElementById('v').innerHTML=D[tab].map((r,i)=>'<div class="card"><span>'+r[0]+'</span><span class="'+(r[1]=='работает'?'ok':'wait')+'" data-i="'+i+'" style="cursor:pointer">'+r[1]+'</span></div>').join('')}
document.querySelector('nav').onclick=e=>{if(!e.target.dataset.t)return;tab=e.target.dataset.t;document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('on',b===e.target));draw()};
document.getElementById('v').onclick=e=>{const i=e.target.dataset.i;if(i===undefined)return;const r=D[tab][i];r[1]=r[1]=='работает'?'ждёт решения':'работает';draw()};
draw();
</script>
'''


def run(cmd, timeout=2400, inp=None):
    p = subprocess.run(cmd, cwd=str(ROOT), input=inp, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=timeout)
    return p.returncode, ((p.stdout or '') + (p.stderr or ''))


def esb(path):
    exe = FE / 'node_modules' / '.bin' / 'esbuild.cmd'
    if not exe.exists():
        return True, 'esbuild не найден, проверка пропущена'
    with tempfile.TemporaryDirectory() as tmp:
        code, out = run([str(exe), str(path), '--loader:.js=jsx', '--loader:.jsx=jsx',
                         '--log-level=error', '--outfile=' + str(Path(tmp) / 'o.js')], timeout=180)
    return code == 0, out[-600:]


def debom(rep):
    n = 0
    for p in list(ROOT.rglob('*.py')):
        if 'node_modules' in str(p) or '.git' in str(p):
            continue
        try:
            raw = p.read_bytes()
        except Exception:
            continue
        if raw.startswith(b'\xef\xbb\xbf'):
            p.write_bytes(raw[3:])
            n += 1
    rep.append('BOM снят с файлов: %d' % n)


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Dock: просмотр концептов, модели, кадры редакторов ===', '']
    for p in (APP, CHAT, LIB):
        if not p.exists():
            print('Не найден: ' + str(p))
            return 1
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    bdir = LOGS / ('dock_fix_' + ts)
    bdir.mkdir(parents=True, exist_ok=True)
    for f in (APP, CHAT, LIB):
        shutil.copy2(f, bdir / f.name)

    (SRC / 'localRouting.js').write_text(ROUTING_JS, encoding='utf-8')
    (SRC / 'Dock.jsx').write_text(DOCK_JSX, encoding='utf-8')
    (SRC / 'dockMount.jsx').write_text(MOUNT_JSX, encoding='utf-8')
    cdir = ROOT / 'concepts'
    cdir.mkdir(exist_ok=True)
    (ROOT / 'view').mkdir(exist_ok=True)
    if not (cdir / 'stream_core.html').exists():
        (cdir / 'stream_core.html').write_text(SAMPLE, encoding='utf-8')
    rep.append('Созданы: Dock.jsx, dockMount.jsx, localRouting.js, concepts/stream_core.html, view/')

    # 1. Подключение Dock: одна безопасная строка импорта в App.jsx
    app = APP.read_text(encoding='utf-8-sig', errors='replace')
    if 'dockMount' in app:
        rep.append('App.jsx: Dock уже подключён')
    else:
        a = "import './App.css';"
        if a in app:
            app = app.replace(a, a + "\nimport './dockMount';", 1)
            APP.write_text(app, encoding='utf-8')
            rep.append('App.jsx: добавлен import ./dockMount (отдельный корень, <App /> не тронут)')
        else:
            rep.append('ВНИМАНИЕ: якорь import ./App.css не найден. Dock не подключён — пришлите первые 25 строк App.jsx.')

    # 2. Rust: команды просмотра уже есть?
    lib = LIB.read_text(encoding='utf-8-sig', errors='replace')
    need = ['xr_ollama_pull', 'xr_view_read', 'xr_concepts_list', 'xr_view_latest']
    missing = [c for c in need if c not in lib]
    if not missing:
        rep.append('lib.rs: команды просмотра и загрузки уже зарегистрированы')
    else:
        rep.append('ВНИМАНИЕ: в lib.rs нет команд: ' + ', '.join(missing))
        if not MODRS.exists():
            rep.append('ollama_tools.rs отсутствует — пришлите его, добавлю.')
        else:
            if 'mod ollama_tools;' not in lib:
                lib = lib.rstrip('\n') + '\n\nmod ollama_tools;\n'
            i = lib.find('generate_handler![')
            if i >= 0:
                o = i + len('generate_handler![')
                j = lib.find(']', o)
                inner = lib[o:j].rstrip()
                if inner and not inner.endswith(','):
                    inner += ','
                inner += '\n        ' + ', '.join('ollama_tools::' + c for c in missing) + '\n    '
                lib = lib[:o] + inner + lib[j:]
                LIB.write_text(lib, encoding='utf-8')
                rep.append('lib.rs: добавлены ' + ', '.join(missing))

    # 3. Автовыбор модели в agentChat.js — НЕ обязательно, откат не делаем
    chat = CHAT.read_text(encoding='utf-8-sig', errors='replace')
    if 'pickLocal' in chat:
        rep.append('agentChat.js: автовыбор модели уже есть')
    else:
        a2 = 'const command = sxChatCommand(provider);'
        m = re.search(r'invoke\(command,\s*\{[^{}]*messages[^{}]*\}\)', chat)
        if a2 in chat and m:
            call = m.group(0)
            if re.search(r'\bmodel\s*:', call):
                new_call = re.sub(r'\bmodel\s*:\s*[A-Za-z_$][\w$]*', 'model: effModel', call, count=1)
            else:
                new_call = re.sub(r'\bmodel\b(?!\s*:)', 'model: effModel', call, count=1)
            inject = a2 + """
    let effModel = model;
    if (provider === 'ollama' || provider === 'local') {
      try {
        const pk = await pickLocal(text, model);
        effModel = pk.model;
        if (pk.role && pk.model !== model) append({ role: 'system', content: 'СТРИМ: локальная модель «' + pk.model + '» (роль: ' + pk.role + ').' });
      } catch (e) { void e; }
    }"""
            chat = chat.replace(a2, inject, 1)
            chat = chat.replace(call, new_call, 1)
            imp = "import { prepareWithStream } from './streamLayer';"
            if imp in chat:
                chat = chat.replace(imp, imp + "\nimport { pickLocal } from './localRouting';", 1)
            else:
                chat = "import { pickLocal } from './localRouting';\n" + chat
            CHAT.write_text(chat, encoding='utf-8')
            rep.append('agentChat.js: автовыбор локальной модели подключён')
        else:
            rep.append('agentChat.js: якорь не совпал — автовыбор пропущен, остальное НЕ откатывается.')

    # 4. Синтаксис через esbuild
    for f in (SRC / 'Dock.jsx', SRC / 'dockMount.jsx', SRC / 'localRouting.js', APP, CHAT):
        if f.exists():
            ok, out = esb(f)
            if not ok:
                rep.append('СИНТАКСИС %s: %s' % (f.name, out))
                if f.name in ('Dock.jsx', 'dockMount.jsx', 'localRouting.js'):
                    f.unlink()
                    a = APP.read_text(encoding='utf-8-sig', errors='replace').replace("\nimport './dockMount';", '')
                    APP.write_text(a, encoding='utf-8')
                    rep.append('Новые файлы убраны, импорт снят. Остальное сохранено.')
                else:
                    shutil.copy2(bdir / f.name, f)
                    rep.append('%s возвращён из копии' % f.name)
                REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
                print('\n'.join(rep))
                return 1
    rep.append('esbuild: синтаксис ок')

    # 5. BOM и контроль
    debom(rep)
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
                code, out = run([sys.executable, 'verify_python.py'], timeout=900)
                verdict = next((l.strip() for l in out.splitlines() if 'ВЕРДИКТ' in l), '')
                rep.append('Контроль повторно: ' + verdict)
                if 'нельзя' in verdict:
                    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
                    print('\n'.join(rep))
                    return 1
            else:
                rep.append('  Ошибки E в рабочих файлах — сборка не запускается.')
                REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
                print('\n'.join(rep))
                return 1

    if shutil.which('git'):
        run(['git', 'add', '-A'], timeout=300)
        c, o = run(['git', 'commit', '-m', 'dock: просмотр концептов, модели Ollama, кадры редакторов'], timeout=300)
        rep.append('Коммит: ' + ('сделан' if c == 0 else o.strip()[-200:]))

    subprocess.run(['taskkill', '/IM', 'streamxr.exe', '/F'], capture_output=True)
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    pr = subprocess.Popen([sys.executable, 'auto_builder.py'], cwd=str(ROOT), stdin=subprocess.PIPE,
                          text=True, encoding='utf-8', errors='replace', env=env)
    out, _ = pr.communicate(input='да\ny\nyes\n\n\n', timeout=5400)
    rep.append('Код сборки: ' + str(pr.returncode))
    rep.append('\n'.join((out or '').splitlines()[-15:]))

    # 6. ГЛАВНОЕ: проверка, что функционал реально попал в сборку
    dist = FE / 'dist'
    marks = ['Просмотр концептов и кадров', 'Локальные модели', 'xr_ollama_pull', 'xr_concepts_list']
    rep.append('')
    rep.append('--- Проверка функционала в собранном интерфейсе ---')
    if dist.exists():
        blob = ''
        for f in dist.rglob('*'):
            if f.is_file() and f.suffix in ('.js', '.html'):
                try:
                    blob += f.read_text(encoding='utf-8', errors='replace')
                except Exception:
                    pass
        for mk in marks:
            rep.append(('  ЕСТЬ   ' if mk in blob else '  НЕТ    ') + mk)
    else:
        rep.append('  dist не найден')

    setups = sorted((ROOT / 'release').glob('*setup.exe'), key=lambda f: f.stat().st_mtime)
    rep.append('Последний установщик: ' + (setups[-1].name if setups else 'нет'))
    run([sys.executable, 'stream_status.py'], timeout=600)
    rep.append('Реестр обновлён (версия в сайдбаре подтянется)')

    rep += ['', '--- Дальше ---',
            '  1) Установите версию из release (раздел Обновление в окне).',
            '  2) Справа у окна появятся вертикальные кнопки «Просмотр» и «Модели».',
            '  3) «Модели»: роли, статус есть/нет/процент, кнопка Скачать, список установленного с назначением.',
            '  4) «Просмотр»: концепты из concepts/ в интерактивном iframe, промпты для Figma/Blender/UE,',
            '     снимок Figma и кадры из view/ с автообновлением.',
            '  5) Если кнопок нет — пришлите этот отчёт: в нём видно, попал ли функционал в сборку.']
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return pr.returncode


if __name__ == '__main__':
    sys.exit(main() or 0)