# -*- coding: utf-8 -*-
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
