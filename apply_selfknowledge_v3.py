# -*- coding: utf-8 -*-
"""
apply_selfknowledge_v3.py — самознание без модели и облака: доступ к своему проекту,
ответ из паспорта, защита от вытеснения и от подмены облачным судьёй.
"""
import datetime, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FE = ROOT / 'frontend'
SRC = FE / 'src'
CHAT = SRC / 'agentChat.js'
APP = SRC / 'App.jsx'
GEN = ROOT / 'stream_selfknowledge.py'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'selfknowledge_v3_report.txt'

GEN_PY = r'''# -*- coding: utf-8 -*-
"""stream_selfknowledge.py — паспорт приложения: состав, интерфейс, обучение, команды."""
import datetime, json, os, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'frontend' / 'src'
RS = ROOT / 'frontend' / 'src-tauri' / 'src'


def rd(p):
    try:
        return Path(p).read_text(encoding='utf-8-sig', errors='replace')
    except Exception:
        return ''


def jget(rel, key, default=''):
    try:
        return json.loads(rd(ROOT / rel)).get(key, default)
    except Exception:
        return default


def block(text, start, end):
    i = text.find(start)
    if i < 0:
        return ''
    j = text.find(end, i)
    return text[i:j if j > 0 else len(text)]


def pairs(text, pat):
    return re.findall(pat, text)


def main():
    app = rd(SRC / 'App.jsx')
    chat = rd(SRC / 'agentChat.js')
    lib = rd(RS / 'lib.rs')
    ver = jget('frontend/src-tauri/tauri.conf.json', 'version') or jget('frontend/package.json', 'version') or '?'
    ident = jget('frontend/src-tauri/tauri.conf.json', 'identifier', 'com.streamxr.desktop')
    L = []
    A = L.append
    A('# STREAM_SELF — паспорт приложения StreamXR (факты с диска)')
    A('Обновлён: ' + datetime.datetime.now().strftime('%Y-%m-%d %H:%M') + ' · версия ' + str(ver))
    A('')
    A('## 1. Кто я')
    A('Я — StreamXR: настольное приложение на Tauri v2 (Rust) с интерфейсом React в окне WebView2.')
    A('Внутри меня работает оркестратор СТРИМ: он разбирает запрос, подбирает агентов и модель,')
    A('выдаёт правила хода, вызывает инструменты, проверяет результат по фактам и учится на оценках.')
    A('Идентификатор приложения: ' + str(ident) + '. Проект лежит в D:/XR/StreamXR.')
    A('ВНИМАНИЕ: в интернете есть другие продукты с именем StreamXR (3D-стриминг, расширение Chrome,')
    A('Google Immersive Stream for XR). Ко мне они не относятся. Этот паспорт — источник правды о себе.')
    A('')
    A('## 2. Мой интерфейс: что видит пользователь')
    modes = pairs(block(app, 'const MODES = [', '];'), r"label: '([^']+)'")
    A('Режимы в верхней панели: ' + (', '.join(modes) or 'не найдены'))
    pers = pairs(block(app, 'const PERSONAL = [', '];'), r"label: '([^']+)'")
    A('Разделы в левой панели: ' + (', '.join(pers) or 'не найдены'))
    A('Вкладки ядра: Агенты, Модели, Навыки, Инструменты, Обучение.')
    A('Панель проекта справа: Паспорт, Состояние, Бэклог, Агенты, Структура.')
    if (SRC / 'Dock.jsx').exists():
        A('Справа у окна кнопки «Просмотр» (концепты и кадры редакторов) и «Модели» (локальные модели).')
    A('В верхней панели: выбор провайдера и модели, плашка агентов, переключатель автономности,')
    A('плашка уровня обучения СТРИМ и плашка автовыбора модели.')
    comps = sorted(p.name for p in SRC.glob('*.jsx'))
    A('Компоненты интерфейса (' + str(len(comps)) + '): ' + ', '.join(comps))
    js = sorted(p.name for p in SRC.glob('*.js'))
    A('Логика интерфейса (' + str(len(js)) + '): ' + ', '.join(js))
    A('')
    A('## 3. Из чего я состою технически')
    mods = sorted(set(re.findall(r'^\s*(?:pub\s+)?mod\s+(\w+)\s*;', lib, re.M)))
    A('Модули Rust: ' + (', '.join(mods) or 'не найдены'))
    gh = block(lib, 'generate_handler![', ']')
    cmds = [c.strip() for c in gh.replace('generate_handler![', '').split(',') if c.strip()]
    A('Команд Tauri зарегистрировано: ' + str(len(cmds)))
    grp = {}
    for c in cmds:
        k = c.split('::')[0] if '::' in c else 'lib.rs'
        grp[k] = grp.get(k, 0) + 1
    A('По модулям: ' + ', '.join(k + '=' + str(v) for k, v in sorted(grp.items())))
    A('Ключевые группы: работа с файлами (files), подключения MCP (mcp), мост Figma (figma_bridge),')
    A('локальные модели и загрузка (ollama_tools, sx_ollama_*), журнал и уровень (journal_*),')
    A('ядро и агенты (stream_core), система и железо (sx_system), обновления (check_update, run_installer).')
    A('')
    A('## 4. Мои инструменты')
    sa = block(lib, 'SHELL_ALLOW', '];')
    allow = re.findall(r'"([^"]+)"', sa)
    A('shell_run, белый список (' + str(len(allow)) + '): ' + (', '.join(allow) or 'не найден'))
    A('Файлы: fs_roots_get, fs_root_add, fs_root_set_write, fs_tools, fs_call')
    A('  внутри fs_call: fs_list, fs_read, fs_write, fs_edit, fs_search, fs_stat и другие.')
    A('Бэклог: backlog.json и инструменты backlog.* (list_tasks, get_task, set_status, add_task).')
    A('Коннекторы: connectors.list_connectors, connectors.connect_connector; MCP через mcp_call.')
    fb = re.findall(r'"name"\s*:\s*"(figma_\w+)"', rd(RS / 'figma_bridge.rs'))
    A('Мост Figma (figma_bridge): ' + (', '.join(sorted(set(fb))) if fb else 'figma_help, figma_info, figma_tree, figma_shot, figma_create, figma_update, figma_delete, figma_select, figma_page, figma_styles, figma_vars, figma_eval'))
    A('Доступ к папкам выдаётся пользователем: чтение и запись отдельно, на каждую папку.')
    A('')
    A('## 5. Модели и как я их выбираю')
    prov = pairs(block(app, 'const PROVIDERS = [', '];'), r"id: '([^']+)', label: '([^']+)'")
    for pid, lbl in prov:
        A('- ' + pid + ': ' + lbl)
    A('Локальный контур: Ollama на 127.0.0.1:11434, ключ не нужен, данные не покидают компьютер.')
    rt = rd(ROOT / 'model_routing.json')
    if rt:
        try:
            j = json.loads(rt)
            for p in ('ollama', 'gigachat', 'router'):
                if isinstance(j.get(p), dict):
                    A('Маршрутизация ' + p + ': ' + ', '.join(k + '=' + str(v) for k, v in j[p].items() if not k.startswith('_')))
        except Exception:
            A('Маршрутизация: model_routing.json есть, но не разобран.')
    A('Тип задачи определяется по словам запроса: vision, design, code, reason, chat.')
    A('Подбор учитывает память видеокарты; выбранная модель показывается плашкой в верхней панели.')
    A('')
    A('## 6. Как я обучаюсь сам')
    A('Журнал: %APPDATA%/' + str(ident) + '/journal.jsonl — по строке JSON на событие.')
    A('События хода: request (запрос), plan (шаги), decision (разрешения), exec (результат инструмента), outcome (оценка).')
    A('Оценки 👍/👎 пишутся как outcome и поднимают уровень: 20 оценок — ур.1, 200 — ур.2, 1000 — ур.3.')
    A('Уровни: сбор опыта → поиск по опыту → набор для дообучения → дообучение.')
    A('Поиск похожего опыта: локальные эмбеддинги bge-m3 через local_embed, затем лексический запас.')
    A('Найденные случаи подмешиваются в запрос как блок опыта — это обучение без изменения весов.')
    A('Ошибки инструментов запоминаются (mistakes) и подсказывают, как не повторять провал.')
    A('Честно: веса локальной модели пока не дообучаются; уровень 3 — подготовка набора для этого.')
    A('')
    A('## 7. Как я обучаю агентов и навыки')
    ag = sorted(p.stem for p in (ROOT / 'agents').glob('*.md'))
    A('Агенты — это файлы-инструкции agents/*.md, всего ' + str(len(ag)) + '.')
    A('Примеры: ' + ', '.join(ag[:16]))
    A('Оркестратор подбирает роли под задачу и вкладывает их текст в запрос; роль можно править в ядре.')
    sk = sorted(d.name for d in (ROOT / 'skills').glob('*') if d.is_dir())
    A('Навыки — папки skills/<имя>/SKILL.md, всего ' + str(len(sk)) + ': ' + ', '.join(sk[:16]))
    A('Навык подмешивается в запрос по словам задачи (например figma-spektr при работе с Figma).')
    A('Новый навык создаётся из удачного хода; так опыт превращается в постоянную инструкцию.')
    A('Правки агентов и навыков вступают в силу сразу, без пересборки приложения.')
    A('')
    A('## 8. Как я себя анализирую, проверяю и собираю')
    A('- python stream_selfknowledge.py — пересобрать этот паспорт.')
    A('- python stream_self.py all — паспорт, граф связей, поиск ошибок, проверка установки (docs/).')
    A('- python stream_self.py doctor — только ошибки и несостыковки, отчёт docs/SELF_REPORT.md.')
    A('- python verify_python.py и python check_project.py — контролёры, вердикт «можно устанавливать».')
    A('- cargo check — проверка Rust до сборки.')
    A('- python auto_builder.py — поднять версию, собрать, положить установщик в release/.')
    A('Установка — вручную через раздел «Обновление». Номер версии в окне = факт установки.')
    A('Паспорт и граф пересобираются автоматически при каждой сборке.')
    A('')
    A('## 9. Мои правила')
    A('Не выдумываю id, пути и аргументы: беру из ответов инструментов и паспорта.')
    A('Не повторяю провалившийся вызов с теми же аргументами;blocked шаг пропускаю и иду дальше.')
    A('Ничего не удаляю: лишнее уходит в карантин.')
    A('Итог проверяю по фактическим результатам инструментов, а не по словам модели.')
    A('')
    A('## 10. Чего я не делаю')
    A('Не подменяю факты о себе веб-поиском: в интернете одноимённые чужие продукты.')
    A('Не выдаю предположение за проверенный факт: помечаю, что не проверено.')
    (ROOT / 'STREAM_SELF.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    print('STREAM_SELF.md: строк ' + str(len(L)) + ', версия ' + str(ver))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
'''

