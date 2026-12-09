# Инструменты StreamXR

## Рабочие скрипты

| Скрипт | Назначение |
|---|---|
| `sx_pipeline.ps1` | Единственная точка сборки: синхронизация версии, ядро знаний, verify_python, prepare, tauri build, установка, коммит |
| `streamxr-watch/` | Наблюдатель поручений, собирается пайплайном как controller |

## Одноразовые прогоны

Итерационные скрипты разработки (116 файлов, 1.17 МБ) вынесены из репозитория в:
`D:\XR\_StreamXR_quarantine\tools-archive-20261209_133914`

Каждый из них решал одну задачу и проверял результат замером. Они не входят в сборку.
Повторы с суффиксами `b`, `c` — повторные попытки после отказа проверки, не разные инструменты.

### Семейства по задачам

| Семейство | Прогонов |
|---|---|
| `git` | 1 |
| `sx_0191` | 1 |
| `sx_0191d` | 1 |
| `sx_0191e` | 1 |
| `sx_actor_0255` | 2 |
| `sx_actor_source` | 1 |
| `sx_adapter_contract` | 1 |
| `sx_agent_can_act` | 1 |
| `sx_agent_editor_tools` | 1 |
| `sx_agent_tools_fix` | 1 |
| `sx_align_main` | 1 |
| `sx_autoswitch` | 1 |
| `sx_bridge_syn` | 1 |
| `sx_chat_projects` | 1 |
| `sx_clean_0191` | 1 |
| `sx_clean_real` | 1 |
| `sx_clean_scene` | 1 |
| `sx_core_gate_0200` | 1 |
| `sx_core_pulse` | 1 |
| `sx_counts_0254` | 2 |
| `sx_course_access_0203` | 1 |
| `sx_cut_final` | 1 |
| `sx_cut_proven` | 1 |
| `sx_deadcode_0260` | 2 |
| `sx_dedup` | 1 |
| `sx_discover_0271` | 2 |
| `sx_display_safety` | 1 |
| `sx_editors_not_shell` | 1 |
| `sx_editors_not_shell_` | 2 |
| `sx_editors_route` | 1 |
| `sx_editors_route_` | 1 |
| `sx_enforce_policy` | 1 |
| `sx_enforce_policy_` | 1 |
| `sx_exam_contract` | 1 |
| `sx_facts_0252` | 1 |
| `sx_facts_full_0253` | 1 |
| `sx_fast_self_0253` | 1 |
| `sx_finish_git` | 1 |
| `sx_fix_0191` | 1 |
| `sx_freechat_0192` | 1 |

## Как собрать и поставить

```
powershell -NoProfile -ExecutionPolicy Bypass -File tools\sx_pipeline.ps1 -Build -Version <номер>
```

Порядок внутри: версия во всех манифестах, затем `core_knowledge.py build` (сид включает версию),
затем `verify_python.py`, `scripts/stream_release.py prepare`, `npm run tauri -- build --no-bundle`.
