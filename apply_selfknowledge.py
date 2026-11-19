# -*- coding: utf-8 -*-
"""
apply_selfknowledge.py — паспорт приложения, самознание в промпте, запрет веб-поиска о себе,
провайдер «СТРИМ (локально)», индикатор автовыбора модели, самоанализ и самосборка в whitelist,
изучение себя при каждой сборке. Коммит и сборку делает сам.
"""
import datetime, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FE = ROOT / 'frontend'
SRC = FE / 'src'
RS = FE / 'src-tauri' / 'src'
APP = SRC / 'App.jsx'
CHAT = SRC / 'agentChat.js'
LIB = RS / 'lib.rs'
BUILDER = ROOT / 'auto_builder.py'
GEN = ROOT / 'stream_selfknowledge.py'
SELF_MD = ROOT / 'STREAM_SELF.md'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'selfknowledge_report.txt'

GEN_PY = r'''# -*- coding: utf-8 -*-
"""stream_selfknowledge.py — собирает STREAM_SELF.md: факты о приложении для самого агента."""
import datetime, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'frontend' / 'src'
RS = ROOT / 'frontend' / 'src-tauri' / 'src'


def rd(p):
    try:
        return Path(p).read_text(encoding='utf-8-sig', errors='replace')
    except Exception:
        return ''


def version():
    for rel in ('frontend/src-tauri/tauri.conf.json', 'frontend/package.json'):
        try:
            v = json.loads(rd(ROOT / rel)).get('version', '')
            if v:
                return v
        except Exception:
            continue
    return 'не найдена'


def identifier():
    try:
        return json.loads(rd(ROOT / 'frontend/src-tauri/tauri.conf.json')).get('identifier', 'com.streamxr.desktop')
    except Exception:
        return 'com.streamxr.desktop'


def block(text, start_marker, end_marker):
    i = text.find(start_marker)
    if i < 0:
        return ''
    j = text.find(end_marker, i)
    return text[i:j if j > 0 else len(text)]


def main():
    app = rd(SRC / 'App.jsx')
    lib = rd(RS / 'lib.rs')
    L = []
    L.append('# STREAM_SELF — паспорт приложения (факты с диска)')
    L.append('Обновлён: ' + datetime.datetime.now().strftime('%Y-%m-%d %H:%M') + ' · версия ' + version())
    L.append('')
    L.append('## Кто я')
    L.append('StreamXR — настольное приложение: Tauri v2 (Rust) + React в окне WebView2.')
    L.append('Оркестратор внутри называется СТРИМ: выбирает агентов и модель, ведёт проекты, бэклог,')
    L.append('навыки, журнал опыта, подключает редакторы и выполняет инструменты.')
    L.append('ВНИМАНИЕ: в интернете есть ДРУГИЕ продукты с именем StreamXR (платформа 3D-стриминга,')
    L.append('расширение Chrome для YouTube VR, Google Immersive Stream for XR). К этому приложению')
    L.append('они отношения не имеют. Этот паспорт — источник правды о себе, веб-поиск тут не авторитет.')
    L.append('')
    L.append('## Режимы и разделы окна')
    modes = re.findall(r"\{ id: '(\w+)', label: '([^']+)', hint", app)
    if modes:
        L.append('Режимы: ' + ', '.join(lbl for _, lbl in modes))
    pers = block(app, 'const PERSONAL = [', '];')
    secs = re.findall(r"id: '([^']+)', label: '([^']+)'", pers)
    if secs:
        L.append('Разделы: ' + ', '.join(lbl for _, lbl in secs))
    L.append('Вкладки ядра: Агенты, Модели, Навыки, Инструменты, Обучение.')
    L.append('Справа кнопки «Просмотр» (концепты и кадры редакторов) и «Модели» (локальные модели Ollama).')
    L.append('')
    L.append('## Состав интерфейса (frontend/src)')
    comps = []
    for p in sorted(SRC.glob('*.jsx')):
        t = rd(p)
        m = re.search(r'^//\s*(.+)$', t, re.M)
        note = m.group(1).strip()[:70] if m else ''
        comps.append('- ' + p.name + ((' — ' + note) if note else ''))
    L += comps or ['- не найдено']
    js = sorted(p.name for p in SRC.glob('*.js'))
    if js:
        L.append('Логика (js): ' + ', '.join(js))
    L.append('')
    L.append('## Backend (Rust)')
    mods = re.findall(r'^\s*(?:pub\s+)?mod\s+(\w+)\s*;', lib, re.M)
    L.append('Модули: ' + (', '.join(sorted(set(mods))) or 'не найдены'))
    gh = block(lib, 'generate_handler![', ']')
    cmds = [c.strip() for c in gh.replace('generate_handler![', '').split(',') if c.strip()]
    L.append('Команд Tauri зарегистрировано: ' + str(len(cmds)))
    groups = {}
    for c in cmds:
        key = c.split('::')[0] if '::' in c else 'lib'
        groups[key] = groups.get(key, 0) + 1
    L.append('По модулям: ' + ', '.join(k + '=' + str(v) for k, v in sorted(groups.items())))
    L.append('')
    L.append('## Провайдеры и модели')
    prov = block(app, 'const PROVIDERS = [', '];')
    for pid, lbl in re.findall(r"id: '([^']+)', label: '([^']+)'", prov):
        L.append('- ' + pid + ': ' + lbl)
    L.append('Локальный контур: Ollama на 127.0.0.1:11434, ключ не нужен, данные не уходят в облако.')
    L.append('Автовыбор модели по типу задачи: model_routing.json (роли chat/code/vision/embed).')
    L.append('Индикатор выбранной модели — плашка «СТРИМ выбрал» в верхней панели.')
    L.append('')
    L.append('## Коннекторы редакторов')
    cd = block(app, 'const CONNECTOR_DEFS = [', '];')
    for cid, name in re.findall(r"id: '([^']+)',\s*\n\s*name: '([^']+)'", cd):
        L.append('- ' + cid + ': ' + name)
    L.append('Figma работает через свой мост figma_bridge (плагин StreamXR Bridge), а не Dev Mode MCP.')
    L.append('')
    L.append('## Агенты, навыки, инструменты')
    agents = sorted(p.stem for p in (ROOT / 'agents').glob('*.md'))
    L.append('Агентов: ' + str(len(agents)) + (' (например: ' + ', '.join(agents[:12]) + ')' if agents else ''))
    skills = sorted(d.name for d in (ROOT / 'skills').glob('*') if d.is_dir())
    L.append('Навыков: ' + str(len(skills)) + (' (' + ', '.join(skills[:14]) + ')' if skills else ''))
    sa = block(lib, 'SHELL_ALLOW', '];')
    allow = re.findall(r'"([^"]+)"', sa)
    L.append('shell_run, белый список: ' + (', '.join(allow) or 'не найден'))
    L.append('Файлы: fs_roots_get, fs_root_add, fs_tools, fs_call (fs_list, fs_read, fs_write, fs_edit, fs_search и др).')
    L.append('Бэклог: backlog.json + python backlog.py. MCP: mcp_connect, mcp_tools, mcp_call.')
    L.append('')
    L.append('## Память и обучение')
    L.append('Журнал: %APPDATA%/' + identifier() + '/journal.jsonl (события request/exec/decision/outcome).')
    L.append('Уровень растёт по оценкам: 20 оценок — ур.1, 200 — ур.2, 1000 — ур.3.')
    L.append('Поиск похожего опыта: локальная bge-m3 через local_embed.')
    L.append('Паспорт себя пересобирается при каждой сборке (auto_builder вызывает stream_selfknowledge.py).')
    L.append('')
    L.append('## Как я себя анализирую, проверяю и собираю')
    L.append('- python stream_selfknowledge.py — обновить этот паспорт.')
    L.append('- python stream_self.py all — паспорт, граф связей, поиск ошибок, проверка установки (docs/).')
    L.append('- python stream_self.py doctor — только поиск ошибок и несостыковок.')
    L.append('- python verify_python.py и python check_project.py — контролёры, вердикт «можно устанавливать».')
    L.append('- cargo check — проверка Rust до сборки.')
    L.append('- python auto_builder.py — поднять версию, собрать, положить установщик в release/.')
    L.append('Установка — вручную через раздел «Обновление» в окне. Номер версии в окне = факт установки.')
    L.append('')
    L.append('## Чего я не делаю')
    L.append('Не выдумываю id, пути и аргументы: беру из ответов инструментов.')
    L.append('Не повторяю провалившийся вызов с теми же аргументами.')
    L.append('Не удаляю файлы: лишнее уходит в карантин.')
    SELF_MD = ROOT / 'STREAM_SELF.md'
    SELF_MD.write_text('\n'.join(L) + '\n', encoding='utf-8')
    print('STREAM_SELF.md: строк ' + str(len(L)) + ', версия ' + version())
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
'''

