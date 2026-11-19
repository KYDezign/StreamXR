# Отчёт самодиагностики

2026-11-19 15:01. Ошибок: 0, предупреждений: 0, заметок: 13.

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
Версия в исходниках: 0.1.133
Последний установщик: StreamXR_0.1.133_x64-setup.exe (2026-11-19 14:46)
Сборка интерфейса: D:\XR\StreamXR\frontend\dist (2 ресурсов)

Установлено: C:\Program Files\StreamXR\streamxr.exe  (2026-11-19 14:45)
  версия установленного exe: 0.1.133
  ресурсы интерфейса внутри exe: 1 из 2 имён сборки

Ярлыки:
  C:\Users\Public\Desktop\StreamXR.lnk -> C:\Program Files\StreamXR\streamxr.exe
  C:\ProgramData\Microsoft\Windows\Start Menu\Programs\StreamXR.lnk -> C:\Program Files\StreamXR\streamxr.exe

Кэш окна (WebView2): C:\Users\Карпович Ян\AppData\Local\com.streamxr.desktop\EBWebView. Если интерфейс старый при свежем exe - очистите: `python stream_self.py install-check --clear-cache` (приложение должно быть закрыто).

Установка выглядит корректной. Если вид не изменился, причина в самих стилях/разметке (не в установке): запустите `doctor` и проверьте, что правки лежат в frontend/src/App.css и App.jsx, а не в другом файле.
```
