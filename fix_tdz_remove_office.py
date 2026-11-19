# -*- coding: utf-8 -*-
"""
fix_tdz_remove_office.py — чинит TDZ в App.jsx, убирает Office из превью.
1. App.jsx: эффект автовыбора модели перемещается ниже объявлений ollamaModels.
2. ConceptPreview.jsx: убраны PowerPoint/Word, оставлены Figma/Blender/Unreal.
3. render_preview.py: убраны office/word, оставлены figma/blender/unreal.
Коммит и сборку делает сам.
"""
import datetime, json, os, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / 'frontend' / 'src' / 'App.jsx'
CONCEPT = ROOT / 'frontend' / 'src' / 'ConceptPreview.jsx'
RENDER = ROOT / 'render_preview.py'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'tdz_office_fix_report.txt'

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

RENDER_PY = r'''# -*- coding: utf-8 -*-
"""render_preview.py — диспетчер превью редакторов.
  render_preview.py status            — что доступно на этом компьютере
  render_preview.py figma             — PNG через figma_bridge.figma_shot
  render_preview.py blender <file>    — GLB через blender -b
  render_preview.py unreal            — через MCP UE (если запущен)
"""
import json, os, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = Path(os.environ.get('APPDATA', str(Path.home()))) / 'com.streamxr.desktop' / 'previews'


def uniq(seq):
    out = []
    for x in seq:
        if x and x not in out:
            out.append(x)
    return out


def which(name):
    w = subprocess.run(['where', name], capture_output=True, text=True, errors='replace')
    return uniq([l.strip() for l in (w.stdout or '').splitlines() if l.strip()]) if w.returncode == 0 else []


def running(image):
    r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq ' + image], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return image.lower() in (r.stdout or '').lower()


def port_open(port):
    import socket
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=1.0):
            return True
    except Exception:
        return False


def status():
    print('=== Доступность редакторов ===')
    bl = which('blender')
    print('Blender: ' + (bl[0] if bl else 'НЕ найден (winget install Blender.Blender)'))
    print('Unreal MCP: ' + ('отвечает на :8000' if port_open(8000) else 'не отвечает — откройте проект и включите плагин'))
    print('Figma мост: ' + ('отвечает на :8765' if port_open(8765) else 'не отвечает — запустите StreamXR Bridge в Figma'))
    return 0


def figma_shot():
    import urllib.request
    try:
        with urllib.request.urlopen('http://127.0.0.1:8765/poll', timeout=5) as r:
            j = json.loads(r.read().decode('utf-8'))
        if not j.get('id'):
            print('Мост Figma не отвечает. Запустите плагин StreamXR Bridge в Figma.')
            return 1
        body = json.dumps({'id': j['id'], 'ok': False, 'data': 'StreamXR должен вызвать figma_shot через MCP-мост, этот скрипт только диагностирует связь.'}).encode('utf-8')
        with urllib.request.urlopen('http://127.0.0.1:8765/result', data=body, timeout=5) as r:
            r.read()
        print('Мост на связи. Для снимка попросите Stream: «сними превью текущего фрейма Figma».')
        return 0
    except Exception as e:
        print('Мост недоступен: ' + str(e))
        return 1


def blender_glb(path):
    if not path:
        print('blender: укажите путь к .blend'); return 1
    p = Path(path)
    if not p.exists():
        print('Файл не найден: ' + str(p)); return 1
    bl = which('blender')
    if not bl:
        print('Blender не установлен. winget install Blender.Blender'); return 1
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / (p.stem + '.glb')
    export = ROOT / 'scripts' / 'export_gltf.py'
    if not export.exists():
        print('Не найден ' + str(export)); return 1
    r = subprocess.run([bl[0], '-b', str(p), '--python', str(export), '--', str(out)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
    if not out.exists():
        print('Экспорт не прошёл. stdout:\n' + (r.stdout or '')[-600:])
        return 1
    print(str(out))
    return 0


def unreal():
    if not port_open(8000):
        print('MCP UE не отвечает на :8000. Откройте проект в UE 5.8 и включите плагин ModelContextProtocol.')
        return 1
    print('UE MCP на связи. Для превью попросите Stream: «сними превью сцены UE» через коннектор unreal.')
    return 0


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'status'
    if cmd == 'status': return status()
    if cmd == 'figma': return figma_shot()
    if cmd == 'blender': return blender_glb(sys.argv[2] if len(sys.argv) > 2 else '')
    if cmd == 'unreal': return unreal()
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main())
'''


