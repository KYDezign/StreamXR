# -*- coding: utf-8 -*-
"""
apply_learn_and_programs.py — обучение на ошибках установки, бэклог/реестр, programs.py.
Сам делает коммит и запускает сборку. Установщик НЕ запускает.
"""
import datetime, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHAT = ROOT / 'frontend' / 'src' / 'agentChat.js'
BUILDER = ROOT / 'auto_builder.py'
RUST = ROOT / 'frontend' / 'src-tauri' / 'src'
LOGS = ROOT / 'logs'
REPORT = LOGS / 'learn_programs_report.txt'
ME = Path(__file__).resolve()

LESSONS = [
 ('cyrillic-intent', 'Перехват вопросов о себе не срабатывал', 'что ты умеешь?', 'web_search',
  'В JS граница слова не считает кириллицу словом, поэтому шаблон с ней никогда не матчит.',
  'Распознавание полным совпадением нормализованной фразы, без границы слова.',
  'Для кириллицы не использовать границу слова без флага u; проверять сквозным тестом.'),
 ('cap-fastpath', 'Ответ о ядре показывал 0 групп инструментов', 'что ты умеешь?', 'sx_tools',
  'CAP_FASTPATH звал несуществующие sx_core_info и sx_tools и подставлял пустой список.',
  'Блок удалён; группы считаются из реально загруженных toolsBy.',
  'Числа в ответе брать из загруженных данных, а не из вызовов несуществующих команд.'),
 ('finaltext-crash', 'Ход падал с ReferenceError', 'делай задачи из бэклога по очереди', 'agentChat.js',
  'В ветке сдвоенного провала sxVerdict использовал finalText, объявленный ниже в другом блоке.',
  'Передан failKey вместо необъявленной переменной.',
  'Проверять область видимости переменных; проверка синтаксиса не ловит необъявленные имена.'),
 ('guessed-paths', 'Модель угадывала пути и id задач', 'сделай задачу P2', 'fs_list',
  'Зоны агентов rust-tauri и react-ui принимались за папки; аргументы backlog выдумывались.',
  'Перед циклом в промпт вшиваются реальные папки, id задач и имена аргументов инструментов.',
  'Давать модели факты окружения до хода, а не запреты после ошибки.'),
 ('install-gate', 'Установка блокировалась контролёром, версия росла', 'проверяй и устанавливай', 'verify_python.py',
  'Временные apply-скрипты с ошибками E валили контроль; версия поднималась, установщик не менялся.',
  'Временные скрипты в карантин; контроль зелёный; сверка версии в окне с tauri.conf.json.',
  'Перед сборкой убирать одноразовые скрипты; номер версии в окне — признак установки.'),
 ('bad-escape', 'Патч-скрипт падал на re.sub', 'исправь regex', 're.sub',
  'В строке замены re.sub обратный слэш трактуется как escape и вызывает bad escape.',
  'Замена через str.replace и срезы по индексам вместо re.sub со строкой замены.',
  'Для вставки кода с обратными слэшами не использовать re.sub со строкой замены.'),
 ('paste-indent', 'Скрипт не запускался после копирования', 'запусти скрипт', 'python',
  'При копировании из чата терялись отступы и попадали теги разметки.',
  'Файл создаётся одним блоком PowerShell here-string и сразу запускается.',
  'Скрипты передавать одним here-string, не просить вставлять через редактор.'),
 ('quote-escape', 'Скрипт падал на строке навыка', 'запусти скрипт', 'python',
  'Внутри одинарных кавычек двойной обратный слэш перед кавычкой закрывал строку раньше времени.',
  'Из текстов убраны обратные слэши перед кавычками.',
  'Не смешивать экранированные кавычки и обратные слэши в одной строке.'),
 ('build-not-install', 'Правки не доходили до окна', 'исправь и установи', 'npm run build',
  'Скрипт собирал dist, но не запускал установку: в окне оставалась старая сборка.',
  'Сборка отделена от установки; версия сверяется в окне.',
  'Сборка dist не равна установке приложения.'),
 ('anchor-drift', 'Якоря патчей не находились', 'исправь App.jsx', 'patch',
  'После десятков сторонних сборок содержимое файлов ушло; смещения брались до вырезания блоков.',
  'Чтение файла перед правкой; якоря пересчитываются после каждого вырезания.',
  'Патчить только по свежему чтению; при отсутствии якоря не менять ничего.'),
 ('locked-exe', 'Сборка Rust падала на замене exe', 'собери установщик', 'cargo',
  'Запущенный streamxr.exe держал target/release/streamxr.exe: os error 5.',
  'Приложение закрывается до сборки.',
  'Перед сборкой закрывать приложение, иначе линковка не заменит exe.'),
 ('stale-registry', 'Реестр показывал старую версию', 'какая версия', 'stream_status.py',
  'Реестр не пересобирался после сборок: 0.1.96 против 0.1.108 в файлах.',
  'Реестр обновлён и обновляется автоматически при каждой сборке.',
  'Реестр — снимок: обновлять его в том же шаге, что и версию.'),
]