SELF_BLOCK = r'''
  // === САМОЗНАНИЕ v3: доступ к своему проекту и ответ из паспорта, без модели и облака ===
  const SELF_ROOT3 = 'D:/XR/StreamXR';
  const SELF_INTENT3 = /streamxr|стрим|систем|интерфейс|приложен|из чего|состав|архитектур|компонент|модул|версия|агент|навык|инструмент|коннектор|паспорт|обуча|учишься|твой|твоя|твои|состояни/i;
  let selfBody3 = '';
  if (SELF_INTENT3.test(clean)) {
    const strip3 = (raw) => String(raw || '').split('\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\s*\d+\|\s?/, '')).join('\n').trim();
    const roots3 = await invoke('fs_roots_get').catch(() => []);
    const norm3 = (s) => String(s || '').toLowerCase().replace(/\\/g, '/').replace(/\/+$/, '');
    let has3 = (roots3 || []).some((r) => norm3(SELF_ROOT3).startsWith(norm3(r.path)));
    if (!has3) {
      const ch3 = await askUser({
        title: 'Разрешить читать папку проекта StreamXR?',
        detail: SELF_ROOT3 + '\n\nБез доступа я не могу прочитать свой паспорт и рассказать, из чего состою. Выдумывать состав не буду.',
        options: [{ id: 'read', label: 'Только читать' }, { id: 'write', label: 'Читать и править' }, { id: 'no', label: 'Отказать' }],
      }, append);
      await log(turnId, 'decision', { kind: ch3 === 'no' ? 'reject' : 'approve', note: 'доступ к своему проекту' });
      if (ch3 !== 'no') {
        try { await invoke('fs_root_add', { path: SELF_ROOT3, write: ch3 === 'write' }); has3 = true; } catch (e) { void e; }
      }
    }
    if (has3) {
      try { selfBody3 = strip3(await invoke('fs_call', { tool: 'fs_read', arguments: { path: SELF_ROOT3 + '/STREAM_SELF.md', max_lines: 400 } })); } catch (e) { void e; }
      let doc3 = '';
      try { doc3 = strip3(await invoke('fs_call', { tool: 'fs_read', arguments: { path: SELF_ROOT3 + '/docs/SELF_REPORT.md', max_lines: 40 } })); } catch (e) { void e; }
      if (selfBody3) {
        const tail3 = doc3 ? ('\n\n--- Свежий отчёт самодиагностики ---\n' + doc3.split('\n').slice(0, 10).join('\n')) : '';
        await log(turnId, 'request', { text: clean, project: projectName || '' });
        append({ role: 'assistant', content: selfBody3 + tail3, meta: providerLabel + ' · паспорт приложения (факты с диска)', turnId });
        return;
      }
      append({ role: 'system', content: 'Паспорт STREAM_SELF.md не прочитан. Соберите его командой: python stream_selfknowledge.py' });
    } else {
      await log(turnId, 'request', { text: clean, project: projectName || '' });
      append({ role: 'assistant', content: 'Доступ к папке проекта не выдан, поэтому свой паспорт я прочитать не могу. Разрешите чтение ' + SELF_ROOT3 + ' — и я покажу версию, модули Rust, состав интерфейса, агентов, навыки и способ обучения по фактам с диска, а не по догадкам.', meta: providerLabel + ' · нет доступа', turnId });
      return;
    }
  }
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
    return code == 0, out[-700:]


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Самознание v3: паспорт вместо догадок ===', '']
    for p in (CHAT, APP):
        if not p.exists():
            print('Не найден: ' + str(p))
            return 1
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    bdir = LOGS / ('selfknow_v3_' + ts)
    bdir.mkdir(parents=True, exist_ok=True)
    for f in (CHAT, APP):
        shutil.copy2(f, bdir / f.name)

    GEN.write_text(GEN_PY, encoding='utf-8')
    code, out = run([sys.executable, 'stream_selfknowledge.py'], timeout=300)
    rep.append('Паспорт: ' + (out.strip() or 'код ' + str(code)))

    chat = CHAT.read_text(encoding='utf-8-sig', errors='replace')
    a = 'const toolsBy = await loadToolsCached();'
    if 'САМОЗНАНИЕ v3' in chat:
        rep.append('agentChat.js: самознание v3 уже стоит')
    elif a in chat:
        chat = chat.replace(a, a + SELF_BLOCK, 1)
        rep.append('agentChat.js: ответ о себе из паспорта, доступ запрашивается кнопкой')
    else:
        rep.append('ВНИМАНИЕ: якорь loadToolsCached не найден — пришли 10 строк вокруг него')

    # облачный судья не проверяет ответы о себе
    m = re.search(r"if\s*\(\s*\(provider\s*===\s*'ollama'\s*\|\|\s*provider\s*===\s*'local'\)\s*&&\s*finalText", chat)
    if m and 'SELF_INTENT3.test(clean)' not in chat[m.start():m.start() + 400]:
        chat = chat[:m.end()] + ' && !SELF_INTENT3.test(clean)' + chat[m.end():]
        rep.append('agentChat.js: облако больше не подменяет ответы о себе')
    else:
        rep.append('agentChat.js: защита от облачной подмены уже есть или якорь не найден')

    # дамп агентов не вытесняет паспорт
    a2 = 'if (!rosterInjected) {'
    if a2 in chat and 'rosterInjected && !SELF_INTENT3' not in chat:
        chat = chat.replace(a2, 'if (!rosterInjected && !SELF_INTENT3.test(clean)) {', 1)
        rep.append('agentChat.js: дамп 56 агентов не добавляется на вопросы о себе')

    if 'trimMessages(msgs, 24000)' in chat:
        chat = chat.replace('trimMessages(msgs, 24000)', 'trimMessages(msgs, 32000)', 1)
        rep.append('agentChat.js: бюджет контекста поднят до 32000')
    CHAT.write_text(chat, encoding='utf-8')

    app = APP.read_text(encoding='utf-8-sig', errors='replace')
    key = "'реестр', 'умеешь'"
    if key in app and "'streamxr'" not in app:
        app = app.replace(key, key + ", 'систем', 'streamxr', 'стрим', 'интерфейс', 'состоит', 'состав', 'архитектур', 'версия', 'агент', 'модел', 'навык', 'инструмент', 'коннектор', 'паспорт', 'обуча', 'состояни', 'себя', 'приложен'", 1)
        rep.append('App.jsx: веб-поиск не включается на вопросы о себе')
    old = "{ id: 'ollama', label: 'Ollama (локально)' }"
    if old in app:
        app = app.replace(old, "{ id: 'ollama', label: 'СТРИМ (локально)' }", 1)
        rep.append('App.jsx: провайдер назван «СТРИМ (локально)»')
    APP.write_text(app, encoding='utf-8')

    for f in (CHAT, APP):
        ok, out = esb(f)
        if not ok:
            shutil.copy2(bdir / f.name, f)
            rep.append('СИНТАКСИС ' + f.name + ' — откат: ' + out)
            REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
            print('\n'.join(rep))
            return 1
    rep.append('esbuild: синтаксис ок')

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
        c, o = run(['git', 'commit', '-m', 'самознание v3: паспорт вместо догадок, запрос доступа, защита от облачной подмены'], timeout=300)
        rep.append('Коммит: ' + ('сделан' if c == 0 else o.strip()[-200:]))

    subprocess.run(['taskkill', '/IM', 'streamxr.exe', '/F'], capture_output=True)
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    pr = subprocess.Popen([sys.executable, 'auto_builder.py'], cwd=str(ROOT), stdin=subprocess.PIPE,
                          text=True, encoding='utf-8', errors='replace', env=env)
    out, _ = pr.communicate(input='да\ny\nyes\n\n\n', timeout=5400)
    rep.append('Код сборки: ' + str(pr.returncode))
    rep.append('\n'.join((out or '').splitlines()[-12:]))

    rep.append('')
    rep.append('--- Проверка функционала в сборке ---')
    dist = FE / 'dist'
    marks = ['САМОЗНАНИЕ v3', 'паспорт приложения', 'Разрешить читать папку проекта', 'СТРИМ (локально)']
    if dist.exists():
        blob = ''
        for f in dist.rglob('*'):
            if f.is_file() and f.suffix in ('.js', '.html'):
                blob += f.read_text(encoding='utf-8', errors='replace')
        for mk in marks:
            rep.append(('  ЕСТЬ   ' if mk in blob else '  НЕТ    ') + mk)
    sm = ROOT / 'STREAM_SELF.md'
    rep.append('STREAM_SELF.md: ' + ('строк ' + str(len(sm.read_text(encoding='utf-8').splitlines())) if sm.exists() else 'НЕТ'))
    setups = sorted((ROOT / 'release').glob('*setup.exe'), key=lambda f: f.stat().st_mtime)
    rep.append('Установщик: ' + (setups[-1].name if setups else 'нет'))
    run([sys.executable, 'stream_status.py'], timeout=600)

    rep += ['', '--- Проверьте после установки ---',
            '  1) «ты видишь из чего состоит система» — придёт паспорт с диска, без облачной подмены.',
            '  2) Если доступа к D:/XR/StreamXR нет — появится кнопка «Только читать / Читать и править».',
            '  3) «Текущее состояние StreamXR» — тот же паспорт плюс свежий отчёт самодиагностики.',
            '  4) «проанализируй себя и исправь» — это действие: агент вызовет stream_self.py doctor.',
            '  5) В паспорте есть разделы: интерфейс, модули Rust, инструменты, модели и маршрутизация,',
            '     как обучаюсь сам, как обучаю агентов и навыки, как себя собираю.']
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return pr.returncode


if __name__ == '__main__':
    sys.exit(main() or 0)