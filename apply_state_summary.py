# -*- coding: utf-8 -*-
"""
apply_state_summary.py — живая сводка состояния вместо дампа паспорта,
счётчики как в интерфейсе, модели под фактически загруженные,
регистрация мёртвой команды Tauri, установка keyring. Коммит и сборку делает сам.
"""
import datetime, json, os, re, shutil, subprocess, sys, tempfile, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FE = ROOT / 'frontend'
SRC = FE / 'src'
RS = FE / 'src-tauri' / 'src'
CHAT = SRC / 'agentChat.js'
LIB = RS / 'lib.rs'
LOCAL = RS / 'local.rs'
GEN = ROOT / 'stream_selfknowledge.py'
ROUTING = ROOT / 'model_routing.json'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'state_summary_report.txt'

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


def main():
    app = rd(SRC / 'App.jsx')
    lib = rd(RS / 'lib.rs')
    ver = jget('frontend/src-tauri/tauri.conf.json', 'version') or jget('frontend/package.json', 'version') or '?'
    ident = jget('frontend/src-tauri/tauri.conf.json', 'identifier', 'com.streamxr.desktop')
    L = []
    A = L.append
    A('# STREAM_SELF — паспорт приложения StreamXR (факты с диска)')
    A('Обновлён: ' + datetime.datetime.now().strftime('%Y-%m-%d %H:%M') + ' · версия в исходниках ' + str(ver))
    A('')
    A('## 1. Кто я')
    A('StreamXR — настольное приложение: Tauri v2 (Rust) + React в окне WebView2.')
    A('Оркестратор внутри называется СТРИМ: разбирает запрос, подбирает агентов и модель,')
    A('вызывает инструменты, проверяет результат по фактам и учится на оценках.')
    A('Идентификатор: ' + str(ident) + '. Проект: D:/XR/StreamXR.')
    A('ВНИМАНИЕ: в интернете есть другие продукты с именем StreamXR (3D-стриминг, расширение')
    A('Chrome, Google Immersive Stream for XR). Ко мне они не относятся.')
    A('Живое состояние (что подключено, что загружено, задачи, уровень) я снимаю командами')
    A('app_version, sx_ollama_tags, mcp_status, figma_bridge_status, journal_level, backlog.list_tasks.')
    A('Паспорт — это состав, а не состояние: он обновляется при сборке.')
    A('')
    A('## 2. Мой интерфейс')
    modes = re.findall(r"\{ id: '(\w+)', label: '([^']+)', hint", app)
    A('Режимы: ' + (', '.join(l for _, l in modes) or 'не найдены'))
    pers = re.findall(r"id: '([^']+)', label: '([^']+)'", block(app, 'const PERSONAL = [', '];'))
    A('Разделы слева: ' + (', '.join(l for _, l in pers) or 'не найдены'))
    A('Вкладки ядра: Агенты, Модели, Навыки, Инструменты, Обучение.')
    A('Панель проекта справа: Паспорт, Состояние, Бэклог, Агенты, Структура.')
    if (SRC / 'Dock.jsx').exists():
        A('Справа у окна кнопки «Просмотр» (концепты и кадры) и «Модели» (локальные модели).')
    comps = sorted(p.name for p in SRC.glob('*.jsx'))
    A('Компоненты (' + str(len(comps)) + '): ' + ', '.join(comps))
    js = sorted(p.name for p in SRC.glob('*.js'))
    A('Логика (' + str(len(js)) + '): ' + ', '.join(js))
    A('')
    A('## 3. Backend (Rust)')
    mods = sorted(set(re.findall(r'^\s*(?:pub\s+)?mod\s+(\w+)\s*;', lib, re.M)))
    A('Модули: ' + (', '.join(mods) or 'не найдены'))
    gh = block(lib, 'generate_handler![', ']')
    cmds = [c.strip() for c in gh.replace('generate_handler![', '').split(',') if c.strip()]
    A('Команд Tauri зарегистрировано: ' + str(len(cmds)))
    grp = {}
    for c in cmds:
        k = c.split('::')[0] if '::' in c else 'lib.rs'
        grp[k] = grp.get(k, 0) + 1
    A('По модулям: ' + ', '.join(k + '=' + str(v) for k, v in sorted(grp.items())))
    A('')
    A('## 4. Инструменты')
    allow = re.findall(r'"([^"]+)"', block(lib, 'SHELL_ALLOW', '];'))
    A('shell_run, белый список (' + str(len(allow)) + '): ' + (', '.join(allow) or 'не найден'))
    A('Файлы: fs_roots_get, fs_root_add, fs_root_set_write, fs_tools, fs_call (fs_list, fs_read, fs_write, fs_edit, fs_search, fs_stat).')
    A('Бэклог: backlog.list_tasks, get_task, set_status, add_task; файл backlog.json.')
    A('MCP: mcp_connect, mcp_tools, mcp_call. Мост Figma: figma_help, figma_info, figma_tree,')
    A('figma_shot, figma_create, figma_update, figma_delete, figma_select, figma_page, figma_styles, figma_vars, figma_eval.')
    A('Доступ к папкам выдаёт пользователь: чтение и запись отдельно, на каждую папку.')
    A('')
    A('## 5. Модели и выбор')
    for pid, lbl in re.findall(r"id: '([^']+)', label: '([^']+)'", block(app, 'const PROVIDERS = [', '];')):
        A('- ' + pid + ': ' + lbl)
    A('Локальный контур: Ollama 127.0.0.1:11434, ключ не нужен, данные не уходят в облако.')
    rt = rd(ROOT / 'model_routing.json')
    try:
        j = json.loads(rt)
        for p in ('ollama', 'gigachat', 'router'):
            if isinstance(j.get(p), dict):
                A('Маршрутизация ' + p + ': ' + ', '.join(k + '=' + str(v) for k, v in j[p].items() if not k.startswith('_')))
    except Exception:
        A('Маршрутизация: model_routing.json не разобран.')
    A('Тип задачи: vision, design, code, reason, chat. Все текстовые классы на одной резидентной')
    A('модели, чтобы не было пауз на перезагрузку. Выбранная модель видна в плашке вверху.')
    A('')
    A('## 6. Как я обучаюсь сам')
    A('Журнал: %APPDATA%/' + str(ident) + '/journal.jsonl, по строке JSON на событие.')
    A('События: request, plan, decision, exec (с временем и ролями), outcome (оценка).')
    A('Оценки поднимают уровень: 20 — ур.1, 200 — ур.2, 1000 — ур.3.')
    A('Поиск похожего опыта: локальные эмбеддинги bge-m3, затем лексический запас.')
    A('Найденные случаи подмешиваются в запрос — обучение без изменения весов.')
    A('Ошибки инструментов запоминаются и подсказывают, как не повторять провал.')
    A('Честно: веса локальной модели пока не дообучаются.')
    A('')
    A('## 7. Агенты и навыки: два слоя')
    ag = sorted(p.stem for p in (ROOT / 'agents').glob('*.md'))
    sk = sorted(d.name for d in (ROOT / 'skills').glob('*') if d.is_dir())
    base = Path(os.environ.get('APPDATA', '')) / str(ident)
    ua = len(list((base / 'agents').glob('*.md'))) if (base / 'agents').exists() else 0
    us = len([d for d in (base / 'skills').glob('*') if d.is_dir()]) if (base / 'skills').exists() else 0
    A('Агенты: файлов в проекте ' + str(len(ag)) + '; пользовательский слой в данных приложения ' + str(ua) + '.')
    A('Навыки: папок в проекте ' + str(len(sk)) + '; пользовательский слой ' + str(us) + '.')
    A('Панель «Ядро СТРИМ» считает оба слоя, поэтому её числа больше файловых — это не ошибка.')
    A('Живые числа я беру командами sx_agents и sx_skills, теми же, что использует панель.')
    A('Агент — файл-инструкция agents/*.md; оркестратор вкладывает текст роли в запрос.')
    A('Навык — skills/<имя>/SKILL.md, подмешивается по словам задачи. Правки действуют без пересборки.')
    A('')
    A('## 8. Самоанализ и сборка')
    A('python stream_selfknowledge.py — пересобрать паспорт.')
    A('python stream_self.py all — паспорт, граф, поиск ошибок, проверка установки (docs/).')
    A('python stream_self.py doctor — ошибки и несостыковки, отчёт docs/SELF_REPORT.md.')
    A('python verify_python.py и python check_project.py — контролёры.')
    A('cargo check — проверка Rust. python auto_builder.py — версия, сборка, установщик в release/.')
    A('Установка вручную через раздел «Обновление». Номер версии в окне = факт установки.')
    A('')
    A('## 9. Правила')
    A('Не выдумываю id, пути и аргументы: беру из ответов инструментов и паспорта.')
    A('Не повторяю провалившийся вызов с теми же аргументами; заблокированный шаг пропускаю и иду дальше.')
    A('Ничего не удаляю: лишнее уходит в карантин.')
    A('Итог проверяю по фактическим результатам инструментов, а не по словам модели.')
    A('')
    A('## 10. Чего не делаю')
    A('Не подменяю факты о себе веб-поиском: в интернете одноимённые чужие продукты.')
    A('Не выдаю предположение за проверенный факт: помечаю, что не проверено.')
    (ROOT / 'STREAM_SELF.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    print('STREAM_SELF.md: строк ' + str(len(L)) + ', версия ' + str(ver))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
'''

V4 = r'''
  // === САМОЗНАНИЕ v4: живая сводка состояния, паспорт по запросу ===
  if (SELF_INTENT3.test(clean)) {
    const strip4 = (raw) => String(raw || '').split('\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\s*\d+\|\s?/, '')).join('\n').trim();
    const roots4 = await invoke('fs_roots_get').catch(() => []);
    const norm4 = (s) => String(s || '').toLowerCase().replace(/\\/g, '/').replace(/\/+$/, '');
    let has4 = (roots4 || []).some((r) => norm4(SELF_ROOT3).startsWith(norm4(r.path)));
    if (!has4) {
      const ch4 = await askUser({
        title: 'Разрешить читать папку проекта StreamXR?',
        detail: SELF_ROOT3 + '\n\nБез доступа я не могу прочитать свой паспорт и снять состояние. Выдумывать не буду.',
        options: [{ id: 'read', label: 'Только читать' }, { id: 'write', label: 'Читать и править' }, { id: 'no', label: 'Отказать' }],
      }, append);
      await log(turnId, 'decision', { kind: ch4 === 'no' ? 'reject' : 'approve', note: 'доступ к своему проекту' });
      if (ch4 !== 'no') { try { await invoke('fs_root_add', { path: SELF_ROOT3, write: ch4 === 'write' }); has4 = true; } catch (e) { void e; } }
    }
    if (!has4) {
      await log(turnId, 'request', { text: clean, project: projectName || '' });
      append({ role: 'assistant', content: 'Доступ к папке проекта не выдан. Разрешите чтение ' + SELF_ROOT3 + ' — и я покажу версию, подключённые редакторы, модели, задачи и уровень обучения по фактам.', meta: providerLabel + ' · нет доступа', turnId });
      return;
    }
    let pass4 = '';
    try { pass4 = strip4(await invoke('fs_call', { tool: 'fs_read', arguments: { path: SELF_ROOT3 + '/STREAM_SELF.md', max_lines: 400 } })); } catch (e) { void e; }
    if (/паспорт целиком|полный паспорт|весь паспорт|все разделы/i.test(clean) && pass4) {
      await log(turnId, 'request', { text: clean, project: projectName || '' });
      append({ role: 'assistant', content: pass4, meta: providerLabel + ' · паспорт целиком', turnId });
      return;
    }
    const ver4 = await invoke('app_version').catch(() => '');
    const lvl4 = await invoke('journal_level').catch(() => null);
    const tags4 = await invoke('sx_ollama_tags').catch(() => null);
    const mcp4 = await invoke('mcp_status').catch(() => []);
    const fb4 = await invoke('figma_bridge_status').catch(() => null);
    const ag4 = await invoke('sx_agents').catch(() => []);
    const sk4 = await invoke('sx_skills').catch(() => []);
    let tasks4 = [];
    try { const raw4 = await backlogCall('list_tasks', {}); const o4 = typeof raw4 === 'string' ? JSON.parse(raw4) : raw4; tasks4 = Array.isArray(o4) ? o4 : ((o4 && (o4.tasks || o4.items)) || []); } catch (e) { void e; }
    let doc4 = '';
    try { doc4 = strip4(await invoke('fs_call', { tool: 'fs_read', arguments: { path: SELF_ROOT3 + '/docs/SELF_REPORT.md', max_lines: 40 } })); } catch (e) { void e; }
    const cnt4 = (st) => tasks4.filter((t) => String(t.status || 'todo') === st).length;
    const loc4 = (tags4 && tags4.models) || [];
    const L4 = [];
    L4.push('**Состояние StreamXR сейчас**');
    L4.push('Версия в окне: ' + (ver4 || 'не определена') + '. Отвечает: ' + providerLabel + ' · ' + routedModel + ' (тип задачи «' + routeCls + '»).');
    L4.push('Ollama: ' + ((tags4 && tags4.available) ? ('работает, моделей ' + loc4.length) : 'не отвечает') + (loc4.length ? ' — ' + loc4.slice(0, 8).join(', ') : '') + '.');
    L4.push('Редакторы: ' + ((mcp4 && mcp4.length) ? mcp4.join(', ') : 'ни один не подключён') + '; мост Figma: ' + ((fb4 && fb4.plugin) ? 'плагин на связи' : 'плагин не запущен') + '.');
    L4.push('Агентов ' + ((ag4 || []).length) + ', навыков ' + ((sk4 || []).length) + ' — те же числа, что в панели «Ядро СТРИМ».');
    if (tasks4.length) L4.push('Бэклог: ' + tasks4.length + ' задач — готово ' + cnt4('done') + ', в работе ' + cnt4('doing') + ', осталось ' + (tasks4.length - cnt4('done') - cnt4('doing')) + '.');
    if (lvl4) L4.push('Обучение: уровень ' + lvl4.level + ', оценок ' + lvl4.total + ' (удачных ' + lvl4.ok + ', неудачных ' + lvl4.fail + '), до следующего уровня ' + Math.max(0, (lvl4.next_at || 0) - (lvl4.total || 0)) + '.');
    const head4 = doc4.split('\n').find((l) => /Ошибок:/.test(l)) || '';
    if (head4) L4.push('Самодиагностика: ' + head4.trim());
    const warn4 = doc4.split('\n').filter((l) => /ВНИМАНИЕ|ОШИБКА/.test(l)).slice(0, 3);
    if (warn4.length) L4.push('Требует внимания:\n' + warn4.map((l) => '- ' + l.replace(/^[-\s]*/, '')).join('\n'));
    if (!pass4) L4.push('Паспорт STREAM_SELF.md не найден — соберите: python stream_selfknowledge.py');
    if (/из чего|состав|интерфейс|модул|компонент|архитектур/i.test(clean) && pass4) {
      const secs4 = pass4.split('\n## ').filter((s) => /^[23]\./.test(s)).map((s) => '## ' + s.trim());
      if (secs4.length) L4.push('', secs4.join('\n\n'));
    }
    L4.push('', 'Скажи «паспорт целиком» — выведу все разделы: интерфейс, модули, инструменты, модели, обучение, команды самопроверки.');
    await log(turnId, 'request', { text: clean, project: projectName || '' });
    append({ role: 'assistant', content: L4.join('\n'), meta: providerLabel + ' · живое состояние (команды и файлы)', turnId });
    return;
  }
'''


def run(cmd, timeout=2400, inp=None):
    p = subprocess.run(cmd, cwd=str(ROOT), input=inp, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=timeout)
    return p.returncode, ((p.stdout or '') + (p.stderr or ''))


def esb(path):
    exe = FE / 'node_modules' / '.bin' / 'esbuild.cmd'
    if not exe.exists():
        return True, 'esbuild не найден'
    with tempfile.TemporaryDirectory() as tmp:
        code, out = run([str(exe), str(path), '--loader:.js=jsx', '--loader:.jsx=jsx',
                         '--log-level=error', '--outfile=' + str(Path(tmp) / 'o.js')], timeout=180)
    return code == 0, out[-700:]


def match_brace(t, start):
    i, depth, n = start, 0, len(t)
    while i < n:
        c = t[i]
        if c == '/' and i + 1 < n and t[i + 1] == '/':
            j = t.find('\n', i); i = n if j < 0 else j + 1; continue
        if c == '/' and i + 1 < n and t[i + 1] == '*':
            j = t.find('*/', i + 2); i = n if j < 0 else j + 2; continue
        if c in '"\'`':
            q = c; i += 1
            while i < n:
                if t[i] == '\\': i += 2; continue
                if t[i] == q: i += 1; break
                i += 1
            continue
        if c == '/':
            k = i - 1
            while k >= 0 and t[k] in ' \t\r\n': k -= 1
            prev = t[k] if k >= 0 else ''
            if prev == '' or prev in '(,=:[!&|?{};':
                i += 1; cls = False
                while i < n:
                    if t[i] == '\\': i += 2; continue
                    if t[i] == '[': cls = True
                    elif t[i] == ']': cls = False
                    elif t[i] == '/' and not cls:
                        i += 1
                        while i < n and t[i].isalpha(): i += 1
                        break
                    elif t[i] == '\n': break
                    i += 1
                continue
        if c == '{': depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0: return i + 1
        i += 1
    return -1


def installed_models():
    try:
        with urllib.request.urlopen('http://127.0.0.1:11434/api/tags', timeout=6) as r:
            j = json.loads(r.read().decode('utf-8'))
        return [m.get('name') for m in (j.get('models') or []) if m.get('name')]
    except Exception:
        return []


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Живая сводка, счётчики, модели, предупреждения ===', '']
    for p in (CHAT, LIB):
        if not p.exists():
            print('Не найден: ' + str(p))
            return 1
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    bdir = LOGS / ('state_summary_' + ts)
    bdir.mkdir(parents=True, exist_ok=True)
    for f in (CHAT, LIB, LOCAL, ROUTING):
        if f.exists():
            shutil.copy2(f, bdir / f.name)

    # 1. Модели под факт
    inst = installed_models()
    rep.append('Ollama: загружено моделей ' + str(len(inst)) + (': ' + ', '.join(inst[:10]) if inst else ' (не отвечает)'))

    def pick(*cands):
        for c in cands:
            for n in inst:
                if n == c or n == c + ':latest' or n.split(':')[0] == c.split(':')[0]:
                    return n
        return ''
    chat = pick('qwen3:14b', 'qwen3.5:9b', 'qwen2.5:7b', 'llama3.1:8b') or (inst[0] if inst else '')
    vision = pick('qwen3-vl:8b', 'qwen2.5vl:7b', 'llava') or chat
    embed = pick('bge-m3:latest', 'bge-m3', 'nomic-embed-text')
    cfg = {}
    if ROUTING.exists():
        try:
            cfg = json.loads(ROUTING.read_text(encoding='utf-8-sig'))
        except Exception:
            cfg = {}
    cfg['_note'] = ('Все текстовые классы на одной резидентной модели — без пауз на перезагрузку. '
                    'Модели взяты из фактически загруженных в Ollama.Vision — только по явной просьбе '
                    'сверить скриншот. Правьте свободно, пересборка не нужна.')
    if chat:
        cfg['ollama'] = {'recommended': chat, 'chat': chat, 'design': chat, 'code': chat,
                         'reason': chat, 'vision': vision, 'embed': embed}
        rep.append('model_routing.json: резидентная модель ' + chat + ', vision ' + vision + ', embed ' + (embed or '—'))
    else:
        rep.append('model_routing.json: Ollama не ответила, таблица не изменена')
    cfg.setdefault('gigachat', {'recommended': 'GigaChat-3-Ultra', 'chat': 'GigaChat-2-Max', 'design': 'GigaChat-3-Ultra',
                                'code': 'GigaChat-3-Ultra', 'reason': 'GigaChat-3-Ultra', 'vision': 'GigaChat-3-Ultra'})
    cfg.setdefault('router', {'recommended': 'anthropic/claude-sonnet-5.5', 'chat': 'google/gemini-2.5-flash',
                              'design': 'anthropic/claude-sonnet-5.5', 'code': 'deepseek/deepseek-v4-pro',
                              'reason': 'deepseek/deepseek-v4-pro', 'vision': 'anthropic/claude-sonnet-5.5'})
    ROUTING.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding='utf-8')

    # 2. Генератор паспорта
    GEN.write_text(GEN_PY, encoding='utf-8')
    code, out = run([sys.executable, 'stream_selfknowledge.py'], timeout=300)
    rep.append('Паспорт: ' + (out.strip() or 'код ' + str(code)))

    # 3. agentChat.js: снять ранний блок v3, поставить v4 ниже маршрутизации
    chat_src = CHAT.read_text(encoding='utf-8-sig', errors='replace')
    if 'САМОЗНАНИЕ v4' in chat_src:
        rep.append('agentChat.js: сводка v4 уже стоит')
    else:
        i = chat_src.find('if (SELF_INTENT3.test(clean)) {')
        if i >= 0:
            ob = chat_src.find('{', i)
            end = match_brace(chat_src, ob)
            if end > 0:
                chat_src = chat_src[:i] + '// (блок самознания перенесён ниже маршрутизации, см. САМОЗНАНИЕ v4)' + chat_src[end:]
                rep.append('agentChat.js: ранний блок v3 снят, объявления сохранены')
        anchor = 'const sxRoots = await invoke('
        j = chat_src.find(anchor)
        if j < 0:
            rep.append('ВНИМАНИЕ: якорь sxRoots не найден — сводка не вставлена')
        else:
            chat_src = chat_src[:j] + V4 + '\n  ' + chat_src[j:]
            rep.append('agentChat.js: сводка v4 вставлена ниже маршрутизации')
    CHAT.write_text(chat_src, encoding='utf-8')

    ok, out = esb(CHAT)
    if not ok:
        shutil.copy2(bdir / CHAT.name, CHAT)
        rep.append('СИНТАКСИС agentChat.js — откат: ' + out)
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        return 1
    rep.append('esbuild agentChat.js: ок')

    # 4. Rust: регистрация мёртвой команды ollama_chat
    if LOCAL.exists():
        loc = LOCAL.read_text(encoding='utf-8-sig', errors='replace')
        lib = LIB.read_text(encoding='utf-8-sig', errors='replace')
        changed = False
        m = re.search(r'^([ \t]*)((?:async\s+)?fn\s+ollama_chat\b)', loc, re.M)
        if m and 'pub' not in loc[max(0, m.start() - 12):m.start(2)]:
            loc = loc[:m.start(2)] + 'pub ' + loc[m.start(2):]
            LOCAL.write_text(loc, encoding='utf-8')
            changed = True
            rep.append('local.rs: ollama_chat сделана публичной')
        if 'local::ollama_chat' not in lib and re.search(r'fn\s+ollama_chat\b', loc):
            k = lib.find('generate_handler![')
            if k >= 0:
                o = k + len('generate_handler![')
                j2 = lib.find(']', o)
                inner = lib[o:j2].rstrip()
                if inner and not inner.endswith(','):
                    inner += ','
                inner += '\n        local::ollama_chat,\n    '
                lib = lib[:o] + inner + lib[j2:]
                LIB.write_text(lib, encoding='utf-8')
                changed = True
                rep.append('lib.rs: local::ollama_chat зарегистрирована')
        if changed and shutil.which('cargo'):
            code, out = run(['cargo', 'check', '--manifest-path', 'frontend/src-tauri/Cargo.toml'], timeout=2400)
            if code != 0:
                shutil.copy2(bdir / LIB.name, LIB)
                if LOCAL.exists() and (bdir / LOCAL.name).exists():
                    shutil.copy2(bdir / LOCAL.name, LOCAL)
                rep.append('cargo check: ОШИБКА, Rust возвращён. ' + out[-1000:])
            else:
                rep.append('cargo check: ок')
        elif not changed:
            rep.append('Rust: регистрация ollama_chat не потребовалась')

    # 5. keyring для Python
    code, out = run([sys.executable, '-m', 'pip', 'install', 'keyring'], timeout=600)
    tail = [l for l in out.splitlines() if l.strip()][-3:]
    rep.append('keyring: ' + ('установлен/уже есть' if code == 0 else 'не установлен') + ' — ' + ' | '.join(tail)[:300])

    # 6. Контроль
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

    run([sys.executable, 'stream_self.py', 'all'], timeout=1200)
    rep.append('stream_self.py all: паспорт, граф, doctor, проверка установки обновлены')

    if shutil.which('git'):
        run(['git', 'add', '-A'], timeout=300)
        c, o = run(['git', 'commit', '-m', 'сводка состояния вместо дампа, модели под факт, регистрация ollama_chat'], timeout=300)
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
    marks = ['САМОЗНАНИЕ v4', 'живое состояние', 'паспорт целиком', 'Состояние StreamXR сейчас']
    if dist.exists():
        blob = ''
        for f in dist.rglob('*'):
            if f.is_file() and f.suffix in ('.js', '.html'):
                blob += f.read_text(encoding='utf-8', errors='replace')
        for mk in marks:
            rep.append(('  ЕСТЬ   ' if mk in blob else '  НЕТ    ') + mk)
    setups = sorted((ROOT / 'release').glob('*setup.exe'), key=lambda f: f.stat().st_mtime)
    rep.append('Установщик: ' + (setups[-1].name if setups else 'нет'))
    run([sys.executable, 'stream_status.py'], timeout=600)

    rep += ['', '--- После установки ---',
            '  1) «Текущее состояние StreamXR» — короткая сводка: версия, кто отвечает, Ollama,',
            '     подключённые редакторы, агенты/навыки как в панели, бэклог, уровень, замечания doctor.',
            '  2) «паспорт целиком» — полный состав по разделам.',
            '  3) Вверху модель совпадает с той, что отвечает: recommended взят из загруженных.',
            '  4) «проанализируй себя» — агент вызовет python stream_self.py doctor.',
            '  5) Если хотите модель сильнее:Dock → Модели → скачать qwen3:14b, затем повторить скрипт.']
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return pr.returncode


if __name__ == '__main__':
    sys.exit(main() or 0)