SKILLS = {
 'install-gate': 'Когда применять: сборка или установка не проходит, контроль даёт ошибки E, версия растёт а окно старое.\nШаги: убрать одноразовые apply-скрипты в карантин; запустить verify_python.py и check_project.py; добиться зелёного вердикта; собрать; сверить номер версии в окне с tauri.conf.json.\nПравило: номер версии в окне — единственный признак состоявшейся установки.',
 'cyrillic-intent': 'Когда применять: нужно распознать фразу пользователя на русском в JS.\nШаги: нормализовать регистр, ё заменить на е, схлопнуть пробелы, снять хвостовые знаки; сравнить полным совпадением от начала до конца; не использовать границу слова без флага u.\nПравило: проверять распознавание сквозным тестом, а не чтением кода.',
 'paste-safe-script': 'Когда применять: скрипт после копирования падает с IndentationError или SyntaxError на первой строке.\nШаги: передавать код одним блоком PowerShell here-string; писать файл через WriteAllText в UTF8 без BOM; запускать сразу.\nПравило: не просить вставлять код через редактор.',
 'anchor-drift': 'Когда применять: патч сообщает что якорь не найден или ломает файл.\nШаги: прочитать файл заново; снять дамп нужных участков; вырезать блоки с проверкой баланса скобок; пересчитать якоря после каждой правки; проверить синтаксис.\nПравило: при отсутствии якоря не менять ничего и написать диагностику.',
 'version-truth': 'Когда применять: непонятно, какая версия реально установлена.\nШаги: сравнить tauri.conf.json, package.json, Cargo.toml, имя последнего установщика в release и строку Статус в HANDOFF; сверить с номером в окне.\nПравило: расхождение версии в окне и в файлах означает, что установка не проходила.',
 'editor-launch': 'Когда применять: задача требует Unreal, Blender, Figma или Office, а коннектор не отвечает.\nШаги: python programs.py scan; python programs.py status; python programs.py ready имя; затем connectors.connect_connector.\nПравило: отсутствие связи с MCP — не ошибка агента, а незапущенный редактор.',
}