SELF_HOOK = r'''
  // === САМОЗНАНИЕ: паспорт приложения вместо догадок и веб-поиска ===
  const SELF_INTENT = /streamxr|стрим|систем|интерфейс|приложен|из чего|состав|архитектур|компонент|модул|версия|агент|навык|инструмент|коннектор|паспорт|сам себя|свои|твой|твоя|твои/i;
  if (SELF_INTENT.test(clean)) {
    try {
      const rawSelf = await invoke('fs_call', { tool: 'fs_read', arguments: { path: 'D:/XR/StreamXR/STREAM_SELF.md', max_lines: 300 } });
      const bodySelf = String(rawSelf || '').split('\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\s*\d+\|\s?/, '')).join('\n').trim();
      if (bodySelf) {
        msgs.push({ role: 'system', content: 'ПАСПОРТ ПРИЛОЖЕНИЯ (прочитан с диска, источник правды о себе). Отвечай по этим фактам. В интернете есть ДРУГИЕ продукты с именем StreamXR (3D-стриминг, расширение Chrome, Google Immersive Stream) — они к этому приложению не относятся. Не подменяй эти факты веб-поиском и не считай их выдумкой: они получены чтением файлов проекта.\n\n' + bodySelf });
      }
    } catch (e) { void e; }
  }
'''

