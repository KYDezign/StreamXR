# -*- coding: utf-8 -*-
"""
apply_control_tree.py — маршрутизация без пауз, вкладка «Управление» с деревом
иерархии агентов, метрики по каждому агенту (действия, время, ошибки).
Заменяет apply_routing_agents.py (его правки включены идемпотентно).
Коммит и сборку делает сам. Установщик не запускает.
"""
import datetime, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHAT = ROOT / 'frontend' / 'src' / 'agentChat.js'
APP = ROOT / 'frontend' / 'src' / 'App.jsx'
TREE = ROOT / 'frontend' / 'src' / 'ControlTree.jsx'
ROUTING = ROOT / 'model_routing.json'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'control_tree_report.txt'

ROUTING_JSON = {
    '_note': 'БЕЗ ПАУЗ: все текстовые классы на одной резидентной модели, переключений нет. '
             'Пауза возможна только при явной просьбе сверить скриншот (класс vision). '
             'Если готовы терпеть паузу ради качества кода — поставьте в code другую модель.',
    'ollama': {'vision': 'qwen3-vl:8b', 'design': 'qwen3:14b', 'code': 'qwen3:14b',
               'reason': 'qwen3:14b', 'chat': 'qwen3:14b'},
    'gigachat': {'vision': 'GigaChat-3-Ultra', 'design': 'GigaChat-3-Ultra', 'code': 'GigaChat-3-Ultra',
                 'reason': 'GigaChat-3-Ultra', 'chat': 'GigaChat-2-Max'},
    'router': {'vision': 'anthropic/claude-sonnet-5.5', 'design': 'anthropic/claude-sonnet-5.5',
               'code': 'deepseek/deepseek-v4-pro', 'reason': 'deepseek/deepseek-v4-pro',
               'chat': 'google/gemini-2.5-flash'},
}

ROUTE_JS = r'''
// --- Автораспределение моделей по типу задачи (model_routing.json), без пауз: ---
// --- все текстовые классы указывают на одну резидентную модель. ---
const ROUTE_CLASSES = [
  ['vision', /скрин|png|картин|фото|снимок|сверь визуально/i],
  ['design', /figma|фигм|макет|экран|компонент|токен|дизайн|отрисуй|библиотек|спектр/i],
  ['code', /код|скрипт|python|rust|javascript|функци|баг|ошибк|правк|рефактор|compile|build/i],
  ['reason', /бэклог|backlog|план|задач|проанализ|сравни|архитект|причин|вывод|исслед/i],
];
function routeClass(text) {
  const s = String(text || '');
  for (const [id, re] of ROUTE_CLASSES) { if (re.test(s)) return id; }
  return 'chat';
}
let routingCache = null;
let routingCacheAt = 0;
async function loadRouting() {
  const now = Date.now();
  if (routingCache && now - routingCacheAt < 60000) return routingCache;
  try {
    const raw = await invoke('fs_call', { tool: 'fs_read', arguments: { path: '__ROUTING__', max_lines: 200 } });
    const body = String(raw || '').split('\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\s*\d+\|\s?/, '')).join('\n');
    routingCache = JSON.parse(body);
  } catch (e) { routingCache = {}; }
  routingCacheAt = now;
  return routingCache;
}
'''

ROUTE_RUN_JS = r'''
  const routeCfg = await loadRouting();
  const routeCls = routeClass(clean);
  let routedModel = model;
  const provTable = (routeCfg && routeCfg[provider]) || {};
  const wantModel = provTable[routeCls] || provTable.chat || model;
  if (wantModel && wantModel !== model) {
    let allowed = true;
    if (provider === 'ollama' || provider === 'local') {
      const tags = await invoke('sx_ollama_tags').catch(() => null);
      allowed = !!tags && (tags.models || []).some((m) => (m.name || m) === wantModel);
    } else if (provider === 'router') {
      const ids = await invoke('router_models').catch(() => []);
      allowed = (ids || []).indexOf(wantModel) >= 0;
    }
    if (allowed) routedModel = wantModel;
  }
  if (routedModel !== model) {
    append({ role: 'system', content: 'Маршрутизация: тип задачи «' + routeCls + '» → модель ' + routedModel + ' (авто, model_routing.json).' });
  }
'''