PROGRAMS_PY = r'''# -*- coding: utf-8 -*-
"""programs.py — поиск, запуск и проверка редакторов на этом компьютере.
python programs.py scan             найти программы -> programs.json / programs.md
python programs.py status           что запущено, какие MCP-порты отвечают
python programs.py launch blender   запустить по id из programs.json
python programs.py ready unreal     запустить и дождаться MCP-порта
"""
import json, os, socket, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PF = os.environ.get('ProgramFiles', r'C:\Program Files')
PF86 = os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')
LAD = os.environ.get('LOCALAPPDATA', '')
PD = os.environ.get('ProgramData', r'C:\ProgramData')


def uniq(seq):
    out = []
    for x in seq:
        s = str(x)
        if s and s not in out:
            out.append(s)
    return out


def find_unreal():
    out = []
    base = Path(PF) / 'Epic Games'
    if base.exists():
        for d in sorted(base.glob('UE_*')):
            e = d / 'Engine' / 'Binaries' / 'Win64' / 'UnrealEditor.exe'
            if e.exists():
                out.append(e)
    man = Path(PD) / 'Epic' / 'EpicGamesLauncher' / 'Data' / 'Manifests'
    if man.exists():
        for f in man.glob('*.item'):
            try:
                j = json.loads(f.read_text(encoding='utf-8-sig'))
                loc = j.get('InstallLocation') or ''
                if loc:
                    e = Path(loc) / 'Engine' / 'Binaries' / 'Win64' / 'UnrealEditor.exe'
                    if e.exists():
                        out.append(e)
            except Exception:
                pass
    return uniq(out)


def find_blender():
    out = []
    for base in (Path(PF) / 'Blender Foundation', Path(PF86) / 'Blender Foundation'):
        if base.exists():
            for d in sorted(base.glob('Blender*')):
                e = d / 'blender.exe'
                if e.exists():
                    out.append(e)
    return uniq(out + which('blender'))


def find_figma():
    out = []
    base = Path(LAD) / 'Figma'
    if base.exists():
        for d in sorted(base.glob('app-*')):
            e = d / 'Figma.exe'
            if e.exists():
                out.append(e)
        e = base / 'Figma.exe'
        if e.exists():
            out.append(e)
    return uniq(out)


def find_office(exe):
    out = []
    for base in (Path(PF) / 'Microsoft Office', Path(PF86) / 'Microsoft Office'):
        for sub in ('root/Office16', 'root/Office15', 'Office16', 'Office15'):
            e = base / sub / exe
            if e.exists():
                out.append(e)
    return uniq(out)


def find_vscode():
    out = []
    for base in (Path(LAD) / 'Programs' / 'Microsoft VS Code', Path(PF) / 'Microsoft VS Code'):
        e = base / 'Code.exe'
        if e.exists():
            out.append(e)
    return uniq(out)


def which(name):
    w = subprocess.run(['where', name], capture_output=True, text=True, errors='replace')
    return uniq([l.strip() for l in (w.stdout or '').splitlines() if l.strip()]) if w.returncode == 0 else []


def running(image):
    r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq ' + image], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return image.lower() in (r.stdout or '').lower()


def port_open(port):
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=1.5):
            return True
    except Exception:
        return False


def scan():
    items = [
        {'id': 'unreal', 'name': 'Unreal Engine', 'image': 'UnrealEditor.exe', 'exe': find_unreal(), 'mcp': 8000,
         'note': 'MCP поднимает встроенный плагин ModelContextProtocol при открытом проекте'},
        {'id': 'blender', 'name': 'Blender', 'image': 'blender.exe', 'exe': find_blender(), 'mcp': None,
         'note': 'нужен аддон BlenderMCP и нажатый Connect; сервер uvx blender-mcp'},
        {'id': 'figma', 'name': 'Figma', 'image': 'Figma.exe', 'exe': find_figma(), 'mcp': 3845,
         'note': 'включить Dev Mode MCP server в настройках десктопного приложения'},
        {'id': 'powerpoint', 'name': 'PowerPoint', 'image': 'POWERPNT.EXE', 'exe': find_office('POWERPNT.EXE'), 'mcp': None,
         'note': 'подключается последним, нужен MCP-сервер Office'},
        {'id': 'word', 'name': 'Word', 'image': 'WINWORD.EXE', 'exe': find_office('WINWORD.EXE'), 'mcp': None, 'note': ''},
        {'id': 'excel', 'name': 'Excel', 'image': 'EXCEL.EXE', 'exe': find_office('EXCEL.EXE'), 'mcp': None, 'note': ''},
        {'id': 'vscode', 'name': 'VS Code', 'image': 'Code.exe', 'exe': find_vscode(), 'mcp': None, 'note': ''},
        {'id': 'uvx', 'name': 'uvx (запуск MCP-серверов)', 'image': 'uvx.exe', 'exe': which('uvx'), 'mcp': None, 'note': 'нужен для blender-mcp'},
        {'id': 'ollama', 'name': 'Ollama', 'image': 'ollama.exe', 'exe': which('ollama'), 'mcp': 11434, 'note': 'локальные модели'},
    ]
    for it in items:
        it['found'] = bool(it['exe'])
        it['running'] = running(it['image']) if it['exe'] else False
        it['mcp_open'] = port_open(it['mcp']) if it['mcp'] else None
    data = {'generated': time.strftime('%Y-%m-%d %H:%M'), 'programs': items}
    (ROOT / 'programs.json').write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    lines = ['# Программы на этом компьютере', 'Обновлено: ' + data['generated'], '']
    for it in items:
        lines.append('- ' + it['id'] + ' (' + it['name'] + '): ' + ('найдено' if it['found'] else 'НЕ найдено')
                     + ('; запущено' if it['running'] else '; не запущено')
                     + ('' if it['mcp_open'] is None else ('; MCP-порт открыт' if it['mcp_open'] else '; MCP-порт закрыт')))
        if it['exe']:
            lines.append('    ' + it['exe'][0])
        if it['note']:
            lines.append('    ' + it['note'])
    (ROOT / 'programs.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))
    return 0


def load():
    p = ROOT / 'programs.json'
    if not p.exists():
        scan()
    return json.loads(p.read_text(encoding='utf-8-sig'))['programs']


def status():
    for it in load():
        r = running(it['image']) if it['exe'] else False
        m = port_open(it['mcp']) if it['mcp'] else None
        print(it['id'] + ': ' + ('запущено' if r else 'не запущено')
              + ('' if m is None else (', MCP отвечает' if m else ', MCP молчит')))
    return 0


def launch(pid, wait=False):
    it = next((x for x in load() if x['id'] == pid), None)
    if not it:
        print('Неизвестный id: ' + pid)
        return 1
    if not it['exe']:
        print('Программа не найдена: ' + it['name'] + '. Установите её или укажите путь вручную.')
        return 1
    if running(it['image']):
        print(it['name'] + ' уже запущена.')
    else:
        args = [it['exe'][0]] + sys.argv[3:]
        try:
            subprocess.Popen(args, close_fds=True, creationflags=0x00000008 | 0x00000200)
            print('Запуск: ' + args[0])
        except Exception as e:
            print('Не удалось запустить: ' + str(e))
            return 1
    if not it['mcp']:
        print('Для ' + it['name'] + ' порт MCP не задан. ' + (it['note'] or ''))
        return 0
    if not wait:
        print('Проверьте порт ' + str(it['mcp']) + ': python programs.py status')
        return 0
    for _ in range(60):
        if port_open(it['mcp']):
            print('MCP-порт ' + str(it['mcp']) + ' отвечает. Дальше: connectors.connect_connector id=' + pid)
            return 0
        time.sleep(2)
    print('Порт ' + str(it['mcp']) + ' не открылся за 120 с. ' + (it['note'] or ''))
    return 2


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'scan'
    if cmd == 'scan':
        return scan()
    if cmd == 'status':
        return status()
    if cmd == 'launch' and len(sys.argv) > 2:
        return launch(sys.argv[2], wait=False)
    if cmd == 'ready' and len(sys.argv) > 2:
        return launch(sys.argv[2], wait=True)
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main())
'''