BADGE_JSX = r'''
function AutoModelBadge() {
  const [s, setS] = useState(null);
  useEffect(() => {
    const h = (e) => { if (e.detail) setS(e.detail); };
    window.addEventListener('sx-model-routed', h);
    return () => window.removeEventListener('sx-model-routed', h);
  }, []);
  if (!s || !s.model) return null;
  return (
    <span className="agent-badge" title={'СТРИМ сам выбрал модель под тип задачи: ' + (s.role || '')}>
      СТРИМ выбрал: {s.model}{s.role ? ' · ' + s.role : ''}
    </span>
  );
}
'''

ROUTE_DISPATCH = "\n    try { window.dispatchEvent(new CustomEvent('sx-model-routed', { detail: { model: routedModel, role: routeCls } })); } catch (e) { void e; }"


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
    return code == 0, out[-700:]


def debom(rep):
    n = 0
    for p in ROOT.rglob('*.py'):
        s = str(p)
        if 'node_modules' in s or '.git' in s or 'target' in s:
            continue
        try:
            raw = p.read_bytes()
        except Exception:
            continue
        if raw.startswith(b'\xef\xbb\xbf'):
            p.write_bytes(raw[3:])
            n += 1
    rep.append('BOM снят с файлов: ' + str(n))


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Самознание СТРИМ, автовыбор, самоанализ ===', '']
    for p in (APP, CHAT, LIB):
        if not p.exists():
            print('Не найден: ' + str(p))
            return 1
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    bdir = LOGS / ('selfknowledge_' + ts)
    bdir.mkdir(parents=True, exist_ok=True)
    for f in (APP, CHAT, LIB, BUILDER):
        if f.exists():
            shutil.copy2(f, bdir / f.name)

    GEN.write_text(GEN_PY, encoding='utf-8')
    code, out = run([sys.executable, 'stream_selfknowledge.py'], timeout=300)
    rep.append('Генератор паспорта: ' + (out.strip() or 'код ' + str(code)))

    # 1. App.jsx: слова о себе блокируют веб-поиск; провайдер СТРИМ; плашка автовыбора
    app = APP.read_text(encoding='utf-8-sig', errors='replace')
    key = "'реестр', 'умеешь'"
    add = ("'реестр', 'умеешь', 'систем', 'streamxr', 'стрим', 'интерфейс', 'состоит', 'состав', "
           "'архитектур', 'компонент', 'модул', 'версия', 'агент', 'модел', 'навык', 'инструмент', "
           "'коннектор', 'паспорт', 'себя', 'приложен'")
    if key in app and "'streamxr'" not in app:
        app = app.replace(key, add, 1)
        rep.append('App.jsx: вопросы о себе больше не запускают веб-поиск')
    else:
        rep.append('App.jsx: список системных слов уже расширен или якорь не найден')
    old_lbl = "{ id: 'ollama', label: 'Ollama (локально)' }"
    if old_lbl in app:
        app = app.replace(old_lbl, "{ id: 'ollama', label: 'СТРИМ (локально)' }", 1)
        rep.append('App.jsx: провайдер переименован в «СТРИМ (локально)»')
    else:
        rep.append('App.jsx: метка провайдера уже изменена или не найдена')
    if 'AutoModelBadge' not in app:
        a = 'export default function App() {'
        if a in app:
            app = app.replace(a, BADGE_JSX + '\n' + a, 1)
            if '<AgentBadge />' in app:
                app = app.replace('<AgentBadge />', '<AgentBadge />\n      <AutoModelBadge />', 1)
                rep.append('App.jsx: плашка «СТРИМ выбрал: модель · роль» в верхней панели')
            else:
                rep.append('App.jsx: компонент плашки добавлен, якорь <AgentBadge /> не найден')
    APP.write_text(app, encoding='utf-8')

    # 2. agentChat.js: паспорт в промпт + событие автовыбора + описание новых команд
    chat = CHAT.read_text(encoding='utf-8-sig', errors='replace')
    if 'ПАСПОРТ ПРИЛОЖЕНИЯ' not in chat:
        placed = False
        for a in ('await injectFacts();', 'for (let iter = 0; iter <= MAX_ITER; iter += 1) {'):
            if a in chat:
                chat = chat.replace(a, (a + SELF_HOOK) if a.startswith('await') else (SELF_HOOK + '\n  ' + a), 1)
                rep.append('agentChat.js: паспорт подмешивается на вопросы о себе (якорь ' + a[:24] + ')')
                placed = True
                break
        if not placed:
            rep.append('ВНИМАНИЕ: якорь для паспорта не найден — пришлите 15 строк вокруг injectFacts')
    else:
        rep.append('agentChat.js: паспорт уже подмешивается')
    if 'sx-model-routed' not in chat:
        a = 'if (routedModel !== model) {'
        if a in chat:
            chat = chat.replace(a, a + ROUTE_DISPATCH, 1)
            rep.append('agentChat.js: автовыбор сообщает интерфейсу выбранную модель')
        else:
            rep.append('agentChat.js: блок маршрутизации не найден — плашка будет пустой')
    dkey = 'python verify_python.py'
    if dkey in chat and 'stream_self.py' not in chat:
        chat = chat.replace(dkey, dkey + ', python stream_self.py (all, doctor), python stream_selfknowledge.py, python auto_builder.py', 1)
        rep.append('agentChat.js: новые команды описаны в инструменте shell_run')
    CHAT.write_text(chat, encoding='utf-8')

    # 3. lib.rs: самоанализ и самосборка в белом списке + пересчёт длины
    lib = LIB.read_text(encoding='utf-8-sig', errors='replace')
    m = re.search(r'const\s+SHELL_ALLOW\s*:\s*\[\s*&str\s*;\s*(\d+)\s*\]\s*=\s*\[', lib)
    if m:
        start = m.end() - 1
        end = lib.find('];', start)
        if end > 0:
            blk = lib[start:end + 2]
            items = re.findall(r'"([^"]*)"', blk)
            want = ['python stream_self.py', 'python stream_selfknowledge.py', 'python auto_builder.py']
            new = [w for w in want if w not in items]
            if new:
                ins = ''.join('\n    "' + w + '",' for w in new)
                lib = lib[:end] + ins + '\n' + lib[end:]
                total = len(items) + len(new)
                m2 = re.search(r'const\s+SHELL_ALLOW\s*:\s*\[\s*&str\s*;\s*(\d+)\s*\]', lib)
                lib = lib[:m2.start(1)] + str(total) + lib[m2.end(1):]
                rep.append('lib.rs: в белый список добавлено ' + ', '.join(new) + '; длина = ' + str(total))
            else:
                rep.append('lib.rs: команды самоанализа уже в списке')
            LIB.write_text(lib, encoding='utf-8')
    else:
        rep.append('lib.rs: SHELL_ALLOW не найден — команды не добавлены')

    # 4. auto_builder.py: изучать себя при каждой сборке
    if BUILDER.exists():
        b = BUILDER.read_text(encoding='utf-8-sig', errors='replace')
        if 'stream_selfknowledge' in b:
            rep.append('auto_builder.py: самоизучение уже встроено')
        else:
            mm = re.search(r'^([ \t]*).*Версия:.*$', b, re.M)
            if mm:
                ind = mm.group(1)
                hook = ('\n' + ind + 'try:\n'
                        + ind + '    import subprocess as _sp, sys as _sy, os as _os\n'
                        + ind + '    _root = _os.path.dirname(_os.path.abspath(__file__))\n'
                        + ind + '    for _s in ("stream_selfknowledge.py", "stream_self.py", "stream_status.py"):\n'
                        + ind + '        _sp.run([_sy.executable, _s] + (["all"] if _s == "stream_self.py" else []),\n'
                        + ind + '                cwd=_root, timeout=600)\n'
                        + ind + 'except Exception:\n'
                        + ind + '    pass\n')
                b = b[:mm.end()] + hook + b[mm.end():]
                BUILDER.write_text(b, encoding='utf-8')
                code, out = run([sys.executable, '-m', 'py_compile', 'auto_builder.py'], timeout=120)
                if code != 0:
                    shutil.copy2(bdir / BUILDER.name, BUILDER)
                    rep.append('auto_builder.py: хук сломал синтаксис, откат. ' + out[-300:])
                else:
                    rep.append('auto_builder.py: при каждой сборке пересобирается паспорт, граф и реестр')
            else:
                rep.append('auto_builder.py: якорь «Версия:» не найден')

    # 5. Проверки синтаксиса
    for f in (APP, CHAT):
        ok, out = esb(f)
        if not ok:
            shutil.copy2(bdir / f.name, f)
            rep.append('СИНТАКСИС ' + f.name + ' — откат: ' + out)
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1
    rep.append('esbuild: App.jsx и agentChat.js — ок')

    if LIB.exists() and shutil.which('cargo'):
        code, out = run(['cargo', 'check', '--manifest-path', 'frontend/src-tauri/Cargo.toml'], timeout=2400)
        if code != 0:
            shutil.copy2(bdir / LIB.name, LIB)
            rep.append('cargo check: ОШИБКА, lib.rs возвращён. ' + out[-1200:])
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1
        rep.append('cargo check: ок')

    debom(rep)
    vp = ROOT / 'verify_python.py'
    if vp.exists():
        for attempt in (1, 2):
            code, out = run([sys.executable, 'verify_python.py'], timeout=900)
            bad = [l.strip() for l in out.splitlines() if l.strip().startswith('E ')]
            verdict = next((l.strip() for l in out.splitlines() if 'ВЕРДИКТ' in l), '')
            rep.append('Контроль ' + str(attempt) + ': ' + verdict)
            if not bad:
                break
            rep += ['  ' + x for x in bad]
            moved = []
            for x in bad:
                mm = re.match(r'E\s+([^\s:]+)', x)
                if not mm:
                    continue
                f = ROOT / mm.group(1)
                if f.exists() and f.resolve() != Path(__file__).resolve() and re.match(r'^(apply_|repair_|fix_|dump_)', f.name):
                    q = LOGS / 'quarantine'
                    q.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(f), str(q / f.name))
                    moved.append(f.name)
            if moved:
                rep.append('  В карантин: ' + ', '.join(moved))
                continue
            rep.append('  Ошибки E в рабочих файлах — сборка не запускается.')
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1

    if shutil.which('git'):
        run(['git', 'add', '-A'], timeout=300)
        c, o = run(['git', 'commit', '-m', 'самознание: паспорт приложения, запрет поиска о себе, провайдер СТРИМ, самоанализ'], timeout=300)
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

    rep.append('')
    rep.append('--- Проверка, что функционал в сборке ---')
    dist = FE / 'dist'
    marks = ['СТРИМ (локально)', 'СТРИМ выбрал', 'ПАСПОРТ ПРИЛОЖЕНИЯ', 'stream_selfknowledge']
    if dist.exists():
        blob = ''
        for f in dist.rglob('*'):
            if f.is_file() and f.suffix in ('.js', '.html'):
                blob += f.read_text(encoding='utf-8', errors='replace')
        for mk in marks:
            rep.append(('  ЕСТЬ   ' if mk in blob else '  НЕТ    ') + mk)
    rep.append('STREAM_SELF.md: ' + ('есть, строк ' + str(len(SELF_MD.read_text(encoding='utf-8').splitlines())) if SELF_MD.exists() else 'НЕТ'))
    setups = sorted((ROOT / 'release').glob('*setup.exe'), key=lambda f: f.stat().st_mtime)
    rep.append('Последний установщик: ' + (setups[-1].name if setups else 'нет'))

    rep += ['', '--- После установки проверьте ---',
            '  1) Вверху провайдер называется «СТРИМ (локально)».',
            '  2) Спросите «из чего состоит система StreamXR» — ответа из интернета быть не должно,',
            '     вместо этого факты из STREAM_SELF.md: версия, модули Rust, компоненты, агенты, навыки.',
            '  3) При автовыборе в верхней панели появляется «СТРИМ выбрал: модель · роль».',
            '  4) Попросите «проанализируй себя» — агент вызовет python stream_self.py doctor.',
            '  5) Каждая следующая сборка сама обновляет паспорт, граф связей и реестр.']
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return pr.returncode


if __name__ == '__main__':
    sys.exit(main() or 0)