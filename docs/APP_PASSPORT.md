# Паспорт приложения StreamXR

Сформирован автоматически: 2026-11-20 13:33. Обновляется командой `python stream_self.py passport`.

## 1. Что это

Настольное ИИ-приложение: чат с облачными моделями (GigaChat, RouterAPI), локальный слой СТРИМ (опыт, подбор ролей), инструменты работы с файлами и подключение программ (Unreal Engine, Blender, Figma, PowerPoint) через MCP.

Версия: **0.1.140**
Идентификатор: `com.streamxr.desktop`

Где хранится версия:

- `frontend/package.json` = 0.1.140
- `frontend/src-tauri/Cargo.toml` = 0.1.140
- `frontend/src-tauri/tauri.conf.json` = 0.1.140

Версии Python-пакетов (отдельная нумерация): `streamxr/__init__.py` 0.1.0

## 2. Состав и размер

| Тип | Файлов | Строк |
|---|---|---|
| .css | 3 | 2069 |
| .html | 5 | 979 |
| .js | 15 | 3513 |
| .json | 22 | 15931 |
| .jsx | 20 | 4096 |
| .md | 132 | 37645 |
| .ps1 | 4 | 268 |
| .py | 101 | 15658 |
| .rs | 11 | 3973 |
| .toml | 1 | 25 |
| .txt | 10 | 879 |

Папки верхнего уровня: `_snapshot`, `agents`, `assets`, `concepts`, `docs`, `figma-bridge`, `frontend`, `knowledge`, `legacy`, `reports`, `scripts`, `skills`, `streamxr`, `tests`, `tools`, `view`

## 3. Компоненты

- `frontend/src`: 53 внутренних связей
- `legacy`: 6 внутренних связей
- `streamxr`: 20 внутренних связей
- `tests`: 13 внутренних связей

### Команды Tauri (Rust), доступные интерфейсу