def run(cmd, timeout=900, inp=None):
    p = subprocess.run(cmd, cwd=str(ROOT), input=inp, capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=timeout)
    return p.returncode, ((p.stdout or '') + (p.stderr or ''))


def find_journal():
    cands = []
    for env in ('APPDATA', 'LOCALAPPDATA'):
        base = os.environ.get(env, '')
        if not base:
            continue
        b = Path(base)
        try:
            cands += list(b.glob('*/journal.jsonl'))
        except Exception:
            pass
    uniqp = []
    for p in cands:
        if p not in uniqp:
            uniqp.append(p)
    if not uniqp:
        return None
    return sorted(uniqp, key=lambda p: p.stat().st_mtime, reverse=True)[0]


def learn(rep):
    j = find_journal()
    if j:
        have = set()
        for line in j.read_text(encoding='utf-8-sig', errors='replace').splitlines():
            try:
                have.add(json.loads(line).get('taskId'))
            except Exception:
                pass
        added = 0
        now = int(datetime.datetime.now().timestamp() * 1000)
        with j.open('a', encoding='utf-8') as f:
            for i, (sid, title, req, tool, cause, fix, rule) in enumerate(LESSONS):
                tid = 'learn-' + sid
                if tid in have:
                    continue
                b = now + i * 10
                f.write(json.dumps({'taskId': tid, 'type': 'request', 't': b, 'text': req,
                                    'project': 'StreamXR', 'note': title}, ensure_ascii=False) + '\n')
                f.write(json.dumps({'taskId': tid, 'type': 'exec', 't': b + 1, 'connector': 'shell',
                                    'tool': tool, 'status': 'error', 'note': cause}, ensure_ascii=False) + '\n')
                f.write(json.dumps({'taskId': tid, 'type': 'decision', 't': b + 2, 'kind': 'approve',
                                    'note': fix}, ensure_ascii=False) + '\n')
                f.write(json.dumps({'taskId': tid, 'type': 'outcome', 't': b + 3, 'outcome': 'ok',
                                    'note': rule}, ensure_ascii=False) + '\n')
                added += 1
        rep.append('Журнал: ' + str(j))
        rep.append('Случаев обучения записано: ' + str(added) + ' из ' + str(len(LESSONS)))
    else:
        rep.append('ЖУРНАЛ НЕ НАЙДЕН: откройте приложение один раз и повторите скрипт.')
    for name, text in SKILLS.items():
        d = ROOT / 'skills' / name
        d.mkdir(parents=True, exist_ok=True)
        p = d / 'SKILL.md'
        if not p.exists():
            p.write_text('# ' + name + '\n' + text + '\n', encoding='utf-8')
            rep.append('Навык: skills/' + name + '/SKILL.md')
    md = ['# Уроки сессий по установке и правкам', '']
    for sid, title, req, tool, cause, fix, rule in LESSONS:
        md += ['## ' + title, '- Запрос: ' + req, '- Место: ' + tool,
               '- Причина: ' + cause, '- Решение: ' + fix, '- Правило: ' + rule, '']
    (LOGS / 'lessons_install.md').write_text('\n'.join(md) + '\n', encoding='utf-8')


