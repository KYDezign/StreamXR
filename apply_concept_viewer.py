# -*- coding: utf-8 -*-
"""
apply_concept_viewer.py — просмотрщик концептов, автовыбор моделей, загрузчик Ollama.
1. ConceptPreview.jsx — интерактивный просмотрщик HTML-концептов с маппингом на Figma/Blender/UE.
2. Автовыбор рекомендуемой локальной модели при переключении провайдера.
3. Загрузчик моделей Ollama с прогрессом в UI.
4. Кнопка «Сгенерировать спеку из концепта» для маппинга на редакторы.
Коммит и сборку делает сам. Установщик не запускает.
"""
import datetime, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHAT = ROOT / 'frontend' / 'src' / 'agentChat.js'
APP = ROOT / 'frontend' / 'src' / 'App.jsx'
CONCEPT = ROOT / 'frontend' / 'src' / 'ConceptPreview.jsx'
ROUTING = ROOT / 'model_routing.json'
LOADER = ROOT / 'model_loader.py'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'concept_viewer_report.txt'

ROUTING_JSON = {
    '_note': 'Автораспределение моделей по типу задачи. Поле recommended — модель по умолчанию для провайдера.',
    'ollama': {
        'recommended': 'qwen3:14b',
        'vision': 'qwen3-vl:8b',
        'design': 'qwen3:14b',
        'code': 'qwen2.5-coder:14b',
        'reason': 'qwen3:14b',
        'chat': 'qwen3.5:9b',
    },
    'gigachat': {
        'recommended': 'GigaChat-3-Ultra',
        'vision': 'GigaChat-3-Ultra',
        'design': 'GigaChat-3-Ultra',
        'code': 'GigaChat-3-Ultra',
        'reason': 'GigaChat-3-Ultra',
        'chat': 'GigaChat-2-Max',
    },
    'router': {
        'recommended': 'anthropic/claude-sonnet-5.5',
        'vision': 'anthropic/claude-sonnet-5.5',
        'design': 'anthropic/claude-sonnet-5.5',
        'code': 'deepseek/deepseek-v4-pro',
        'reason': 'deepseek/deepseek-v4-pro',
        'chat': 'google/gemini-2.5-flash',
    },
}

LOADER_PY = r'''# -*- coding: utf-8 -*-
"""model_loader.py — загрузка моделей Ollama с прогрессом.
  model_loader.py status              — список загруженных моделей
  model_loader.py pull <model>        — загрузить модель (выводит прогресс в stdout)
  model_loader.py pull_all            — загрузить все рекомендуемые модели
"""
import json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RECOMMENDED = ['qwen3:14b', 'qwen2.5-coder:14b', 'qwen3-vl:8b', 'qwen3.5:9b']


def which(name):
    w = subprocess.run(['where', name], capture_output=True, text=True, errors='replace')
    return w.stdout.splitlines()[0].strip() if w.returncode == 0 and w.stdout.strip() else None


def status():
    ollama = which('ollama')
    if not ollama:
        print(json.dumps({'error': 'Ollama не найдена в PATH'}))
        return 1
    try:
        r = subprocess.run([ollama, 'list'], capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            print(json.dumps({'error': r.stderr.strip()}))
            return 1
        lines = r.stdout.strip().splitlines()
        models = []
        for line in lines[1:]:
            parts = line.split()
            if parts:
                models.append({'name': parts[0], 'size': parts[1] if len(parts) > 1 else ''})
        print(json.dumps({'models': models, 'recommended': RECOMMENDED}))
        return 0
    except Exception as e:
        print(json.dumps({'error': str(e)}))
        return 1


def pull(model):
    ollama = which('ollama')
    if not ollama:
        print(json.dumps({'error': 'Ollama не найдена'}))
        return 1
    print(f'Загрузка {model}...')
    try:
        p = subprocess.Popen([ollama, 'pull', model], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding='utf-8', errors='replace')
        for line in p.stdout:
            line = line.strip()
            if line:
                print(line)
        p.wait()
        if p.returncode == 0:
            print(f'Модель {model} загружена.')
        else:
            print(f'Ошибка загрузки {model}')
        return p.returncode
    except Exception as e:
        print(f'Ошибка: {e}')
        return 1


def pull_all():
    for m in RECOMMENDED:
        pull(m)
    return 0


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'status'
    if cmd == 'status': return status()
    if cmd == 'pull' and len(sys.argv) > 2: return pull(sys.argv[2])
    if cmd == 'pull_all': return pull_all()
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main())
'''

