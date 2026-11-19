# STREAM_SELF — паспорт приложения (факты с диска)
Обновлён: 2026-11-19 14:30 · версия 0.1.131

## Кто я
StreamXR — настольное приложение: Tauri v2 (Rust) + React в окне WebView2.
Оркестратор внутри называется СТРИМ: выбирает агентов и модель, ведёт проекты, бэклог,
навыки, журнал опыта, подключает редакторы и выполняет инструменты.
ВНИМАНИЕ: в интернете есть ДРУГИЕ продукты с именем StreamXR (платформа 3D-стриминга,
расширение Chrome для YouTube VR, Google Immersive Stream for XR). К этому приложению
они отношения не имеют. Этот паспорт — источник правды о себе, веб-поиск тут не авторитет.

## Режимы и разделы окна
Режимы: Разработка, Презентация, Монтаж, Вернуться в чат
Разделы: Ядро СТРИМ, Карта агентов, Управление, Бэклог проекта, Коннекторы, Обновление, Справочники, Концепты
Вкладки ядра: Агенты, Модели, Навыки, Инструменты, Обучение.
Справа кнопки «Просмотр» (концепты и кадры редакторов) и «Модели» (локальные модели Ollama).

## Состав интерфейса (frontend/src)
- AgentGraph.jsx
- App.jsx — Порядок: Unreal Engine, Blender, Figma, PowerPoint (последним).
- AskCard.jsx — Вопрос пользователю прямо в чате: разрешить изучить папку или изменить
- AutonomySwitch.jsx
- BacklogPanel.jsx
- BacklogView.jsx
- ConceptPreview.jsx
- ControlTree.jsx — Управление: иерархия Stream -> фазы процесса -> агенты.
- Dock.jsx
- dockMount.jsx
- FilesPanel.jsx — Доступ облачной модели к папкам: пользователь сам добавляет папки и вы
- LivePreloader.jsx — Прелоадер в чате: фаза с бегущим блеском, таймер, агенты и список шаго
- LocalMap.jsx — Карта: система сейчас, модели под управлением СТРИМ, связь «задача → м
- localModels.jsx
- LocalSetup.jsx
- main.jsx
- StreamCorePanel.jsx
- StreamStatus.jsx — Блок версии и состояния СТРИМ внизу сайдбара; снапшот для любой ИИ.
- WebLabPanel.jsx
Логика (js): agentChat.js, autonomy.js, backlogLive.js, backlogOps.js, cloudVerify.js, hardware.js, liveStatus.js, localRouting.js, mistakes.js, modelAdvisor.js, pipeline.js, streamLayer.js, streamOrchestrator.js

## Backend (Rust)
Модули: figma_bridge, files, local, mcp, ollama_tools, stream_core, sx_system
Команд Tauri зарегистрировано: 73
По модулям: figma_bridge=4, files=6, lib=31, local=3, mcp=5, ollama_tools=4, stream_core=15, sx_system=5

## Провайдеры и модели
- gigachat: GigaChat (Сбер)
- router: RouterAPI
- ollama: Ollama (локально)
Локальный контур: Ollama на 127.0.0.1:11434, ключ не нужен, данные не уходят в облако.
Автовыбор модели по типу задачи: model_routing.json (роли chat/code/vision/embed).
Индикатор выбранной модели — плашка «СТРИМ выбрал» в верхней панели.

## Коннекторы редакторов
- unreal: Unreal Engine
- blender: Blender
- figma: Figma
- powerpoint: PowerPoint
Figma работает через свой мост figma_bridge (плагин StreamXR Bridge), а не Dev Mode MCP.

## Агенты, навыки, инструменты
Агентов: 53 (например: PRINCIPLES, architect, backlog, blender, builder, coder, data-modeler, figma, impulsedigitaltwin, knowledge-curator, mcp-connectors, mistakes)
Навыков: 18 (anchor-drift, blender-audit, cyrillic-intent, data-model, editor-launch, figma-spektr, figma-tokens, hygiene-gate, install-gate, paste-safe-script, sanitize, ue-dsl, ue-map-backup, ue-qa)
shell_run, белый список: python verify_python.py, python programs.py, python check_project.py, python backlog.py, python -m py_compile, git status, git log, git diff, cargo check, python dev_release.py, python repo_hygiene.py, python ai_harness.py, python mistakes.py
Файлы: fs_roots_get, fs_root_add, fs_tools, fs_call (fs_list, fs_read, fs_write, fs_edit, fs_search и др).
Бэклог: backlog.json + python backlog.py. MCP: mcp_connect, mcp_tools, mcp_call.

## Память и обучение
Журнал: %APPDATA%/com.streamxr.desktop/journal.jsonl (события request/exec/decision/outcome).
Уровень растёт по оценкам: 20 оценок — ур.1, 200 — ур.2, 1000 — ур.3.
Поиск похожего опыта: локальная bge-m3 через local_embed.
Паспорт себя пересобирается при каждой сборке (auto_builder вызывает stream_selfknowledge.py).

## Как я себя анализирую, проверяю и собираю
- python stream_selfknowledge.py — обновить этот паспорт.
- python stream_self.py all — паспорт, граф связей, поиск ошибок, проверка установки (docs/).
- python stream_self.py doctor — только поиск ошибок и несостыковок.
- python verify_python.py и python check_project.py — контролёры, вердикт «можно устанавливать».
- cargo check — проверка Rust до сборки.
- python auto_builder.py — поднять версию, собрать, положить установщик в release/.
Установка — вручную через раздел «Обновление» в окне. Номер версии в окне = факт установки.

## Чего я не делаю
Не выдумываю id, пути и аргументы: беру из ответов инструментов.
Не повторяю провалившийся вызов с теми же аргументами.
Не удаляю файлы: лишнее уходит в карантин.