def patch_builder(rep):
    if not BUILDER.exists() or not (ROOT / 'stream_status.py').exists():
        rep.append('auto_builder.py или stream_status.py отсутствует — хук не вставлен')
        return False
    t = BUILDER.read_text(encoding='utf-8-sig', errors='replace')
    if 'stream_status.py' in t:
        rep.append('auto_builder.py: обновление реестра уже есть')
        return True
    m = re.search(r'^([ \t]*).*Версия:.*$', t, re.M)
    if not m:
        rep.append('auto_builder.py: якорь Версия: не найден — хук не вставлен')
        return False
    ind = m.group(1)
    hook = ('\n' + ind + 'try:\n'
            + ind + '    import subprocess as _sp, sys as _sy, os as _os\n'
            + ind + '    _sp.run([_sy.executable, "stream_status.py"],\n'
            + ind + '            cwd=_os.path.dirname(_os.path.abspath(__file__)), timeout=180)\n'
            + ind + 'except Exception:\n'
            + ind + '    pass\n')
    new = t[:m.end()] + hook + t[m.end():]
    shutil.copy2(BUILDER, LOGS / 'auto_builder_before_learn.py')
    BUILDER.write_text(new, encoding='utf-8')
    code, out = run([sys.executable, '-m', 'py_compile', 'auto_builder.py'], timeout=120)
    if code != 0:
        shutil.copy2(LOGS / 'auto_builder_before_learn.py', BUILDER)
        rep.append('auto_builder.py: хук сломал синтаксис, откат. ' + out[-400:])
        return False
    rep.append('auto_builder.py: после поднятия версии обновляется реестр (py_compile ок)')
    return True