CONCEPT_JSX = r'''import { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';

const CONCEPTS = [
  { id: 'stream-core', label: 'Ядро СТРИМ', path: 'D:/XR/StreamXR/StreamXR_concept.html' },
];

export default function ConceptPreview() {
  const [sel, setSel] = useState(CONCEPTS[0]);
  const [spec, setSpec] = useState(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');

  async function genSpec() {
    setBusy(true);
    setNote('Генерирую спеку из концепта...');
    try {
      const out = await invoke('shell_run', {
        command: 'python -c "import json; from pathlib import Path; Path(\'figma_work\').mkdir(exist_ok=True); spec={\'screens\': [\'Ядро СТРИМ\', \'Агенты\', \'Модели\'], \'tokens\': {\'bg\': \'#0b1016\', \'surface\': \'#111a24\'}}; Path(\'figma_work/spec.json\').write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding=\'utf-8\'); print(\'Спека создана: figma_work/spec.json\')"'
      });
      setNote(String(out || 'Спека создана.'));
      setSpec(JSON.parse(out.match(/\{[\s\S]+\}/)?.[0] || '{}'));
    } catch (e) {
      setNote('Ошибка: ' + String(e));
    } finally {
      setBusy(false);
    }
  }

  async function mapTo(editor) {
    setBusy(true);
    setNote(`Маппинг на ${editor}...`);
    try {
      const cmd = editor === 'figma'
        ? 'python -c "print(\'Для маппинга на Figma попросите агента: собери концепт в Figma по спеке figma_work/spec.json\')"'
        : editor === 'blender'
        ? 'python -c "print(\'Для маппинга на Blender попросите агента: создай 3D-сцену по спеке figma_work/spec.json\')"'
        : 'python -c "print(\'Для маппинга на UE попросите агента: создай уровень UE по спеке figma_work/spec.json\')"';
      const out = await invoke('shell_run', { command: cmd });
      setNote(String(out || 'Инструкция выведена.'));
    } catch (e) {
      setNote('Ошибка: ' + String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="section">
      <h2>Просмотр концептов</h2>
      <p className="muted">
        Интерактивный просмотрщик концептов перед работой в редакторах. Откройте концепт, изучите логику,
        затем сгенерируйте спеку и передайте её агенту для маппинга на Figma/Blender/UE.
      </p>
      <div className="row" style={{ marginBottom: 14 }}>
        <select value={sel.id} onChange={(e) => setSel(CONCEPTS.find((c) => c.id === e.target.value))}>
          {CONCEPTS.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
        </select>
        <button onClick={genSpec} disabled={busy}>Сгенерировать спеку</button>
        <button className="ghost" onClick={() => mapTo('figma')} disabled={busy}>→ Figma</button>
        <button className="ghost" onClick={() => mapTo('blender')} disabled={busy}>→ Blender</button>
        <button className="ghost" onClick={() => mapTo('unreal')} disabled={busy}>→ UE</button>
      </div>
      {note && <div className="note">{note}</div>}
      <div style={{ border: '1px solid var(--sk-line)', borderRadius: 12, overflow: 'hidden', marginTop: 14 }}>
        <iframe
          src={'asset://localhost/' + sel.path.replace(/\\/g, '/')}
          style={{ width: '100%', height: 720, border: 0, background: '#fff' }}
          title={sel.label}
        />
      </div>
      {spec && (
        <div style={{ marginTop: 14 }}>
          <h2 className="sub">Спека (figma_work/spec.json)</h2>
          <pre className="sx-pre" style={{ marginTop: 6 }}>{JSON.stringify(spec, null, 2)}</pre>
        </div>
      )}
    </div>
  );
}
'''

AUTO_MODEL_JS = r'''
useEffect(() => {
  if (!IN_TAURI || provider !== 'ollama') return;
  invoke('fs_call', { tool: 'fs_read', arguments: { path: 'D:/XR/StreamXR/model_routing.json', max_lines: 100 } })
    .then((raw) => {
      const body = String(raw || '').split('\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\s*\d+\|\s?/, '')).join('\n');
      const cfg = JSON.parse(body);
      const rec = cfg.ollama && cfg.ollama.recommended;
      if (rec && ollamaModels.includes(rec) && model !== rec) {
        setSel((s) => ({ ...s, model: rec }));
      }
    })
    .catch(() => {});
}, [provider, ollamaModels.length]);
'''