- `agent_stats` (frontend/src-tauri/src/lib.rs)
- `app_version` (frontend/src-tauri/src/lib.rs)
- `check_update` (frontend/src-tauri/src/lib.rs)
- `clear_credentials` (frontend/src-tauri/src/lib.rs)
- `clear_router_key` (frontend/src-tauri/src/lib.rs)
- `connection_status` (frontend/src-tauri/src/lib.rs)
- `diagnose` (frontend/src-tauri/src/lib.rs)
- `figma_bridge_start` (frontend/src-tauri/src/figma_bridge.rs)
- `figma_bridge_status` (frontend/src-tauri/src/figma_bridge.rs)
- `figma_call` (frontend/src-tauri/src/figma_bridge.rs)
- `figma_tools` (frontend/src-tauri/src/figma_bridge.rs)
- `fs_call` (frontend/src-tauri/src/files.rs)
- `fs_root_add` (frontend/src-tauri/src/files.rs)
- `fs_root_remove` (frontend/src-tauri/src/files.rs) - из интерфейса не вызывается
- `fs_root_set_write` (frontend/src-tauri/src/files.rs)
- `fs_roots_get` (frontend/src-tauri/src/files.rs)
- `fs_tools` (frontend/src-tauri/src/files.rs)
- `gigachat_chat` (frontend/src-tauri/src/lib.rs) - из интерфейса не вызывается
- `journal_append` (frontend/src-tauri/src/lib.rs)
- `journal_info` (frontend/src-tauri/src/lib.rs)
- `journal_level` (frontend/src-tauri/src/lib.rs)
- `journal_read` (frontend/src-tauri/src/lib.rs)
- `local_chat` (frontend/src-tauri/src/local.rs)
- `local_embed` (frontend/src-tauri/src/local.rs)
- `local_status` (frontend/src-tauri/src/local.rs)
- `mcp_call` (frontend/src-tauri/src/mcp.rs)
- `mcp_connect` (frontend/src-tauri/src/mcp.rs)
- `mcp_disconnect` (frontend/src-tauri/src/mcp.rs)
- `mcp_status` (frontend/src-tauri/src/mcp.rs)
- `mcp_tools` (frontend/src-tauri/src/mcp.rs)
- `ollama_chat` (frontend/src-tauri/src/local.rs) - из интерфейса не вызывается
- `release_note` (frontend/src-tauri/src/lib.rs)
- `router_chat` (frontend/src-tauri/src/lib.rs) - из интерфейса не вызывается
- `router_models` (frontend/src-tauri/src/lib.rs)
- `router_status` (frontend/src-tauri/src/lib.rs)
- `run_installer` (frontend/src-tauri/src/lib.rs)
- `save_credentials` (frontend/src-tauri/src/lib.rs)
- `save_router_key` (frontend/src-tauri/src/lib.rs)
- `screen_capture` (frontend/src-tauri/src/screen.rs)
- `screen_list` (frontend/src-tauri/src/screen.rs)
- `screen_selfcheck` (frontend/src-tauri/src/screen.rs)
- `shell_run` (frontend/src-tauri/src/lib.rs)
- `sx_agent_import` (frontend/src-tauri/src/stream_core.rs)
- `sx_agent_remove` (frontend/src-tauri/src/stream_core.rs)
- `sx_agent_save` (frontend/src-tauri/src/stream_core.rs)
- `sx_agent_toggle` (frontend/src-tauri/src/stream_core.rs)
- `sx_agents` (frontend/src-tauri/src/stream_core.rs)
- `sx_agents_reset` (frontend/src-tauri/src/stream_core.rs)
- `sx_core_info` (frontend/src-tauri/src/stream_core.rs)
- `sx_decision_log` (frontend/src-tauri/src/stream_core.rs)
- `sx_decisions` (frontend/src-tauri/src/stream_core.rs)
- `sx_model_save` (frontend/src-tauri/src/stream_core.rs)
- `sx_models` (frontend/src-tauri/src/stream_core.rs)
- `sx_ollama_chat` (frontend/src-tauri/src/lib.rs) - из интерфейса не вызывается
- `sx_ollama_delete` (frontend/src-tauri/src/lib.rs)
- `sx_ollama_list` (frontend/src-tauri/src/lib.rs)
- `sx_ollama_load` (frontend/src-tauri/src/lib.rs)
- `sx_ollama_probe` (frontend/src-tauri/src/lib.rs)
- `sx_ollama_pull` (frontend/src-tauri/src/lib.rs)
- `sx_ollama_pull_cancel` (frontend/src-tauri/src/lib.rs)
- `sx_ollama_pull_status` (frontend/src-tauri/src/lib.rs)
- `sx_ollama_show` (frontend/src-tauri/src/lib.rs)
- `sx_ollama_tags` (frontend/src-tauri/src/lib.rs)
- `sx_skill_get` (frontend/src-tauri/src/stream_core.rs)
- `sx_skill_remove` (frontend/src-tauri/src/stream_core.rs)
- `sx_skill_save` (frontend/src-tauri/src/stream_core.rs)
- `sx_skills` (frontend/src-tauri/src/stream_core.rs)
- `sxl_gpu_now` (frontend/src-tauri/src/sx_system.rs)
- `sxl_ollama` (frontend/src-tauri/src/sx_system.rs)
- `sxl_pull` (frontend/src-tauri/src/sx_system.rs)
- `sxl_sysinfo` (frontend/src-tauri/src/sx_system.rs)
- `sxl_web_get` (frontend/src-tauri/src/sx_system.rs)
- `web_search` (frontend/src-tauri/src/lib.rs)
- `xr_concepts_list` (frontend/src-tauri/src/ollama_tools.rs)
- `xr_ollama_pull` (frontend/src-tauri/src/ollama_tools.rs)
- `xr_view_latest` (frontend/src-tauri/src/ollama_tools.rs)
- `xr_view_read` (frontend/src-tauri/src/ollama_tools.rs)

## 4. Агенты, модели, коннекторы

Агенты (инструкции ролей):