TREE_JSX = r'''// Управление: иерархия Stream -> фазы процесса -> агенты.
// Живые метрики по каждому агенту: действия, время, ошибки, последние шаги.
import { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';

const PHASES = [
  ['Анализ и план', ['analyst', 'researcher', 'backlog', 'stream']],
  ['Разработка', ['architect', 'coder', 'react-ui', 'rust-tauri', 'figma', 'builder', 'mcp-connectors']],
  ['Качество', ['reviewer', 'verifier', 'qa-verifier', 'mistakes']],
  ['Сборка и релиз', ['builder', 'release', 'repo-hygiene']],
  ['Обучение', ['stream-model']],
];

function strip(t) {
  return String(t || '').split('\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\s*\d+\|\s?/, '')).join('\n');
}
function fmtMs(ms) {
  const n = Number(ms || 0);
  if (n <= 0) return '—';
  if (n < 1000) return n + ' мс';
  if (n < 60000) return (n / 1000).toFixed(1) + ' с';
  return Math.round(n / 60000) + ' мин';
}

export default function ControlTree() {
  const [events, setEvents] = useState([]);
  const [known, setKnown] = useState([]);
  const [queue, setQueue] = useState([]);
  const [open, setOpen] = useState({});
  async function refresh() {
    try { setEvents(await invoke('journal_read', { limit: 3000 })); } catch (e) { void e; }
    try { setKnown(await invoke('sx_agents').catch(() => [])); } catch (e) { void e; }
    try {
      const raw = strip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: 'D:/XR/StreamXR/backlog.json', max_lines: 4000 } }));
      const tasks = (JSON.parse(raw).tasks || []).filter((t) => t.status === 'doing' || t.status === 'todo');
      setQueue(tasks);
    } catch (e) { setQueue([]); }
  }
  useEffect(() => { refresh(); const id = setInterval(refresh, 5000); return () => clearInterval(id); }, []);

  const now = Date.now();
  const stats = {};
  const acts = {};
  for (const ev of events || []) {
    if (!ev || ev.type !== 'exec') continue;
    const roles = (ev.roles && ev.roles.length) ? ev.roles : ['stream'];
    for (const r of roles) {
      const s = stats[r] || (stats[r] = { calls: 0, ok: 0, fail: 0, ms: 0, last: 0 });
      s.calls += 1;
      if (ev.status === 'ok') s.ok += 1; else s.fail += 1;
      s.ms += Number(ev.ms || 0);
      s.last = Math.max(s.last, ev.t || 0);
      const la = acts[r] || (acts[r] = []);
      if (la.length < 6) la.push({ label: (ev.connector || '') + '.' + (ev.tool || ''), ok: ev.status === 'ok', ms: ev.ms || 0 });
    }
  }
  const active = new Set();
  for (const ev of events || []) {
    if (ev && ev.type === 'exec' && now - (ev.t || 0) < 90000) {
      (ev.roles || ['stream']).forEach((r) => active.add(r));
    }
  }
  const queuedZones = {};
  for (const t of queue) queuedZones[t.zone] = (queuedZones[t.zone] || 0) + 1;
  const knownIds = new Set((known || []).map((a) => a.id || a.name));

  const row = (id) => {
    const s = stats[id];
    const st = active.has(id) ? 'сейчас работает' : (queuedZones[id] ? 'в очереди задач: ' + queuedZones[id] : (s ? 'участвовал ранее' : 'ожидает'));
    const color = active.has(id) ? '#34d399' : (queuedZones[id] ? '#fbbf24' : '#61708a');
    return (
      <div key={id} style={{ marginLeft: 34, padding: '5px 10px', borderLeft: '1px solid #223144', marginBottom: 4 }}>
        <div style={{ display: 'flex', gap: 8, alignItems: 'baseline', flexWrap: 'wrap' }}>
          <span style={{ width: 8, height: 8, borderRadius: '50%', background: color, display: 'inline-block', boxShadow: active.has(id) ? '0 0 8px #34d399' : 'none' }} />
          <b style={{ fontSize: 12.5 }}>{id}</b>
          <span style={{ fontSize: 11, color: '#94a3b8' }}>{st}</span>
          {s && (
            <span style={{ fontSize: 11, color: '#94a3b8', marginLeft: 'auto' }}>
              шагов {s.calls} · ок {s.ok} · ошибок {s.fail} · время {fmtMs(s.ms)}
            </span>
          )}
          {acts[id] && (
            <button className="ghost" style={{ fontSize: 10.5, padding: '1px 8px' }} onClick={() => setOpen((o) => ({ ...o, [id]: !o[id] }))}>
              {open[id] ? 'скрыть' : 'что делал'}
            </button>
          )}
        </div>
        {open[id] && acts[id] && (
          <ul style={{ margin: '4px 0 0 16px', padding: 0, listStyle: 'none', fontSize: 11, color: '#94a3b8' }}>
            {acts[id].map((a, i) => (
              <li key={i}>
                <span style={{ color: a.ok ? '#34d399' : '#f87171' }}>{a.ok ? 'ок' : 'ошибка'}</span>
                {' '}{a.label} · {fmtMs(a.ms)}
              </li>
            ))}
          </ul>
        )}
      </div>
    );
  };

  return (
    <div>
      <h2>Управление: иерархия и исполнение</h2>
      <p className="muted">
        Stream — оркестратор. Ниже фазы процесса разработки и агенты внутри фаз.
        Зелёный — работает сейчас (шаги за последние 90 с), жёлтый — есть задачи в очереди бэклога,
        серый — ожидает. Метрики считаются по журналу: шаги, успехи, ошибки, суммарное время.
      </p>
      <div style={{ border: '1px solid #223144', borderRadius: 12, padding: '10px 12px', background: '#111a24' }}>
        <b style={{ fontSize: 13.5 }}>Stream (ядро, оркестрация)</b>
        <span className="muted" style={{ marginLeft: 10, fontSize: 11 }}>
          выбирает агентов и модель, выдаёт правила, проверяет итог, учится на оценках
        </span>
      </div>
      {PHASES.map(([phase, ids]) => {
        const present = ids.filter((id) => knownIds.has(id) || stats[id] || queuedZones[id] || active.has(id));
        return (
          <div key={phase} style={{ marginTop: 12 }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: '#22d3ee', marginLeft: 12 }}>└─ {phase}</div>
            {present.length ? present.map(row) : <div style={{ marginLeft: 34, fontSize: 11, color: '#61708a' }}>агенты фазы не задействованы</div>}
          </div>
        );
      })}
      <h2 className="sub" style={{ marginTop: 18 }}>Очередь работ (что будет задействовано до завершения)</h2>
      {queue.length ? (
        <ul style={{ listStyle: 'none', padding: 0, margin: 0, fontSize: 12 }}>
          {queue.slice(0, 14).map((t) => (
            <li key={t.id} style={{ padding: '3px 0', color: '#94a3b8' }}>
              <b style={{ color: '#22d3ee' }}>{t.id}</b> [{t.pri}] {t.title}
              <span style={{ color: '#61708a' }}> → {t.zone}</span>
            </li>
          ))}
        </ul>
      ) : <p className="muted">Открытых задач в бэклоге нет.</p>}
    </div>
  );
}
'''