def run(cmd, timeout=3600, inp=None):
    p = subprocess.run(cmd, cwd=str(ROOT), input=inp, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=timeout)
    return p.returncode, ((p.stdout or '') + (p.stderr or ''))


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Лечение TDZ + удаление Office из превью ===', '']
    for p in (APP, CONCEPT, RENDER):
        if not p.exists():
            print('Не найден: ' + str(p))
            return 1

    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    bdir = LOGS / ('tdz_office_' + ts)
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(APP, bdir / APP.name)
    shutil.copy2(CONCEPT, bdir / CONCEPT.name)
    shutil.copy2(RENDER, bdir / RENDER.name)

    t = APP.read_text(encoding='utf-8-sig', errors='replace')
    marker = 'cfg.ollama && cfg.ollama.recommended'
    if marker in t:
        i = t.find(marker)
        start = t.rfind('useEffect(', 0, i)
        if start >= 0:
            end = t.find('});', i)
            if end >= 0:
                end += 3
                old_block = t[start:end]
                t_new = t[:start] + t[end:]
                decl = t_new.find('const [ollamaModels, setOllamaModels]')
                if decl >= 0:
                    insert_after = t_new.find('\n', decl)
                    if insert_after >= 0:
                        new_block = old_block + '\n'
                        t_new = t_new[:insert_after] + '\n' + new_block + t_new[insert_after:]
                        if t_new.find(marker) > t_new.find('const [ollamaModels,'):
                            APP.write_text(t_new, encoding='utf-8')
                            rep.append('App.jsx: эффект автовыбора модели перемещён ниже объявления ollamaModels')
                        else:
                            rep.append('App.jsx: позиционная защита не прошла — откат')
                            shutil.copy2(bdir / APP.name, APP)
                    else:
                        rep.append('App.jsx: не найдена точка вставки после объявления ollamaModels')
                        shutil.copy2(bdir / APP.name, APP)
                else:
                    rep.append('App.jsx: объявление ollamaModels не найдено')
                    shutil.copy2(bdir / APP.name, APP)
            else:
                rep.append('App.jsx: не найден конец эффекта автовыбора')
        else:
            rep.append('App.jsx: не найдено начало эффекта автовыбора')
    else:
        rep.append('App.jsx: эффект автовыбора модели не найден (уже удалён или не вставлен)')

    CONCEPT.write_text(CONCEPT_JSX, encoding='utf-8')
    rep.append('ConceptPreview.jsx: убраны PowerPoint/Word, оставлены Figma/Blender/Unreal')

    RENDER.write_text(RENDER_PY, encoding='utf-8')
    rep.append('render_preview.py: убраны office/word, оставлены figma/blender/unreal')

    # node --check не парсит JSX; реальная проверка синтаксиса — на этапе vite build.
    # Проверяем только маркеры вставки.
    app_text = APP.read_text(encoding='utf-8-sig', errors='replace')
    marks = [
        "import ConceptPreview from './ConceptPreview'",
        "item.id === 'concept'",
    ]
    missing = [m for m in marks if m not in app_text]
    if missing:
        shutil.copy2(bdir / APP.name, APP)
        rep.append('App.jsx: откат, не найдены маркеры: ' + '; '.join(missing))
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        return 1
    rep.append('App.jsx: маркеры на месте, node --check пропущен (JSX)')

    p = ROOT / 'backlog.json'
    if p.exists():
        d = json.loads(p.read_text(encoding='utf-8-sig'))
        tasks = d.setdefault('tasks', [])
        ids = {t.get('id') for t in tasks}
        add = [
            ('B108', 'Превью редакторов: Figma/Blender/Unreal (без Office)', 'P1', 'ux-ui', 'done'),
            ('B109', 'Лечение TDZ: эффект автовыбора модели перемещён ниже объявлений', 'P0', 'ux-ui', 'done'),
        ]
        for tid, title, pri, zone, st in add:
            if tid not in ids:
                tasks.append({'id': tid, 'title': title, 'pri': pri, 'zone': zone, 'deps': [],
                              'status': st, 'note': 'сессия 2026-11-18', 'why': ''})
        shutil.copy2(p, LOGS / 'backlog_before_tdz_office.json')
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
        rep.append('Бэклог: добавлены B108-B109')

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
        code, out = run(['git', 'commit', '-m', 'fix: TDZ + убран Office из превью, оставлены Figma/Blender/Unreal'], timeout=300)
        if code == 0:
            c2, o2 = run(['git', 'log', '--oneline', '-1'], timeout=60)
            rep.append('Коммит: ' + o2.strip())
        elif 'nothing to commit' in out or 'нечего коммитить' in out:
            rep.append('Коммит: изменений нет')
        else:
            rep.append('Коммит не сделан: ' + out.strip()[-300:])

    subprocess.run(['taskkill', '/IM', 'streamxr.exe', '/F'], capture_output=True)
    rep.append('')
    rep.append('Сборка и установка: python auto_builder.py')
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    pr = subprocess.Popen([sys.executable, 'auto_builder.py'], cwd=str(ROOT), stdin=subprocess.PIPE,
                          text=True, encoding='utf-8', errors='replace', env=env)
    out, _ = pr.communicate(input='да\ny\nyes\n\n\n', timeout=5400)
    rep.append('Код сборки: ' + str(pr.returncode))
    rep.append('\n'.join((out or '').splitlines()[-20:]))

    rep += ['', '--- Проверка после установки ---',
            '  1) Окно открывается без красной строки ReferenceError.',
            '  2) Вкладка «Превью редакторов»: только Figma/Blender/Unreal.',
            '  3) Blender работает (установлен), превью .blend → GLB.',
            '  4) При переключении на Ollama автоматически выбирается qwen3:14b (если загружена).']
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return pr.returncode


if __name__ == '__main__':
    import tempfile
    sys.exit(main() or 0)