- `agents/architect.md`: Роль: architect
- `agents/backlog.md`: Агент backlog: бэклог, приоритеты, точка продолжения
- `agents/blender.md`: Роль: blender
- `agents/builder.md`: Роль: builder
- `agents/coder.md`: Роль: coder
- `agents/data-modeler.md`: Роль: data-modeler
- `agents/figma.md`: Роль: figma
- `agents/impulsedigitaltwin.md`: Роль: impulsedigitaltwin
- `agents/knowledge-curator.md`: Роль: knowledge-curator
- `agents/mcp-connectors.md`: Роль mcp-connectors
- `agents/mistakes.md`: Агент mistakes: память об ошибках
- `agents/mnemo-builder.md`: Роль: mnemo-builder
- `agents/motion-designer.md`: Роль: motion-designer
- `agents/office.md`: Роль: office
- `agents/orchestrator.md`: Роль: orchestrator
- `agents/PRINCIPLES.md`: Общие правила ролей
- `agents/providers.md`: Роль providers
- `agents/qa-verifier.md`: Роль: qa-verifier
- `agents/react-ui.md`: Роль react-ui
- `agents/release.md`: Агент release: версия, сборка, установка
- `agents/repo-hygiene.md`: Агент repo-hygiene: чистота репозитория
- `agents/reviewer.md`: Роль: reviewer (контролёр перед установкой)
- `agents/roy-architect.md`: Реплика роя: architect
- `agents/roy-backlog.md`: Реплика роя: backlog
- `agents/roy-blender.md`: Реплика роя: blender
- `agents/roy-builder.md`: Реплика роя: builder
- `agents/roy-coder.md`: Реплика роя: coder
- `agents/roy-figma.md`: Реплика роя: figma
- `agents/roy-mcp-connectors.md`: Реплика роя: mcp-connectors
- `agents/roy-office.md`: Реплика роя: office
- `agents/roy-providers.md`: Реплика роя: providers
- `agents/roy-react-ui.md`: Реплика роя: react-ui
- `agents/roy-release.md`: Реплика роя: release
- `agents/roy-reviewer.md`: Реплика роя: reviewer
- `agents/roy-rust-tauri.md`: Реплика роя: rust-tauri
- `agents/roy-stream-model.md`: Реплика роя: stream-model
- `agents/roy-unreal.md`: Реплика роя: unreal
- `agents/roy-ux-ui.md`: Реплика роя: ux-ui
- `agents/roy-verifier.md`: Реплика роя: verifier
- `agents/roy.md`: Роль: roy (рой, в основе ИИ-муха)
- `agents/rust-tauri.md`: Роль rust-tauri
- `agents/scene-optimizer.md`: Роль: scene-optimizer
- `agents/stream-model.md`: Агент stream-model: модель СТРИМ, опыт, навыки
- `agents/stream-ops.md`: Роль stream-ops
- `agents/task-tracker.md`: Роль: task-tracker
- `agents/ue-blueprint-engineer.md`: Роль: ue-blueprint-engineer
- `agents/ue-scene-builder.md`: Роль: ue-scene-builder
- `agents/ue-ui-builder.md`: Роль: ue-ui-builder
- `agents/ui-architect.md`: Роль: ui-architect
- `agents/uikit-dev.md`: Роль: uikit-dev
- `agents/unreal.md`: Агент unreal: Unreal Engine 5.8 через MCP
- `agents/ux-ui.md`: Роль: ux-ui
- `agents/verifier.md`: Агент verifier: проверяющий перед установкой
- `legacy/stream/agents/data-modeler.md`: ---
- `legacy/stream/agents/knowledge-curator.md`: ---
- `legacy/stream/agents/mnemo-builder.md`: ---
- `legacy/stream/agents/motion-designer.md`: ---
- `legacy/stream/agents/orchestrator.md`: ---
- `legacy/stream/agents/presentation-designer.md`: ---
- `legacy/stream/agents/qa-verifier.md`: ---
- `legacy/stream/agents/scene-optimizer.md`: ---
- `legacy/stream/agents/task-tracker.md`: ---
- `legacy/stream/agents/ue-blueprint-engineer.md`: ---
- `legacy/stream/agents/ue-scene-builder.md`: ---
- `legacy/stream/agents/ue-ui-builder.md`: ---
- `legacy/stream/agents/ui-architect.md`: ---

Упоминания по файлам (где живут модели и коннекторы):

- **bge-m3**: 22 файл(ов), например `apply_dock_fix.py`
- **blender**: 27 файл(ов), например `apply_dock_fix.py`
- **figma**: 35 файл(ов), например `apply_dock_fix.py`
- **gigachat**: 28 файл(ов), например `apply_selfknowledge_v3.py`
- **keyring**: 7 файл(ов), например `apply_state_summary.py`
- **mcp**: 34 файл(ов), например `apply_dock_fix.py`
- **ollama**: 58 файл(ов), например `apply_dock_fix.py`
- **powerpoint**: 16 файл(ов), например `auto_builder.py`
- **qwen**: 25 файл(ов), например `apply_dock_fix.py`
- **routerapi**: 11 файл(ов), например `auto_builder.py`
- **sqlite**: 5 файл(ов), например `auto_builder.py`
- **unreal**: 24 файл(ов), например `apply_dock_fix.py`

## 5. Зависимости

### npm

