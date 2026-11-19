# -*- coding: utf-8 -*-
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