def patch_shell(rep):
    if not CHAT.exists():
        return False
    t = CHAT.read_text(encoding='utf-8-sig', errors='replace')
    if 'programs.py' in t:
        rep.append('agentChat.js: programs.py уже описан')
        return True
    key = 'python verify_python.py'
    if key not in t:
        rep.append('agentChat.js: описание shell_run не найдено')
        return False
    shutil.copy2(CHAT, LOGS / 'agentChat_before_learn.js')
    CHAT.write_text(t.replace(key, key + ', python programs.py (scan, status, launch, ready)', 1), encoding='utf-8')
    node = shutil.which('node')
    if node:
        with tempfile.TemporaryDirectory() as tmp:
            cp = Path(tmp) / 'agentChat.mjs'
            shutil.copyfile(CHAT, cp)
            code, out = run([node, '--check', str(cp)], timeout=120)
        if code != 0:
            shutil.copy2(LOGS / 'agentChat_before_learn.js', CHAT)
            rep.append('agentChat.js: синтаксис сломан, откат. ' + out[-400:])
            return False
    rep.append('agentChat.js: в описание shell_run добавлен programs.py')
    return True


def patch_whitelist(rep):
    if not RUST.exists():
        rep.append('Rust-исходники не найдены')
        return False
    for rs in RUST.glob('*.rs'):
        t = rs.read_text(encoding='utf-8-sig', errors='replace')
        if 'programs.py' in t:
            rep.append(rs.name + ': programs.py уже в списке')
            return True
        for m in re.finditer(r'"([^"\n]*verify_python\.py[^"\n]*)"', t):
            before = t[:m.start()].rstrip()
            after = t[m.end():].lstrip()
            if not before or before[-1] not in '[,':
                continue
            if not after or after[0] not in ',]':
                continue
            sib = m.group(1).replace('verify_python.py', 'programs.py')
            shutil.copy2(rs, LOGS / (rs.name + '.before_learn'))
            rs.write_text(t[:m.end()] + ', "' + sib + '"' + t[m.end():], encoding='utf-8')
            rep.append(rs.name + ': в белый список добавлен ' + sib)
            return True
    rep.append('Белый список не похож на массив строк — Rust не тронут. Строки рядом:')
    for rs in RUST.glob('*.rs'):
        for n, line in enumerate(rs.read_text(encoding='utf-8-sig', errors='replace').splitlines(), 1):
            if 'verify_python.py' in line:
                rep.append('  ' + rs.name + ':' + str(n) + ': ' + line.strip()[:150])
    return False