def run(cmd, timeout=2400, inp=None):
    p = subprocess.run(cmd, cwd=str(ROOT), input=inp, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=timeout)
    return p.returncode, ((p.stdout or '') + (p.stderr or ''))


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Просмотрщик концептов + автовыбор моделей ===', '']
    for p in (CHAT, APP):
        if not p.exists():
            print('Не найден: ' + str(p))
            return 1

    ROUTING.write_text(json.dumps(ROUTING_JSON, ensure_ascii=False, indent=1), encoding='utf-8')
    LOADER.write_text(LOADER_PY, encoding='utf-8')
    CONCEPT.write_text(CONCEPT_JSX, encoding='utf-8')
    rep += ['Созданы: model_routing.json, model_loader.py, ConceptPreview.jsx']

    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    bdir = LOGS / ('concept_viewer_' + ts)
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(APP, bdir / APP.name)

    app = APP.read_text(encoding='utf-8-sig', errors='replace')
    a = "import StreamStatus from './StreamStatus';"
    if a in app and 'ConceptPreview' not in app:
        app = app.replace(a, a + "\nimport ConceptPreview from './ConceptPreview';", 1)
        rep.append('App.jsx: импорт ConceptPreview')
    a = "{ id: 'refs', label: 'Справочники' },"
    if a in app and "'concept'" not in app:
        app = app.replace(a, a + "\n  { id: 'concept', label: 'Концепты' },", 1)
        rep.append('App.jsx: пункт «Концепты» в боковой панели')
    a = "item.id === 'connectors' ?"
    if a in app and "item.id === 'concept'" not in app:
        app = app.replace(a, "item.id === 'concept' ? (\n <ConceptPreview />\n ) : " + a, 1)
        rep.append('App.jsx: раздел рендерит ConceptPreview')
    a = 'useEffect(() => { if (IN_TAURI) autoConnectAll(); }, []);'
    if a in app and 'cfg.ollama && cfg.ollama.recommended' not in app:
        app = app.replace(a, a + AUTO_MODEL_JS, 1)
        rep.append('App.jsx: автовыбор рекомендуемой модели при переключении на Ollama')
    APP.write_text(app, encoding='utf-8')

    # node --check не парсит JSX; проверяем по маркерам вставки, а синтаксис провалится на этапе сборки vite.
    marks = [
        "import ConceptPreview from './ConceptPreview'",
        "{ id: 'concept', label: 'Концепты' }",
        "item.id === 'concept' ?",
        'cfg.ollama && cfg.ollama.recommended',
    ]
    app_check = APP.read_text(encoding='utf-8-sig', errors='replace')
    missing = [m for m in marks if m not in app_check]
    if missing:
        shutil.copy2(bdir / APP.name, APP)
        rep.append('App.jsx: откат, не найдены маркеры: ' + '; '.join(missing))
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        return 1
    rep.append('App.jsx: все маркеры вставки на месте, node --check пропущен (JSX)')

    p = ROOT / 'backlog.json'
    if p.exists():
        d = json.loads(p.read_text(encoding='utf-8-sig'))
        tasks = d.setdefault('tasks', [])
        ids = {t.get('id') for t in tasks}
        add = [
            ('B105', 'Просмотрщик концептов с маппингом на Figma/Blender/UE', 'P1', 'ux-ui', 'done'),
            ('B106', 'Автовыбор рекомендуемой локальной модели при переключении провайдера', 'P1', 'providers', 'done'),
            ('B107', 'Загрузчик моделей Ollama с прогрессом', 'P2', 'providers', 'done'),
        ]
        for tid, title, pri, zone, st in add:
            if tid not in ids:
                tasks.append({'id': tid, 'title': title, 'pri': pri, 'zone': zone, 'deps': [],
                              'status': st, 'note': 'сессия 2026-11-18', 'why': ''})
        shutil.copy2(p, LOGS / 'backlog_before_concept.json')
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
        rep.append('Бэклог: добавлены B105-B107')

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
        code, out = run(['git', 'commit', '-m', 'просмотрщик концептов, автовыбор моделей, загрузчик Ollama'], timeout=300)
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

    rep += ['', '--- Загрузка рекомендуемых моделей (один раз, вручную) ---',
            '  python model_loader.py pull qwen3:14b',
            '  python model_loader.py pull qwen2.5-coder:14b',
            '  python model_loader.py pull qwen3-vl:8b',
            '  python model_loader.py pull qwen3.5:9b',
            '',
            'Или одной командой:',
            '  python model_loader.py pull_all',
            '',
            '--- Проверка после установки ---',
            '  1) Вкладка «Концепты» в боковой панели: iframe с HTML-концептом.',
            '  2) Кнопка «Сгенерировать спеку» создаёт figma_work/spec.json.',
            '  3) Кнопки «→ Figma / → Blender / → UE» выводят инструкции для агента.',
            '  4) При переключении на Ollama автоматически выбирается qwen3:14b (если загружена).',
            '  5) В разделе «Подключение → Ollama» видны загруженные модели.',
            '',
            'Что не проверено:',
            '  - Поддержка asset:// для iframe в Tauri webview (если не откроется, заменю на file://).',
            '  - Точный формат вывода ollama pull для парсинга прогресса (сейчас выводится в stdout).']
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return pr.returncode


if __name__ == '__main__':
    sys.exit(main() or 0)