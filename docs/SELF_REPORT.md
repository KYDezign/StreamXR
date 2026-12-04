# Отчёт самодиагностики

2026-12-04 13:24. Ошибок: 14, предупреждений: 4, заметок: 13.

- **ОШИБКА** `work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/source/check_project.py:33`: синтаксическая ошибка: unmatched ']'
- **ОШИБКА** `work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/source/check_project.py:33`: синтаксическая ошибка: unmatched ']'
- **ОШИБКА** `work/mentor-smoke-152154/data/stream-core/knowledge/source/check_project.py:33`: синтаксическая ошибка: unmatched ']'
- **ОШИБКА** `work/project-smoke-22bdabcd3d46454489aca0009908fb41/data/stream-core/knowledge/source/check_project.py:33`: синтаксическая ошибка: unmatched ']'
- **ОШИБКА** `work/builder-csv-20261203/WorkspaceBuilder.jsx:3`: импорт не найден: ./backlogLive
- **ОШИБКА** `.quarantine/shellallow-20261126-161438/lib.rs`: объявлен mod ollama_tools, но файл не найден
- **ОШИБКА** `.quarantine/shellallow-20261126-161438/lib.rs`: объявлен mod files, но файл не найден
- **ОШИБКА** `.quarantine/shellallow-20261126-161438/lib.rs`: объявлен mod screen, но файл не найден
- **ОШИБКА** `.quarantine/shellallow-20261126-161438/lib.rs`: объявлен mod local, но файл не найден
- **ОШИБКА** `.quarantine/shellallow-20261126-161438/lib.rs`: объявлен mod stream_core, но файл не найден
- **ОШИБКА** `.quarantine/shellallow-20261126-161438/lib.rs`: объявлен mod core_store, но файл не найден
- **ОШИБКА** `.quarantine/shellallow-20261126-161438/lib.rs`: объявлен mod mcp, но файл не найден
- **ОШИБКА** `.quarantine/shellallow-20261126-161438/lib.rs`: объявлен mod figma_bridge, но файл не найден
- **ОШИБКА** `.quarantine/shellallow-20261126-161438/lib.rs`: объявлен mod sx_system, но файл не найден
- **ВНИМАНИЕ** `версии`: версии расходятся: frontend/package.json=0.18.2, frontend/src-tauri/Cargo.toml=0.18.2, frontend/src-tauri/tauri.conf.json=0.18.2, work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/source/frontend/package.json=0.4.0, work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/source/frontend/src-tauri/Cargo.toml=0.4.0, work/arsenal-smoke-7d6c3ac95e03471e872b20867f118ee7/data/stream-core/knowledge/source/frontend/src-tauri/tauri.conf.json=0.4.0, work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/source/frontend/package.json=0.3.61, work/arsenal-smoke-c2e5c88850a54c609d8d005298996aa8/data/stream-core/knowledge/source/frontend/src-tauri/Cargo.toml=0.3.61 _(можно исправить: `fix`, version-sync)_
- **ВНИМАНИЕ** `.quarantine/text-20261126-144425/streamxr_mcp_server.js:6`: пакет «readline» не указан в package.json
- **ВНИМАНИЕ** `tools/streamxr_mcp_server.js:6`: пакет «readline» не указан в package.json
- **ВНИМАНИЕ** `tools/streamxr_mcp_server.js:84`: пакет «child_process» не указан в package.json
- **ЗАМЕТКА** `legacy/stream/desk/app/ai_bridge.py:61`: модуль «core» не найден в текущем Python (не установлен или опечатка)
- **ЗАМЕТКА** `legacy/stream/desk/app/ai_bridge.py:93`: модуль «pc_profile» не найден в текущем Python (не установлен или опечатка)
- **ЗАМЕТКА** `legacy/stream/desk/app/ai_bridge.py:142`: модуль «ollama_guard» не найден в текущем Python (не установлен или опечатка)
- **ЗАМЕТКА** `legacy/stream/desk/app/ai_bridge.py:239`: модуль «core» не найден в текущем Python (не установлен или опечатка)
- **ЗАМЕТКА** `legacy/stream/desk/app/executor.py:17`: модуль «ollama_guard» не найден в текущем Python (не установлен или опечатка)
- **ЗАМЕТКА** `legacy/stream/desk/app/projects.py:6`: модуль «core» не найден в текущем Python (не установлен или опечатка)
- **ЗАМЕТКА** `legacy/stream/desk/app/projects.py:81`: модуль «users» не найден в текущем Python (не установлен или опечатка)
- **ЗАМЕТКА** `legacy/stream/desk/app/providers.py:37`: модуль «stream_paths» не найден в текущем Python (не установлен или опечатка)
- **ЗАМЕТКА** `legacy/stream/tools/agents_registry.py:39`: модуль «core» не найден в текущем Python (не установлен или опечатка)
- **ЗАМЕТКА** `legacy/stream/tools/agents_registry.py:44`: модуль «router» не найден в текущем Python (не установлен или опечатка)
- **ЗАМЕТКА** `legacy/stream/tools/agents_registry.py:57`: модуль «router» не найден в текущем Python (не установлен или опечатка)
- **ЗАМЕТКА** `legacy/stream/tools/agents_registry.py:58`: модуль «core» не найден в текущем Python (не установлен или опечатка)
- **ЗАМЕТКА** `legacy/stream/tools/agents_registry.py:89`: модуль «core» не найден в текущем Python (не установлен или опечатка)

## Результаты существующих контролёров

- `verify_python.py`: код 0
  - ВЕРДИКТ: можно устанавливать.
- `check_project.py`: код 0

## Проверка установки

```
Версия в исходниках: 0.18.2
Последний установщик: StreamXR_0.10.5_x64-setup.exe (2026-12-04 11:45)
Сборка интерфейса: D:\XR\StreamXR\frontend\dist (2 ресурсов)

Установлено: C:\Users\Карпович Ян\AppData\Local\Programs\StreamXR\streamxr.exe  (2026-12-03 21:58)
  версия установленного exe: 0.17.1
  ПРОБЛЕМА: установлена 0.17.1, а в исходниках 0.18.2. Установка не обновила приложение.
  ресурсы интерфейса внутри exe: 0 из 2 имён сборки
  ПРОБЛЕМА: имён текущей сборки в exe нет. Вероятно, внутри старый интерфейс (или Tauri сжал пути; тогда сверяйте версию выше).
  ПРОБЛЕМА: exe старше установщика: файлы не заменились.

Ярлыки:
  C:\Users\��௮��� ��\Desktop\StreamXR.lnk -> C:\Users\��௮��� ��\AppData\Local\Programs\StreamXR\streamxr.exe
  ПРОБЛЕМА: ярлык указывает не на установленный exe (старая копия?).
  C:\Users\��௮��� ��\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\StreamXR.lnk -> C:\Users\��௮��� ��\AppData\Local\Programs\StreamXR\streamxr.exe
  ПРОБЛЕМА: ярлык указывает не на установленный exe (старая копия?).
```