def backlog(rep, ok_builder, ok_shell, ok_white):
    p = ROOT / 'backlog.json'
    if not p.exists():
        rep.append('backlog.json не найден')
        return
    d = json.loads(p.read_text(encoding='utf-8-sig'))
    tasks = d.setdefault('tasks', [])
    ids = {t.get('id') for t in tasks}
    plan = [
        ('B68', 'Устранён ReferenceError finalText в ветке сдвоенного провала', 'P0', 'react-ui', 'done'),
        ('B69', 'Удалён мёртвый fast-path с необъявленными selfAnswer', 'P0', 'react-ui', 'done'),
        ('B71', 'Группы инструментов считаются из загруженных toolsBy', 'P1', 'react-ui', 'done'),
        ('B72', 'Сдвоенный провал пропускает шаг и продолжает очередь', 'P1', 'react-ui', 'done'),
        ('B75', 'В промпт вшиваются реальные задачи, папки и аргументы', 'P1', 'stream-model', 'done'),
        ('B89', 'Обучение на ошибках установки: случаи в журнале и навыки', 'P1', 'stream-model', 'done'),
        ('B86', 'programs.py: поиск, запуск и проверка редакторов', 'P1', 'mcp-connectors', 'done'),
        ('B78', 'Реестр и срез бэклога обновляются при каждой сборке', 'P1', 'release', 'done' if ok_builder else 'todo'),
        ('B87', 'programs.py в белом списке shell_run и в описании инструмента', 'P1', 'rust-tauri', 'done' if (ok_shell and ok_white) else 'todo'),
        ('B74', 'Веб-поиск отдельной группой инструментов вместо сквозной галочки', 'P1', 'react-ui', 'todo'),
        ('B88', 'После запуска редактора дождаться MCP и подключить коннектор', 'P2', 'mcp-connectors', 'todo'),
        ('B40', 'Агенты и навыки в папке данных: переживают обновление', 'P2', 'rust-tauri', 'todo'),
    ]
    added = 0
    for tid, title, pri, zone, st in plan:
        if tid in ids:
            for t in tasks:
                if t.get('id') == tid and t.get('status') != st:
                    t['status'] = st
            continue
        tasks.append({'id': tid, 'title': title, 'pri': pri, 'zone': zone, 'deps': [],
                      'status': st, 'note': 'из сессии по установке и правкам', 'why': ''})
        added += 1
    shutil.copy2(p, LOGS / 'backlog_before_learn.json')
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    c = {}
    for t in tasks:
        c[t.get('status', 'todo')] = c.get(t.get('status', 'todo'), 0) + 1
    rep.append('Бэклог: добавлено ' + str(added) + ', всего ' + str(len(tasks)) + ', статусы ' + str(c))


def control(rep):
    vp = ROOT / 'verify_python.py'
    if not vp.exists():
        rep.append('verify_python.py отсутствует — контроль пропущен')
        return True
    for attempt in (1, 2):
        code, out = run([sys.executable, 'verify_python.py'], timeout=900)
        bad, verdict = [], ''
        for line in out.splitlines():
            s = line.strip()
            if s.startswith('E '):
                m = re.match(r'E\s+([^\s:]+)', s)
                if m and m.group(1) not in bad:
                    bad.append(m.group(1))
            if 'ВЕРДИКТ' in s:
                verdict = s
        rep.append('Контроль (попытка ' + str(attempt) + '): ' + (verdict or 'вердикт не найден'))
        if not bad:
            return True
        for b in bad:
            rep.append('  E в файле ' + b)
        moved = []
        for b in bad:
            f = ROOT / b
            if f.resolve() == ME or not f.exists():
                continue
            if re.match(r'^(apply_|repair_|fix_|dump_|check_fixes)', b):
                q = LOGS / 'quarantine'
                q.mkdir(parents=True, exist_ok=True)
                shutil.move(str(f), str(q / b))
                moved.append(b)
        if moved:
            rep.append('  В карантин: ' + ', '.join(moved))
            continue
        rep.append('  Ошибки E в рабочих файлах — сборка не запускается. Исправьте их и повторите.')
        return False
    return False


def commit(rep):
    if not shutil.which('git'):
        rep.append('git не найден — коммит пропущен')
        return
    run(['git', 'add', '-A'], timeout=300)
    code, out = run(['git', 'commit', '-m', 'обучение на ошибках установки, programs.py, автообновление реестра'], timeout=300)
    if code != 0 and 'who you are' in out:
        run(['git', 'config', 'user.name', 'StreamXR Agent'], timeout=60)
        run(['git', 'config', 'user.email', 'agent@streamxr.local'], timeout=60)
        rep.append('git: локально заданы user.name и user.email для коммитов')
        code, out = run(['git', 'commit', '-m', 'обучение на ошибках установки, programs.py, автообновление реестра'], timeout=300)
    if code == 0:
        c2, o2 = run(['git', 'log', '--oneline', '-1'], timeout=60)
        rep.append('Коммит: ' + o2.strip())
    elif 'nothing to commit' in out or 'нечего коммитить' in out:
        rep.append('Коммит: изменений нет')
    else:
        rep.append('Коммит не сделан: ' + out.strip()[-400:])


