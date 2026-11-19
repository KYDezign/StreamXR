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
