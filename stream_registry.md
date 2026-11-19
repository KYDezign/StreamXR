# РЕЕСТР ЯДРА СТРИМ
Обновлён: 2026-11-19 15:22

## Версия
- package.json: 0.1.0
- tauri.conf.json: 0.1.134
- Cargo.toml: 0.1.134

## Состояние
- Последний запуск: 2026-11-19 15:20:00
- Статус: ОШИБКА: Команда завершилась с кодом 1: npm run build
- Этап: frontend (Vite)
- Установщик: D:\XR\StreamXR\release\StreamXR_0.1.99_x64-setup.exe

## Бэклог
- всего задач: 99, готово: 43, в работе: 11, всего: 44, заблокировано: 1
- B12 (P1) Правила записи в UE и обход блокировки экрана Windows
- B13 (P1) Отбор инструментов под лимит 7000 символов, расчёт максимума
- B14 (P1) Правила безопасности MCP и коннекторы для всех программ СТРИМ
- B15 (P1) Проверить цикл ответ-вызов-результат на списке акторов
- B19 (P2) Blender: uvx blender-mcp, проверить load_guard.py
- B21 (P3) PowerPoint, Word, Excel
- B22 (P2) Поиск в интернете через агента РОЙ: изучить и улучшить
- B23 (P2) Модель СТРИМ: перенос на Rust или Python-сервис рядом

## Агенты (53)
- architect
- backlog
- blender - Зона: Blender через MCP (uvx blender-mcp, аддон BlenderMCP). Читает PRINCIPLES.md и mcp-connectors.md.
- builder
- coder
- data-modeler
- figma - Зона: Figma через Dev Mode MCP (http://127.0.0.1:3845/mcp). Читает PRINCIPLES.md и mcp-connectors.md.
- impulsedigitaltwin
- knowledge-curator
- mcp-connectors - Зона: MCP-клиент и подключение программ.
- mistakes
- mnemo-builder
- motion-designer
- office - Зона: PowerPoint, Word, Excel через MCP. Читает PRINCIPLES.md и mcp-connectors.md.
- orchestrator
- PRINCIPLES - Роль — инструкция выбранной модели, а не самостоятельно запущенный процесс.
- providers - Зона: провайдеры API и системный промпт StreamXR.
- qa-verifier
- react-ui - Зона: React, стили и цикл агента StreamXR.
- release - Зона: `auto_builder.py`, `check_project.py`, `verify_python.py`, `BUILD_LOG.txt`, раздел «Обновление», `release/`.
- repo-hygiene
- reviewer
- roy-architect
- roy-backlog
- roy-blender
- roy-builder
- roy-coder
- roy-figma
- roy-mcp-connectors
- roy-office
- roy-providers
- roy-react-ui
- roy-release
- roy-reviewer
- roy-rust-tauri
- roy-stream-model
- roy-unreal
- roy-ux-ui
- roy-verifier
- roy
- rust-tauri - Зона: Rust/Tauri и системные инструменты StreamXR.
- scene-optimizer
- stream-model - Зона: журнал опыта (`journal_*` в Rust, подмешивание в промпт в `agentChat.js` и `pipeline.js`), навыки `skills/`, раздел «Модель СТРИМ». Наработки старой линии Python: `streamxr/memory`, `streamxr/runtime`, `streamxr/db.py`, `tests/`.
- stream-ops - Зона: управление самим СТРИМом - реестр ядра, версии, состояние, бэклог, инструменты.
- task-tracker
- ue-blueprint-engineer
- ue-scene-builder
- ue-ui-builder
- ui-architect
- uikit-dev
- unreal - Зона: работа с редактором UE через коннектор `unreal` (HTTP, `http://localhost:8000/mcp`, мастерские 8010 и выше). Файлы проекта Импульс только читать, пока пользователь не разрешил запись.
- ux-ui - Зона: компоненты, стили и юзабилити StreamXR. Читает PRINCIPLES.md. Работает в паре с react-ui (код и цикл агента).
- verifier - Роль: довести проект до зелёного вердикта. Судья не модель, а вывод скриптов verify_python.py и check_project.py.

## Навыки (18)
- anchor-drift · Когда применять: патч сообщает что якорь не найден или ломает файл.
- blender-audit
- cyrillic-intent · Когда применять: нужно распознать фразу пользователя на русском в JS.
- data-model
- editor-launch · Когда применять: задача требует Unreal, Blender, Figma или Office, а коннектор не отвечает.
- figma-spektr
- figma-tokens
- hygiene-gate
- install-gate · Когда применять: сборка или установка не проходит, контроль даёт ошибки E, версия растёт а окно старое.
- paste-safe-script · Когда применять: скрипт после копирования падает с IndentationError или SyntaxError на первой строке.
- sanitize
- ue-dsl
- ue-map-backup
- ue-qa
- ue-scene
- ui-kit
- unreal-spawn
- version-truth · Когда применять: непонятно, какая версия реально установлена.

## Модели
- локальные (7): hf.co/mradermacher/DeepSeek-V4-Pro-Qwen3.5-9B-UNCENSORED-heretic-GGUF:Q4_K_M, qwen3-vl:8b, bge-m3:latest, devstral-small-2:24b, stream-1:latest, tev1:4b-q4_K_M, qwen3.5:9b
- облачные (5): GigaChat-3-Ultra, GigaChat-2-Max, GigaChat-2-Pro, GigaChat-2, router

## Инструменты
- files (9): fs_roots, fs_list, fs_stat, fs_read, fs_search, fs_edit, fs_write, fs_mkdir, fs_delete
- shell: shell_run (белый список)
- web: web_search (отдельная группа, не сквозной поиск)
- backlog: python backlog.py
- MCP-наборы (подключаются в «Коннекторы»): unreal, blender, figma, powerpoint
- всего базовых инструментов: 12

## Что делать ИИ
- Прочитай этот реестр перед работой: это фактическое состояние, а не догадки.
- Управляй стримом инструментами: fs_read/fs_edit файлов ядра, shell_run проверок,
  backlog для задач, web_search только когда не хватает знаний реестра.
- Не заявляй о версиях и числе инструментов без чтения реестра.