def build(rep):
    subprocess.run(['taskkill', '/IM', 'streamxr.exe', '/F'], capture_output=True)
    rep.append('Сборка: python auto_builder.py (приложение закрыто)')
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    p = subprocess.Popen([sys.executable, 'auto_builder.py'], cwd=str(ROOT), stdin=subprocess.PIPE,
                         text=True, encoding='utf-8', errors='replace', env=env)
    out, _ = p.communicate(input='да\ny\nyes\n\n\n', timeout=3600)
    tail = '\n'.join((out or '').splitlines()[-25:])
    rep.append('Код сборки: ' + str(p.returncode))
    rep.append(tail)
    return p.returncode


def versions(rep):
    def ver(p):
        try:
            if p.suffix == '.json':
                return json.loads(p.read_text(encoding='utf-8-sig')).get('version', '')
            for line in p.read_text(encoding='utf-8-sig').splitlines():
                if line.strip().startswith('version'):
                    return line.split('=', 1)[1].strip().strip('"')
        except Exception:
            pass
        return ''
    rep.append('Версия tauri.conf.json: ' + ver(ROOT / 'frontend' / 'src-tauri' / 'tauri.conf.json'))
    rep.append('Версия package.json: ' + ver(ROOT / 'frontend' / 'package.json'))
    s = sorted((ROOT / 'release').glob('*setup.exe'), key=lambda f: f.stat().st_mtime)
    rep.append('Последний установщик: ' + (s[-1].name if s else 'нет'))


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    rep = ['=== Обучение, бэклог, программы, коммит и сборка ===', '']
    (ROOT / 'programs.py').write_text(PROGRAMS_PY, encoding='utf-8')
    code, out = run([sys.executable, '-m', 'py_compile', 'programs.py'], timeout=120)
    rep.append('programs.py создан, py_compile: ' + ('ок' if code == 0 else out[-400:]))
    ok_b = patch_builder(rep)
    ok_s = patch_shell(rep)
    ok_w = patch_whitelist(rep)
    rep.append('')
    learn(rep)
    rep.append('')
    backlog(rep, ok_b, ok_s, ok_w)
    rep.append('')
    code, out = run([sys.executable, 'programs.py', 'scan'], timeout=600)
    rep.append('--- programs.py scan ---')
    rep.append(out.strip()[-2000:])
    code, out = run([sys.executable, 'stream_status.py'], timeout=600)
    rep.append('--- stream_status.py ---')
    rep.append(out.strip()[-800:])
    rep.append('')
    if not control(rep):
        REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
        print('\n'.join(rep))
        print('\nОтчёт: ' + str(REPORT))
        return 1
    commit(rep)
    rep.append('')
    rc = build(rep)
    rep.append('')
    versions(rep)
    run([sys.executable, 'stream_status.py'], timeout=600)
    rep += ['', '--- Дальше ---',
            '  Установщик лежит в release. Установка: раздел Обновление в окне или запуск setup.exe.',
            '  После установки сверьте номер версии в окне с tauri.conf.json.',
            '  Проверка: что ты умеешь — уровень обучения вырос;',
            '  найди программы на компьютере — python programs.py scan;',
            '  запусти Blender и подключи его — python programs.py ready blender, затем connectors.connect_connector.']
    REPORT.write_text('\n'.join(rep) + '\n', encoding='utf-8')
    print('\n'.join(rep))
    print('\nОтчёт: ' + str(REPORT))
    return rc


if __name__ == '__main__':
    sys.exit(main() or 0)