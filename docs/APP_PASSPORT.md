# Паспорт приложения StreamXR

Сформирован автоматически: 2026-12-04 13:24. Обновляется командой `python stream_self.py passport`.

## 1. Что это

Настольное ИИ-приложение: чат с облачными моделями (GigaChat, RouterAPI), локальный слой СТРИМ (опыт, подбор ролей), инструменты работы с файлами и подключение программ (Unreal Engine, Blender, Figma, PowerPoint) через MCP.

Версия: **0.18.2** (расходятся: 0.2.1, 0.3.61, 0.4.0, 0.5.0, 0.18.2)
Идентификатор: `com.streamxr.desktop`

Где хранится версия:

- `frontend/package.json` = 0.18.2
- `frontend/src-tauri/Cargo.toml` = 0.18.2
- `frontend/src-tauri/tauri.conf.json` = 0.18.2
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/source/frontend/package.json` = 0.4.0
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/source/frontend/src-tauri/Cargo.toml` = 0.4.0
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/source/frontend/src-tauri/tauri.conf.json` = 0.4.0
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/source/frontend/package.json` = 0.3.61
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/source/frontend/src-tauri/Cargo.toml` = 0.3.61
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/source/frontend/src-tauri/tauri.conf.json` = 0.3.61
- `work/mentor-smoke-152154/data/stream-core/knowledge/source/frontend/package.json` = 0.2.1
- `work/mentor-smoke-152154/data/stream-core/knowledge/source/frontend/src-tauri/Cargo.toml` = 0.2.1
- `work/mentor-smoke-152154/data/stream-core/knowledge/source/frontend/src-tauri/tauri.conf.json` = 0.2.1
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/package.json` = 0.5.0
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/Cargo.toml` = 0.5.0
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/tauri.conf.json` = 0.5.0

Версии Python-пакетов (отдельная нумерация): `streamxr/__init__.py` 0.1.0, `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/source/streamxr/__init__.py` 0.1.0, `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/source/streamxr/__init__.py` 0.1.0, `work/mentor-smoke-152154/data/stream-core/knowledge/source/streamxr/__init__.py` 0.1.0, `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/streamxr/__init__.py` 0.1.0

## 2. Состав и размер

| Тип | Файлов | Строк |
|---|---|---|
| .css | 14 | 7895 |
| .html | 15 | 3866 |
| .js | 95 | 35302 |
| .json | 753 | 1160104 |
| .jsx | 116 | 28322 |
| .md | 1568 | 107860 |
| .mjs | 26 | 2676 |
| .ps1 | 14 | 1108 |
| .py | 397 | 59848 |
| .rs | 64 | 30328 |
| .toml | 5 | 171 |
| .txt | 122 | 15854 |

Папки верхнего уровня: `_snapshot`, `agents`, `artifacts`, `assets`, `concepts`, `core-exchange`, `docs`, `figma-bridge`, `frontend`, `knowledge`, `legacy`, `patches`, `reports`, `scripts`, `skills`, `streamxr`, `tests`, `tools`, `work`

## 3. Компоненты

- `frontend/src`: 53 внутренних связей
- `legacy`: 6 внутренних связей
- `streamxr`: 20 внутренних связей
- `tests`: 13 внутренних связей
- `work`: 419 внутренних связей

### Команды Tauri (Rust), доступные интерфейсу

- `agent_stats` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `app_version` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `asis_atlas_previous` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/screen.rs)
- `asis_atlas_sheet` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/screen.rs)
- `asis_compare` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/screen.rs)
- `asis_prune` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/screen.rs)
- `asis_reference` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/screen.rs)
- `asis_window` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/screen.rs)
- `chad_chat` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs) - из интерфейса не вызывается
- `chad_models` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs) - из интерфейса не вызывается
- `chad_status` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs) - из интерфейса не вызывается
- `check_update` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `clear_chad_key` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs) - из интерфейса не вызывается
- `clear_credentials` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `clear_router_key` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `clear_yandex_key` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs) - из интерфейса не вызывается
- `connection_status` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `diagnose` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `figma_activate_plugin` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/figma_bridge.rs)
- `figma_bridge_start` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/figma_bridge.rs)
- `figma_bridge_status` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/figma_bridge.rs)
- `figma_call` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/figma_bridge.rs)
- `figma_open_desktop` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/figma_bridge.rs)
- `figma_tools` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/figma_bridge.rs)
- `fs_call` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/files.rs)
- `fs_root_add` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/files.rs)
- `fs_root_remove` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/files.rs) - из интерфейса не вызывается
- `fs_root_set_write` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/files.rs)
- `fs_roots_get` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/files.rs)
- `fs_tools` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/files.rs)
- `gigachat_chat` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `github_accounts` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `github_login` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `github_logout` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `installation_report` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `journal_append` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `journal_info` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `journal_level` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `journal_read` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `local_chat` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/local.rs)
- `local_embed` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/local.rs)
- `local_status` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/local.rs)
- `mcp_call` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/mcp.rs)
- `mcp_connect` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/mcp.rs)
- `mcp_disconnect` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/mcp.rs)
- `mcp_status` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/mcp.rs)
- `mcp_tools` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/mcp.rs)
- `ollama_chat` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/local.rs) - из интерфейса не вызывается
- `release_note` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `router_chat` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs) - из интерфейса не вызывается
- `router_models` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `router_status` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `run_installer` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `save_chad_key` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs) - из интерфейса не вызывается
- `save_credentials` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `save_router_key` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `save_yandex_key` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs) - из интерфейса не вызывается
- `screen_capture` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/screen.rs)
- `screen_list` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/screen.rs)
- `screen_selfcheck` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/screen.rs)
- `shell_run` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `sx_agent_import` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/stream_core.rs)
- `sx_agent_remove` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/stream_core.rs)
- `sx_agent_save` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/stream_core.rs)
- `sx_agent_toggle` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/stream_core.rs)
- `sx_agents` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/stream_core.rs)
- `sx_agents_reset` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/stream_core.rs)
- `sx_backlog_compare` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/core_store.rs)
- `sx_core_info` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/stream_core.rs)
- `sx_decision_log` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/stream_core.rs)
- `sx_decisions` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/stream_core.rs)
- `sx_execution_trace` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/core_store.rs)
- `sx_knowledge_export` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/core_store.rs)
- `sx_knowledge_import` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/core_store.rs)
- `sx_knowledge_info` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/core_store.rs)
- `sx_knowledge_list` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/core_store.rs)
- `sx_knowledge_read` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/core_store.rs)
- `sx_mcp_finish` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/core_store.rs)
- `sx_mcp_poll` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/core_store.rs)
- `sx_model_save` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/stream_core.rs)
- `sx_models` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/stream_core.rs)
- `sx_ollama_chat` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `sx_ollama_delete` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `sx_ollama_list` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `sx_ollama_load` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `sx_ollama_probe` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `sx_ollama_pull` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `sx_ollama_pull_cancel` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `sx_ollama_pull_status` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `sx_ollama_show` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `sx_ollama_tags` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `sx_project_read` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/core_store.rs)
- `sx_project_write` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/core_store.rs)
- `sx_skill_get` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/stream_core.rs)
- `sx_skill_remove` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/stream_core.rs)
- `sx_skill_save` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/stream_core.rs)
- `sx_skills` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/stream_core.rs)
- `sx_verify_restore` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/core_store.rs)
- `sxl_gpu_now` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/sx_system.rs)
- `sxl_ollama` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/sx_system.rs)
- `sxl_pull` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/sx_system.rs)
- `sxl_sysinfo` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/sx_system.rs)
- `sxl_web_get` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/sx_system.rs)
- `web_search` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `xr_concepts_list` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/ollama_tools.rs)
- `xr_ollama_pull` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/ollama_tools.rs)
- `xr_view_latest` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/ollama_tools.rs)
- `xr_view_read` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/ollama_tools.rs)
- `yandex_chat` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs) - из интерфейса не вызывается
- `yandex_folder` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs)
- `yandex_models` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs) - из интерфейса не вызывается
- `yandex_status` (work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend/src-tauri/src/lib.rs) - из интерфейса не вызывается

## 4. Агенты, модели, коннекторы

Агенты (инструкции ролей):

- `agents/architect.md`: Роль: architect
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
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/agents.md`: Роль: agents
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/architect.md`: Роль: architect
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/blender.md`: Роль: blender
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/builder.md`: Роль: builder
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/coder.md`: Роль: coder
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/data-modeler.md`: Роль: data-modeler
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/figma.md`: Роль: figma
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/impulsedigitaltwin.md`: Роль: impulsedigitaltwin
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/knowledge-curator.md`: Роль: knowledge-curator
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/mcp-connectors.md`: Роль mcp-connectors
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/mistakes.md`: Агент mistakes: память об ошибках
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/mnemo-builder.md`: Роль: mnemo-builder
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/motion-designer.md`: Роль: motion-designer
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/office.md`: Роль: office
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/orchestrator.md`: Роль: orchestrator
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/presentation-designer.md`: ---
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/PRINCIPLES.md`: Общие правила ролей
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/providers.md`: Роль providers
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/qa-verifier.md`: Роль: qa-verifier
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/react-ui.md`: Роль react-ui
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/README.md`: Реестр агентов
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/release.md`: Агент release: версия, сборка, установка
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/repo-hygiene.md`: Агент repo-hygiene: чистота репозитория
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/repo-warden.md`: repo-warden — Хранитель репозитория
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/reviewer.md`: Роль: reviewer (контролёр перед установкой)
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-architect.md`: Реплика роя: architect
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-backlog.md`: Реплика роя: backlog
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-blender.md`: Реплика роя: blender
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-builder.md`: Реплика роя: builder
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-coder.md`: Реплика роя: coder
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-figma.md`: Реплика роя: figma
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-mcp-connectors.md`: Реплика роя: mcp-connectors
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-office.md`: Реплика роя: office
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-providers.md`: Реплика роя: providers
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-react-ui.md`: Реплика роя: react-ui
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-release.md`: Реплика роя: release
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-reviewer.md`: Реплика роя: reviewer
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-rust-tauri.md`: Реплика роя: rust-tauri
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-stream-model.md`: Реплика роя: stream-model
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-unreal.md`: Реплика роя: unreal
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-ux-ui.md`: Реплика роя: ux-ui
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy-verifier.md`: Реплика роя: verifier
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/roy.md`: Роль: roy (рой, в основе ИИ-муха)
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/rust-tauri.md`: Роль rust-tauri
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/scene-optimizer.md`: Роль: scene-optimizer
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/stream-model.md`: Агент stream-model: модель СТРИМ, опыт, навыки
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/stream-ops.md`: Роль stream-ops
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/swarm.md`: swarm — Рой репозитория
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/task-tracker.md`: Роль: task-tracker
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/ue-blueprint-engineer.md`: Роль: ue-blueprint-engineer
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/ue-scene-builder.md`: Роль: ue-scene-builder
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/ue-ui-builder.md`: Роль: ue-ui-builder
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/ui-architect.md`: Роль: ui-architect
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/uikit-dev.md`: Роль: uikit-dev
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/unreal.md`: Агент unreal: Unreal Engine 5.8 через MCP
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/ux-ui.md`: Роль: ux-ui
- `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/agents/verifier.md`: Агент verifier: проверяющий перед установкой
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/agents.md`: Роль: agents
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/architect.md`: Роль: architect
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/blender.md`: Роль: blender
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/builder.md`: Роль: builder
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/coder.md`: Роль: coder
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/data-modeler.md`: Роль: data-modeler
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/figma.md`: Роль: figma
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/impulsedigitaltwin.md`: Роль: impulsedigitaltwin
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/knowledge-curator.md`: Роль: knowledge-curator
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/mcp-connectors.md`: Роль mcp-connectors
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/mistakes.md`: Агент mistakes: память об ошибках
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/mnemo-builder.md`: Роль: mnemo-builder
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/motion-designer.md`: Роль: motion-designer
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/office.md`: Роль: office
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/orchestrator.md`: Роль: orchestrator
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/presentation-designer.md`: ---
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/PRINCIPLES.md`: Общие правила ролей
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/providers.md`: Роль providers
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/qa-verifier.md`: Роль: qa-verifier
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/react-ui.md`: Роль react-ui
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/README.md`: Реестр агентов
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/release.md`: Агент release: версия, сборка, установка
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/repo-hygiene.md`: Агент repo-hygiene: чистота репозитория
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/repo-warden.md`: repo-warden — Хранитель репозитория
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/reviewer.md`: Роль: reviewer (контролёр перед установкой)
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-architect.md`: Реплика роя: architect
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-backlog.md`: Реплика роя: backlog
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-blender.md`: Реплика роя: blender
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-builder.md`: Реплика роя: builder
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-coder.md`: Реплика роя: coder
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-figma.md`: Реплика роя: figma
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-mcp-connectors.md`: Реплика роя: mcp-connectors
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-office.md`: Реплика роя: office
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-providers.md`: Реплика роя: providers
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-react-ui.md`: Реплика роя: react-ui
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-release.md`: Реплика роя: release
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-reviewer.md`: Реплика роя: reviewer
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-rust-tauri.md`: Реплика роя: rust-tauri
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-stream-model.md`: Реплика роя: stream-model
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-unreal.md`: Реплика роя: unreal
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-ux-ui.md`: Реплика роя: ux-ui
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy-verifier.md`: Реплика роя: verifier
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/roy.md`: Роль: roy (рой, в основе ИИ-муха)
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/rust-tauri.md`: Роль rust-tauri
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/scene-optimizer.md`: Роль: scene-optimizer
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/stream-model.md`: Агент stream-model: модель СТРИМ, опыт, навыки
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/stream-ops.md`: Роль stream-ops
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/swarm.md`: swarm — Рой репозитория
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/task-tracker.md`: Роль: task-tracker
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/ue-blueprint-engineer.md`: Роль: ue-blueprint-engineer
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/ue-scene-builder.md`: Роль: ue-scene-builder
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/ue-ui-builder.md`: Роль: ue-ui-builder
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/ui-architect.md`: Роль: ui-architect
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/uikit-dev.md`: Роль: uikit-dev
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/unreal.md`: Агент unreal: Unreal Engine 5.8 через MCP
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/ux-ui.md`: Роль: ux-ui
- `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/agents/verifier.md`: Агент verifier: проверяющий перед установкой
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/agents.md`: Роль: agents
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/architect.md`: Роль: architect
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/blender.md`: Роль: blender
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/builder.md`: Роль: builder
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/coder.md`: Роль: coder
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/data-modeler.md`: Роль: data-modeler
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/figma.md`: Роль: figma
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/impulsedigitaltwin.md`: Роль: impulsedigitaltwin
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/knowledge-curator.md`: Роль: knowledge-curator
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/mcp-connectors.md`: Роль mcp-connectors
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/mistakes.md`: Агент mistakes: память об ошибках
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/mnemo-builder.md`: Роль: mnemo-builder
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/motion-designer.md`: Роль: motion-designer
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/office.md`: Роль: office
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/orchestrator.md`: Роль: orchestrator
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/presentation-designer.md`: ---
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/PRINCIPLES.md`: Общие правила ролей
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/providers.md`: Роль providers
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/qa-verifier.md`: Роль: qa-verifier
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/react-ui.md`: Роль react-ui
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/README.md`: Реестр агентов
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/release.md`: Агент release: версия, сборка, установка
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/repo-hygiene.md`: Агент repo-hygiene: чистота репозитория
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/repo-warden.md`: repo-warden — Хранитель репозитория
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/reviewer.md`: Роль: reviewer (контролёр перед установкой)
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-architect.md`: Реплика роя: architect
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-backlog.md`: Реплика роя: backlog
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-blender.md`: Реплика роя: blender
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-builder.md`: Реплика роя: builder
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-coder.md`: Реплика роя: coder
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-figma.md`: Реплика роя: figma
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-mcp-connectors.md`: Реплика роя: mcp-connectors
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-office.md`: Реплика роя: office
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-providers.md`: Реплика роя: providers
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-react-ui.md`: Реплика роя: react-ui
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-release.md`: Реплика роя: release
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-reviewer.md`: Реплика роя: reviewer
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-rust-tauri.md`: Реплика роя: rust-tauri
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-stream-model.md`: Реплика роя: stream-model
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-unreal.md`: Реплика роя: unreal
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-ux-ui.md`: Реплика роя: ux-ui
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy-verifier.md`: Реплика роя: verifier
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/roy.md`: Роль: roy (рой, в основе ИИ-муха)
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/rust-tauri.md`: Роль rust-tauri
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/scene-optimizer.md`: Роль: scene-optimizer
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/stream-model.md`: Агент stream-model: модель СТРИМ, опыт, навыки
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/stream-ops.md`: Роль stream-ops
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/swarm.md`: swarm — Рой репозитория
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/task-tracker.md`: Роль: task-tracker
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/ue-blueprint-engineer.md`: Роль: ue-blueprint-engineer
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/ue-scene-builder.md`: Роль: ue-scene-builder
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/ue-ui-builder.md`: Роль: ue-ui-builder
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/ui-architect.md`: Роль: ui-architect
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/uikit-dev.md`: Роль: uikit-dev
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/unreal.md`: Агент unreal: Unreal Engine 5.8 через MCP
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/ux-ui.md`: Роль: ux-ui
- `work/mentor-smoke-152154/data/stream-core/knowledge/agents/verifier.md`: Агент verifier: проверяющий перед установкой
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/agents.md`: Роль: agents
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/architect.md`: Роль: architect
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/blender.md`: Роль: blender
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/builder.md`: Роль: builder
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/coder.md`: Роль: coder
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/data-modeler.md`: Роль: data-modeler
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/figma.md`: Роль: figma
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/impulsedigitaltwin.md`: Роль: impulsedigitaltwin
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/knowledge-curator.md`: Роль: knowledge-curator
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/mcp-connectors.md`: Роль mcp-connectors
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/mistakes.md`: Агент mistakes: память об ошибках
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/mnemo-builder.md`: Роль: mnemo-builder
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/motion-designer.md`: Роль: motion-designer
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/office.md`: Роль: office
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/orchestrator.md`: Роль: orchestrator
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/presentation-designer.md`: ---
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/PRINCIPLES.md`: Общие правила ролей
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/providers.md`: Роль providers
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/qa-verifier.md`: Роль: qa-verifier
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/react-ui.md`: Роль react-ui
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/README.md`: Реестр агентов
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/release.md`: Агент release: версия, сборка, установка
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/repo-hygiene.md`: Агент repo-hygiene: чистота репозитория
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/repo-warden.md`: repo-warden — Хранитель репозитория
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/reviewer.md`: Роль: reviewer (контролёр перед установкой)
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-architect.md`: Реплика роя: architect
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-backlog.md`: Реплика роя: backlog
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-blender.md`: Реплика роя: blender
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-builder.md`: Реплика роя: builder
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-coder.md`: Реплика роя: coder
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-figma.md`: Реплика роя: figma
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-mcp-connectors.md`: Реплика роя: mcp-connectors
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-office.md`: Реплика роя: office
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-providers.md`: Реплика роя: providers
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-react-ui.md`: Реплика роя: react-ui
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-release.md`: Реплика роя: release
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-reviewer.md`: Реплика роя: reviewer
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-rust-tauri.md`: Реплика роя: rust-tauri
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-stream-model.md`: Реплика роя: stream-model
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-unreal.md`: Реплика роя: unreal
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-ux-ui.md`: Реплика роя: ux-ui
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy-verifier.md`: Реплика роя: verifier
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/roy.md`: Роль: roy (рой, в основе ИИ-муха)
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/rust-tauri.md`: Роль rust-tauri
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/scene-optimizer.md`: Роль: scene-optimizer
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/stream-model.md`: Агент stream-model: модель СТРИМ, опыт, навыки
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/stream-ops.md`: Роль stream-ops
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/swarm.md`: swarm — Рой репозитория
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/task-tracker.md`: Роль: task-tracker
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/ue-blueprint-engineer.md`: Роль: ue-blueprint-engineer
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/ue-scene-builder.md`: Роль: ue-scene-builder
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/ue-ui-builder.md`: Роль: ue-ui-builder
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/ui-architect.md`: Роль: ui-architect
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/uikit-dev.md`: Роль: uikit-dev
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/unreal.md`: Агент unreal: Unreal Engine 5.8 через MCP
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/ux-ui.md`: Роль: ux-ui
- `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/agents/verifier.md`: Агент verifier: проверяющий перед установкой

Упоминания по файлам (где живут модели и коннекторы):

- **bge-m3**: 74 файл(ов), например `backlog.py`
- **blender**: 114 файл(ов), например `auto_builder.py`
- **figma**: 189 файл(ов), например `auto_builder.py`
- **gigachat**: 130 файл(ов), например `auto_builder.py`
- **keyring**: 32 файл(ов), например `auto_builder.py`
- **mcp**: 186 файл(ов), например `auto_builder.py`
- **ollama**: 181 файл(ов), например `auto_builder.py`
- **powerpoint**: 79 файл(ов), например `auto_builder.py`
- **qwen**: 97 файл(ов), например `backlog.py`
- **routerapi**: 59 файл(ов), например `auto_builder.py`
- **sqlite**: 24 файл(ов), например `auto_builder.py`
- **unreal**: 116 файл(ов), например `auto_builder.py`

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
- sha2 = "0.10"
- tauri = { version = "2", features = [] }
- tempfile = "3"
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
- Скрипт `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/source/frontend: test`: `echo "Error: no test specified" && exit 1`
- Скрипт `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/source/frontend: dev`: `vite`
- Скрипт `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/source/frontend: build`: `vite build`
- Скрипт `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/source/frontend: preview`: `vite preview`
- Скрипт `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/source/frontend: tauri`: `tauri`
- Скрипт `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/source/frontend: test`: `echo "Error: no test specified" && exit 1`
- Скрипт `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/source/frontend: dev`: `vite`
- Скрипт `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/source/frontend: build`: `vite build`
- Скрипт `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/source/frontend: preview`: `vite preview`
- Скрипт `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/source/frontend: tauri`: `tauri`
- Скрипт `work/mentor-smoke-152154/data/stream-core/knowledge/source/frontend: test`: `echo "Error: no test specified" && exit 1`
- Скрипт `work/mentor-smoke-152154/data/stream-core/knowledge/source/frontend: dev`: `vite`
- Скрипт `work/mentor-smoke-152154/data/stream-core/knowledge/source/frontend: build`: `vite build`
- Скрипт `work/mentor-smoke-152154/data/stream-core/knowledge/source/frontend: preview`: `vite preview`
- Скрипт `work/mentor-smoke-152154/data/stream-core/knowledge/source/frontend: tauri`: `tauri`
- Скрипт `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend: test`: `echo "Error: no test specified" && exit 1`
- Скрипт `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend: dev`: `vite`
- Скрипт `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend: build`: `vite build`
- Скрипт `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend: preview`: `vite preview`
- Скрипт `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/frontend: tauri`: `tauri`
- Сборка и установщик: `python auto_builder.py` (поднимает версию, собирает, кладёт установщик в `release`).
- Проверка Python: `python verify_python.py`, `python check_project.py`.
- Самодиагностика: `python stream_self.py all`; отчёт - `docs/SELF_REPORT.md`.
- Перед правками: `AGENT_RULES.md`; после правок: `stream_self.py doctor`, затем сборка.
- Установка на диск C: запустить установщик из `release`; после установки `python stream_self.py install-check`.

## 8. Инструменты проекта (корень)

`_add_tasks.py`, `add_newline.py`, `add_newline_script.py`, `agent_log.py`, `agent_pack.py`, `ai_harness.py`, `auto_builder.py`, `backlog.py`, `check_project.py`, `collect_focus.py`, `collect_snapshot.py`, `ctx_to_utf8.py`, `dev_release.py`, `finish_session.py`, `logger.py`, `mistakes.py`, `model_loader.py`, `normalize_files.py`, `programs.py`, `release_pipeline.py`, `render_preview.py`, `repo_hygiene.py`, `run_fresh_and_stamp.py`, `setup_autonomy.py`, `setup_test_profile.py`, `show_concept.py`, `show_problem.py`, `skin_v3_fixed.py`, `stream_self.py`, `stream_selfknowledge.py`, `stream_status.py`, `strip_bom_and_build.py`, `style_audit.py`, `verify_python.py`
