# Отчёт самодиагностики

2026-11-20 13:33. Ошибок: 0, предупреждений: 0, заметок: 13.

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
Версия в исходниках: 0.1.140
Последний установщик: StreamXR_0.1.135_x64-setup.exe (2026-11-19 15:30)
Сборка интерфейса: D:\XR\StreamXR\frontend\dist (2 ресурсов)

Установлено: C:\Program Files\StreamXR\streamxr.exe  (2026-11-19 15:30)
  версия установленного exe: 0.1.135
  ПРОБЛЕМА: установлена 0.1.135, а в исходниках 0.1.140. Установка не обновила приложение.
  ресурсы интерфейса внутри exe: 1 из 2 имён сборки

Ярлыки:
  C:\Users\Public\Desktop\StreamXR.lnk -> C:\Program Files\StreamXR\streamxr.exe
  C:\ProgramData\Microsoft\Windows\Start Menu\Programs\StreamXR.lnk -> C:\Program Files\StreamXR\streamxr.exe
```