- @tauri-apps/api ^2.12.4
- @tauri-apps/cli ^2.12.4
- @types/react ^19.3.0
- @types/react-dom ^19.3.0
- @vitejs/plugin-react ^6.2.1
- react ^19.3.1
- react-dom ^19.3.1
- vite ^8.3.6

### Rust (Cargo)

- base64 = "0.22"
- image = "0.24"
- keyring = { version = "3", features = ["windows-native"] }
- regex = "1"
- reqwest = { version = "0.12", features = ["json"] }
- screenshots = "0.8"
- serde = { version = "1", features = ["derive"] }
- serde_json = "1"
- tauri = { version = "2", features = [] }
- tokio = { version = "1", features = ["process", "io-util", "sync", "
- urlencoding = "2"
- uuid = { version = "1", features = ["v4"] }

### Python

Внешние модули, которые импортирует код: chat_catalog, chat_nlu, core, keyring, metrics, ollama_guard, pc_profile, plan, requests, router, stream_paths, tasks, tools_inventory, update_sign, users, websearch, workspace_sync

`requirements-dev.txt`: -r requirements.txt, pyinstaller>=6.6, pytest>=8.0
`requirements.txt`: PySide6>=6.7, requests>=2.31, keyring>=24.0

## 6. Как это работает

1. Окно (React) принимает запрос; слой СТРИМ (`streamLayer.js`, `local.rs`) подмешивает похожие прошлые случаи и роль агента.
2. Запрос уходит выбранной облачной модели через команды Tauri (`gigachat_chat`, `router_chat`). Ключи хранятся в хранилище Windows.
3. Модель просит инструменты блоком `tool`; приложение выполняет их (файлы - `files.rs`, программы - `mcp.rs`) с подтверждением пользователя.
4. Каждый обмен пишется в журнал; оценки 👍/👎 учатся как опыт.

## 7. Как ставить, разрабатывать, проверять

- Скрипт `frontend: test`: `echo "Error: no test specified" && exit 1`
- Скрипт `frontend: dev`: `vite`
- Скрипт `frontend: build`: `vite build`
- Скрипт `frontend: preview`: `vite preview`
- Скрипт `frontend: tauri`: `tauri`
- Сборка и установщик: `python auto_builder.py` (поднимает версию, собирает, кладёт установщик в `release`).
- Проверка Python: `python verify_python.py`, `python check_project.py`.
- Самодиагностика: `python stream_self.py all`; отчёт - `docs/SELF_REPORT.md`.
- Перед правками: `AGENT_RULES.md`; после правок: `stream_self.py doctor`, затем сборка.
- Установка на диск C: запустить установщик из `release`; после установки `python stream_self.py install-check`.

## 8. Инструменты проекта (корень)

`_add_tasks.py`, `add_newline.py`, `add_newline_script.py`, `agent_log.py`, `agent_pack.py`, `ai_harness.py`, `apply_dock_fix.py`, `apply_screen_connector.py`, `apply_screen_connector_v2.py`, `apply_screen_connector_v3.py`, `apply_selfknowledge.py`, `apply_selfknowledge_v3.py`, `apply_state_summary.py`, `auto_builder.py`, `backlog.py`, `check_project.py`, `collect_focus.py`, `collect_snapshot.py`, `ctx_to_utf8.py`, `dev_release.py`, `finish_session.py`, `fix_appjsx_regex.py`, `fix_appjsx_syntax.py`, `fix_auto_model_tdz.py`, `fix_cargo_deps.py`, `fix_dangling_simple.py`, `fix_dangling_useeffect.py`, `fix_dangling_v3.py`, `fix_reasoning_v2.py`, `fix_reasoning_v3.py`, `fix_reasoning_v4.py`, `fix_shell_allow.py`, `fix_stream_reasoning.py`, `fix_tdz_exact.py`, `fix_tdz_final.py`, `fix_tdz_remove_office.py`, `fix_tdz_robust.py`, `logger.py`, `mistakes.py`, `model_loader.py`, `normalize_files.py`, `programs.py`, `release_pipeline.py`, `render_preview.py`, `repo_hygiene.py`, `run_fresh_and_stamp.py`, `setup_autonomy.py`, `setup_test_profile.py`, `show_concept.py`, `show_problem.py`, `skin_v3_fixed.py`, `stream_self.py`, `stream_selfknowledge.py`, `stream_status.py`, `strip_bom_and_build.py`, `style_audit.py`, `verify_python.py`