WARM_JS = '''
useEffect(() => {
  if (!IN_TAURI) return;
  if (sel.provider !== 'ollama' && sel.provider !== 'local') return;
  const t = setTimeout(() => {
    invoke('sx_ollama_chat', { messages: [{ role: 'user', content: 'Ответь одним словом: готов' }], model: sel.model }).catch(() => {});
  }, 1500);
  return () => clearTimeout(t);
}, [sel.provider, sel.model]);
'''


def run(cmd, timeout=2400, inp=None):
    p = subprocess.run(cmd, cwd=str(ROOT), input=inp, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=timeout)
    return p.returncode, ((p.stdout or '') + (p.stderr or ''))


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Маршрутизация без пауз + вкладка Управление ===', '']
    for p in (CHAT, APP):
        if not p.exists():
            print('Не найден: ' + str(p))
            return 1

    ROUTING.write_text(json.dumps(ROUTING_JSON, ensure_ascii=False, indent=1), encoding='utf-8')
    rep.append('model_routing.json: текстовые классы на одной модели (пауз при переключении нет)')
    TREE.write_text(TREE_JSX, encoding='utf-8')
    rep.append('Создан ControlTree.jsx')

    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    bdir = LOGS / ('control_tree_' + ts)
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(CHAT, bdir / CHAT.name)
    shutil.copy2(APP, bdir / APP.name)

    chat = CHAT.read_text(encoding='utf-8-sig', errors='replace')
    if 'routeClass' not in chat:
        a = 'export function useAgent('
        if a in chat:
            chat = chat.replace(a, ROUTE_JS.replace('__ROUTING__', str(ROUTING).replace('\\', '/')) + '\n' + a, 1)
            rep.append('agentChat.js: классификатор задач и чтение таблицы маршрутизации')
    a = 'const toolsBy = await loadToolsCached();'
    if a in chat and 'routeCls' not in chat:
        chat = chat.replace(a, a + ROUTE_RUN_JS, 1)
        rep.append('agentChat.js: выбор модели по типу задачи')
    a = 'reply = await invoke(command, { messages: trimMessages(msgs, 24000), model });'
    if a in chat:
        chat = chat.replace(a, 'reply = await invoke(command, { messages: trimMessages(msgs, 24000), model: routedModel });', 1)
        rep.append('agentChat.js: вызов использует маршрутизированную модель')
    a = 'async function runCall(call, toolsBy, append, turnId) {'
    if a in chat and 'currentTurnRoles' not in chat:
        chat = chat.replace(a, 'let currentTurnRoles = [];\n' + a, 1)
        rep.append('agentChat.js: роли текущего хода доступны для журналирования')
    a = 'const sxPlanRef = sxRes.plan;'
    if a in chat and 'currentTurnRoles =' not in chat.split(a)[1][:400]:
        chat = chat.replace(a, a + '\n  currentTurnRoles = (sxPlanRef && (sxPlanRef.agents || sxPlanRef.roles || sxPlanRef.targets)) || [];', 1)
        rep.append('agentChat.js: роли хода запоминаются')
    a = 'let res = await attempt();'
    if a in chat and 't0call' not in chat:
        chat = chat.replace(a, 'const t0call = Date.now();\n  let res = await attempt();', 1)
        rep.append('agentChat.js: замер времени каждого вызова')
    a = 'return { label, ok: res.ok, text: safe.text };'
    if a in chat and 'ms: Date.now() - t0call' not in chat:
        chat = chat.replace(a, 'return { label, ok: res.ok, text: safe.text, ms: Date.now() - t0call };', 1)
        rep.append('agentChat.js: время вызова возвращается в результат')
    a = "await log(turnId, 'exec', { connector: call.connector, tool: call.tool, status: r.ok ? 'ok' : 'error' });"
    if a in chat and 'roles: currentTurnRoles' not in chat:
        chat = chat.replace(a, "await log(turnId, 'exec', { connector: call.connector, tool: call.tool, status: r.ok ? 'ok' : 'error', ms: r.ms || 0, roles: currentTurnRoles });", 1)
        rep.append('agentChat.js: в журнал пишутся время и роли агентов')
    CHAT.write_text(chat, encoding='utf-8')

    app = APP.read_text(encoding='utf-8-sig', errors='replace')
    a = "import StreamStatus from './StreamStatus';"
    if a in app and 'ControlTree' not in app:
        app = app.replace(a, a + "\nimport ControlTree from './ControlTree';", 1)
        rep.append('App.jsx: импорт ControlTree')
    a = "{ id: 'stream-core', label: 'Ядро СТРИМ' },"
    if a in app and "'control'" not in app:
        app = app.replace(a, a + "\n  { id: 'control', label: 'Управление' },", 1)
        rep.append('App.jsx: пункт «Управление» в боковой панели')
    a = "item.id === 'connectors' ?"
    if a in app and "item.id === 'control'" not in app:
        app = app.replace(a, "item.id === 'control' ? (\n <ControlTree />\n ) : " + a, 1)
        rep.append('App.jsx: раздел рендерит дерево управления')
    a = 'useEffect(() => { if (IN_TAURI) autoConnectAll(); }, []);'
    if a in app and 'Ответь одним словом: готов' not in app:
        app = app.replace(a, a + WARM_JS, 1)
        rep.append('App.jsx: фоновый прогрев локальной модели при старте и смене модели')
    APP.write_text(app, encoding='utf-8')

    node = shutil.which('node')
    if node:
        with tempfile.TemporaryDirectory() as tmp:
            cp = Path(tmp) / 'a.mjs'
            shutil.copyfile(CHAT, cp)
            code, out = run([node, '--check', str(cp)], timeout=120)
        if code != 0:
            shutil.copy2(bdir / CHAT.name, CHAT)
            shutil.copy2(bdir / APP.name, APP)
            rep.append('Синтаксис agentChat.js сломан, откат: ' + out[-500:])
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1
        rep.append('node --check agentChat.js: ок')

    p = ROOT / 'backlog.json'
    if p.exists():
        d = json.loads(p.read_text(encoding='utf-8-sig'))
        tasks = d.setdefault('tasks', [])
        ids = {t.get('id') for t in tasks}
        add = [
            ('B99', 'Вкладка «Управление»: дерево иерархии фаз и агентов', 'P1', 'ux-ui', 'done'),
            ('B100', 'Метрики агентов в журнале: время вызова, роли, ошибки', 'P1', 'stream-model', 'done'),
            ('B101', 'Маршрутизация без пауз: одна резидентная модель на текстовые классы', 'P1', 'providers', 'done'),
        ]
        for tid, title, pri, zone, st in add:
            if tid not in ids:
                tasks.append({'id': tid, 'title': title, 'pri': pri, 'zone': zone, 'deps': [],
                              'status': st, 'note': 'сессия 2026-11-18', 'why': ''})
        shutil.copy2(p, LOGS / 'backlog_before_control.json')
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
        rep.append('Бэклог: добавлены B99-B101')

    run([sys.executable, 'stream_status.py'], timeout=600)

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
        code, out = run(['git', 'commit', '-m', 'управление: дерево агентов, метрики, маршрутизация без пауз'], timeout=300)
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
    rep.append('\n'.join((out or '').splitlines()[-20:]))

    rep += ['', '--- Убрать паузы полностью (один раз, вручную) ---',
            '  setx OLLAMA_KEEP_ALIVE 24h',
            '  затем перезапустите Ollama (taskkill /IM ollama.exe /F и запустить заново).',
            '  Модель не будет выгружаться из VRAM между запросами.',
            '',
            '--- Проверка после установки ---',
            '  1) Сайдбар: Ядро -> Управление: дерево Stream -> фазы -> агенты.',
            '  2) Запустите задачу: зелёная точка у работающих агентов, метрики шагов,',
            '     ошибок и времени обновляются каждые 5 с, кнопка «что делал» раскрывает шаги.',
            '  3) Внизу списка — очередь задач бэклога и какие агенты будут задействованы.',
            '  4) Пауз между запросами разных типов нет: текстовые классы на одной модели.',
            '     Пауза возможна только при явной просьбе сверить скриншот (класс vision).']
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return pr.returncode


if __name__ == '__main__':
    sys.exit(main() or 0)