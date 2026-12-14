# Замеренное состояние СТРИМа

Замер: 14.12.2026 10:43:32 · только чтение, код не изменён.

## Git
- ветка: main · HEAD: ecce33f · upstream: origin/main
- behind/ahead: 0	62
- незакоммиченных путей: 15 · незапушенных коммитов: 62
- remote main по GitHub: 0.54.2, коммит 8f3567d

## Версии
- VERSION: 0.54.3
- установленный EXE: 0.54.61

## Ядро
- Rust: 18660 строк в 43 файлах
- команд объявлено: 184 · зарегистрировано: 223 · вызывается: 154
- объявлено без регистрации: 0 · зарегистрировано без вызова: 69
- предупреждений cargo check: 2

## Полный лог замера
`
# Замеренное состояние СТРИМа — 14.12.2026 10:39:42
Только чтение. Код не меняется, приложение не перезапускается.

## 1 Git: что запушено и что нет
  ветка: main   HEAD: ecce33f
  upstream: origin/main
  behind/ahead: 0	62
  --- незакоммиченное ---
  изменённых путей: 15
     M figma-bridge/code.js
     M figma-bridge/ui.html
     M figma-bridge/versions.json
     M frontend/package-lock.json
     M frontend/package.json
     M frontend/src-tauri/Cargo.lock
     M frontend/src-tauri/Cargo.toml
     M frontend/src-tauri/src/knowledge_seed.factory.json
     M frontend/src-tauri/tauri.conf.json
     M frontend/src/App.jsx
     M frontend/src/backlogLive.js
     M frontend/src/figmaMcp.js
    ?? AI_STATE.md
    ?? SESSION.md
    ?? tools/sx_measure_state.ps1
  --- незапушенные коммиты ---
  коммитов впереди: 62
    ecce33f Defer offline editor tasks and stream foreground Qwen replies while Windows is locked
    f8b1f27 Bound Figma identity checks and expose document inspection and scoped page creation via StreamXR
    2f86e66 Track Qwen MCP progress and advance the backlog on validated terminal events
    a68c321 StreamXR 0.54.54: continue independent Qwen tasks with verified checkpoints and per-task progress
    f2ed952 StreamXR 0.54.51: pass live backlog context to Qwen and reconcile chat timeouts
    9662152 StreamXR 0.54.50: enable Qwen MCP in StreamXR chat and verify queue liveness
    1e8e183 StreamXR 0.54.49: preserve chat reading position and add Qwen subscription login
    79444d3 StreamXR 0.54.48: fold chat diagnostics and relay MCP questions through Qwen Code
    b599670 StreamXR 0.54.47: automate Codex chat over MCP and isolate project conversations
    a57164e 0.54.46: direct MCP chat, Codex catalog, API tracing, scoped editor sources and cancellation
    7486915 0.54.44: select MCP client in chat and run editor operations through StreamXR
    28036d4 0.54.43: manage MCP client profiles and verify StreamXR over HTTP and SSE
    7ef86fa Record execution evidence on chat replay and document agent rollout for 0.54.42
    6fa647c 0.54.41 Route Unreal status reads through verified editor sessions and prevent duplicate launches
    812c5d5 Expose Unreal relay health, scene checks, reconnect controls and project alerts
    4989b8c Dock StreamXR activity in Unreal and support Play inspection and reversible layer visibility
    c2201d3 Report mesh topology and scene bounds through editor plugins and skip standalone game relay
    835c4d8 Release 0.54.40 with verified mentor retry after file sharing violations
    cf45c8a Package step-bound mentor verification as StreamXR 0.54.39
    c8a62b5 Bind mentor practice to the saved receipt of the retried step
    b04f188 Close unbound mentor trials and preserve the reply across desktop restarts
    636b1f9 Align request relations with chat scope and delegated retries
    4790c0a Honor a folder refusal throughout the request and verify expiry in Unreal
    ba5ec4e Evaluate expiring capabilities at dispatch and project their validity in the ontology
    e1a6866 Route manual mentor tickets by addressee and preserve reply attribution
  --- ветки ---
    feature/blender-drawing-result
    feature/ontology-plan-validation
    * main
    remotes/origin/HEAD -> origin/main
    remotes/origin/feature/blender-drawing-result
    remotes/origin/main
  --- последние теги ---
    archive/rescue-main-20261204-1339
    archive/streamxr-figma-sessions-0.16.1
    archive/main
    archive/streamxr-design-system-20261203
    archive/streamxr-release-policy-20261127
    archive/streamxr-verified-release-integration
    v0.20.4
    v0.20.5
  --- remote main ---
    8f3567d6389fd4cd615bac676399c5010dc486c5	refs/heads/main
  ОЖИДАНИЕ ПО GITHUB: main = 0.54.2, коммит 8f3567d

## 2 Версии: манифесты против установленного EXE
  VERSION: 0.54.3
  package.json version: 0.54.61
  tauri.conf.json version: 0.54.61
  Cargo.toml version: 0.54.61
  установленный EXE: ProductVersion=0.54.61  FileVersion=0.54.61
  EXE изменён: 12/11/2026 19:17:42
  SHA-256 EXE: 814d472e309e4b9e36367cd26da17be343e0727f46b18a9fd92761522de61bbf
  найден \release\LATEST_USER.json
    version=0.54.61  sha256=254a0e935bc260ec926166877946680a1d7cf7856a41e28879ed9d372946e745
  процессов streamxr: 0

## 3 Два пути выпуска — кто владелец версии
  sx_pipeline.ps1          10.4 KB  изменён 12/09/2026 14:19:44
  dev_release.py           9.9 KB  изменён 12/10/2026 20:57:34
  auto_builder.py          34.3 KB  изменён 12/09/2026 11:52:56
  core_knowledge.py        12.5 KB  изменён 12/09/2026 11:52:54
  verify_python.py         11.3 KB  изменён 12/09/2026 11:52:57
  --- проверочные скрипты ---
    check_attempt_journal.py
    check_chat_layout.py
    check_chat_scroll_package.py
    check_core_chat_package.py
    check_core_queue.py
    check_drawing_package.py
    check_folder_refusal.py
    check_installed_mcp.mjs
    check_learning_dashboard.py
    check_mcp_chat_package.py
    check_mcp_notice_package.py
    check_mcp_queue_package.py
    check_mentor_file_retry.py
    check_mentor_mcp.py
    check_mentor_restart.py
    check_object_forms.py
    check_plan_catalog.py
    check_profile_rollback.py
    check_project_jobs.py
    check_provider_forms.py
    check_skill_transfer.py
    check_unreal_session.py
    check_workspace_access.mjs
    check_workspace_package.py
    check_workspace_webview.mjs
    arsenal.test.mjs
    chatActivity.test.mjs
    chatWorkflow.test.mjs
    continuation.test.mjs
    dayActivity.test.mjs
    learningTrends.test.mjs
    lessonEvidence.test.mjs
    mcpChat.test.mjs
    mcpProfile.test.mjs
    mentorDelegation.test.mjs
    planDispatch.test.mjs
    unrealReadEvidence.test.mjs
    workObservation.test.mjs
    workspaceCsv.test.mjs
    workspaceDocument.test.mjs

## 4 Ядро: модули и команды
  cloud_connectors.rs           273 строк
  codex_chat.rs                 422 строк
  core_db.rs                    406 строк
  core_gate.rs                  608 строк
  core_graph.rs                 118 строк
  core_inventory.rs               1 строк
  core_live.rs                  113 строк
  core_ontology.rs              589 строк
  core_policy.rs                265 строк
  core_self.rs                  364 строк
  core_store.rs                1914 строк
  course_research.rs            187 строк
  course_route.rs               164 строк
  drawing.rs                    358 строк
  editor_bridge.rs             1987 строк
  figma_bridge.rs               803 строк
  figma_course.rs               834 строк
  figma_menu.rs                 304 строк
  figma_startup.rs              143 строк
  files.rs                      905 строк
  installed_data.rs             101 строк
  learning_dashboard.rs         425 строк
  learning_day.rs               187 строк
  learning_nav.rs               165 строк
  learning_view.rs              137 строк
  lesson_score.rs               275 строк
  lib.rs                       2392 строк
  local.rs                      169 строк
  main.rs                         5 строк
  mcp.rs                        475 строк
  model_trace.rs                258 строк
  ollama_tools.rs               150 строк
  screen.rs                     467 строк
  stream_core.rs                533 строк
  study_brief.rs                304 строк
  study_control.rs              276 строк
  study_intake.rs               312 строк
  study_runtime.rs              448 строк
  sx_system.rs                  216 строк
  voice.rs                       79 строк
  work_observer.rs              307 строк
  workspace_access.rs            89 строк
  workspace_history.rs          132 строк
  ВСЕГО Rust: 18660 строк в 43 файлах
  объявлено команд: 184   зарегистрировано: 223
  вызывается из интерфейса: 154
  ОБЪЯВЛЕНО, НО НЕ ЗАРЕГИСТРИРОВАНО: 0
  ЗАРЕГИСТРИРОВАНО, НО НЕ ВЫЗЫВАЕТСЯ: 69
    chad_chat
    chad_models
    chad_status
    clear_chad_key
    clear_router_key
    clear_yandex_key
    cloud_chat
    cloud_detect_local
    cloud_list
    cloud_presets
    cloud_probe
    cloud_remove
    cloud_save
    core_gate_check
    core_gate_registry
    core_policy_report
    core_self_report
    course_research_step
    editor_call
    editor_discover
    editor_launch
    editor_new_project
    editor_projects
    editor_registry
    editor_selftest
    editor_sessions
    figma_course_open_source
    figma_course_pause
    figma_course_retry_review
    figma_course_show
    figma_course_start
    fs_root_remove
    github_login
    learning_dashboard_day
    learning_dashboard_development
    learning_dashboard_diagrams
    learning_dashboard_snapshot
    learning_kickstart
    learning_promote_targets
    learning_route_passages
    lesson_accept
    lesson_review
    model_learn
    model_trace_read
    model_trace_record
    ollama_chat
    plugin_refresh
    plugin_state
    release_note
    router_chat
    save_chad_key
    save_router_key
    save_yandex_key
    study_brief_create
    study_brief_place
    study_brief_start
    study_check_updates
    study_plan_create
    study_plan_start
    study_source_add
    study_subscribe
    sx_equip
    sx_live_arsenal
    sx_model_save
    work_observer_open
    xr_concepts_list
    yandex_chat
    yandex_models
    yandex_status

## 5 Предупреждения компилятора (cargo check)
  cargo check exit: 0   предупреждений: 2
    src\figma_bridge.rs:415:15: warning: function `commands_in_flight` is never used
    warning: `streamxr` (lib) generated 1 warning

## 6 Тесты: фактические числа
  cargo test exit: 0
    test result: ok. 211 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 72.23s
  фронтенд-тестов файлов: 15
  node --test exit: 0

## 7 Живое состояние: порты, реестр, кэш, журналы
  MCP              порт 8766 : False
  реле Blender     порт 8767 : False
  реле Unreal      порт 8768 : False
  реле Figma       порт 8765 : False
  реестр редакторов: 3
    figma  v=126.12.8  origin=user-dirs  installed=True
    blender  v=5.2  origin=program-dirs  installed=True
    unreal  v=5.8  origin=program-dirs  installed=True
  кэш обнаружения: True
    записей=3  возраст(мин)=22.2
  файл допуска: True
  discovery-log.txt : 1797232853114 РїСѓС‚СЊ=C:\Users\РљР°СЂРїРѕРІРёС‡ РЇРЅ\AppData\Local\Programs\StreamXR\data\discovery.json Р·Р°РїРёСЃРµР№=3 РёС‚РѕРі=ok 464 Р±Р°Р№С‚
  uninstall-log.txt : 1797232833606 РћРЁРР‘РљРђ PowerShell РЅРµ РѕС‚РІРµС‚РёР» Р·Р° 25 СЃ
  аудит шлюза: 158 записей, 23.7 KB
    {"actor":"app-agent","allowed":true,"at":1797232977,"capability":"figma.read","reason":"Разрешено ядром","tool":"figma_tree"}
    {"actor":"app-agent","allowed":true,"at":1797233022,"capability":"figma.read","reason":"Разрешено ядром","tool":"figma_session"}
    {"actor":"app-agent","allowed":true,"at":1797233022,"capability":"figma.read","reason":"Разрешено ядром","tool":"figma_tree"}
  каталог журналов моделей: True
    qwen3-vl_8b.jsonl  1 записей
  наблюдения: \data\profile\stream-core\editors\blender\observations.json  34.4 KB
  наблюдения: \data\profile\stream-core\editors\unreal\observations.json  121.6 KB
  журнал аддона blender:
    REGISTER tools=20
    HELLO {'poll_interval': 1, 'session': 'blender-c34cfec4-874d-434a-af09-3f99966ea4b1'}
    SESSION blender-c34cfec4-874d-434a-af09-3f99966ea4b1
    CLEARED {'removed': ['Cube', 'Light', 'Camera'], 'left': 0}
    POLL 1 session=blender-c34cfec4-874d-434a-af09-3f99966ea4b1
    RESULT send id=harvest-1796987718122 session=blender-c34cfec4-874d-434a-af09-3f99966ea4b1
  журнал аддона unreal:
    REGISTER tools=17
    TICK OK

## 8 BL-13: КТО порождает консольные процессы
  процессов streamxr.exe: 0
  консольных процессов всего: 11
    conhost.exe          pid=   7408  РОДИТЕЛЬ=lmgrd.exe
    conhost.exe          pid=   8908  РОДИТЕЛЬ=KSPS.exe
    conhost.exe          pid=  10152  РОДИТЕЛЬ=KNDBWMService.exe
    conhost.exe          pid=  18732  РОДИТЕЛЬ=ollama.exe
    conhost.exe          pid=  10156  РОДИТЕЛЬ=uvx.exe
    conhost.exe          pid=   9664  РОДИТЕЛЬ=bun.exe
    python.exe           pid=   6140  РОДИТЕЛЬ=mcp-server-fetch.exe
    python.exe           pid=   9852  РОДИТЕЛЬ=python.exe
    powershell.exe       pid=  26196  РОДИТЕЛЬ=WindowsTerminal.exe
    powershell.exe       pid=  15064  РОДИТЕЛЬ=powershell.exe
    conhost.exe          pid=  24024  РОДИТЕЛЬ=xray.exe

## 9 BL-14: почему кэш не пишется — фактическая ошибка
  каталог data: True
  атрибуты: Directory
  это ссылка/reparse: False
  пробная запись в data: УСПЕХ
  discovery.json открывается на запись: ДА
  --- что лежит в data ---
    archive
    figma-connector
    profile
    updates
    webview
    discovery-log.txt
    discovery.json
    relay-token
    repo-root.txt
    uninstall-log.txt

## 10 BL-15: реестр против фактических путей
  --- exe_rel из known_editors ---
    
    
    "Engine/Binaries/Win64/UnrealEditor.exe"
  скрипт реестра вернул символов: 83163
  записей разобрано: 553
    Blender 5.2.0
      LOC=[C:\Program Files\Blender Foundation\Blender 5.2\] существует=True
      НАЙДЕН: C:\Program Files\Blender Foundation\Blender 5.2\blender.exe
    Epic Games Launcher 1.3.93.0
      LOC=[C:\Program Files (x86)\Epic Games\] существует=True
      подходящих exe в LOC нет
    Figma 126.12.8
      LOC=[C:\Users\Карпович Ян\AppData\Local\Figma] существует=True
      НАЙДЕН: C:\Users\Карпович Ян\AppData\Local\Figma\Figma.exe
      НАЙДЕН: C:\Users\Карпович Ян\AppData\Local\Figma\app-126.11.11\Figma.exe
      НАЙДЕН: C:\Users\Карпович Ян\AppData\Local\Figma\app-126.11.11\resources\FigmaAgent\figma_agent.exe
    Figma Agent 126.12.8
  разбор реестра не удался: Не удается привязать аргумент к параметру "LiteralPath", так как он представляет собой пустую строку.

## 11 Диск: установка и артефакты
  установка всего: 9.39 ГБ, файлов 8028
  --- по компонентам верхнего уровня ---
    data                     7.39 ГБ  файлов 7869
  repo\frontend\src-tauri\target : 110.7 ГБ
  repo\frontend\node_modules : 0.18 ГБ
  repo\frontend\dist : 0.01 ГБ
  repo\logs : 0.53 ГБ
  ОЖИДАНИЕ ПО ЛОГУ 0.54.1: установка 6044.2 MB
  свободно C: 147.5 ГБ
  свободно D: 16.1 ГБ

## 12 Ollama: что в памяти
  NAME    ID    SIZE    PROCESSOR    CONTEXT    RUNNER    UNTIL 
  NAME                    ID              SIZE      MODIFIED    
  qwen2.5-coder:14b       9ec8897f747e    9.0 GB    9 days ago     
  qwen3-vl:8b             9cf69da2b16d    6.2 GB    6 weeks ago    
  bge-m3:latest           790764642607    1.2 GB    6 weeks ago    
  devstral-small-2:24b    24277f07f62d    15 GB     6 weeks ago    
  stream-1:latest         584a4b8fb542    6.6 GB    6 weeks ago    
  qwen3.5:9b              56671c2ab938    6.6 GB    8 weeks ago    

## 13 Что осталось непроверенным
  - сценарий чертёж->объект на ТЕКУЩЕЙ сборке: не запускался этим скриптом
  - права app-agent в заводском профиле: не проверялись
  - готовность приложения: значение читается из журнала, причина не установлена
  - UE на живом редакторе: сессия проверяется только по порту

`
