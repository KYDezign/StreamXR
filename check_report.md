# Диагностика StreamXR (2026-11-11 12:07)

## Итог

Найдено проблем: 9
1. запущен streamxr.exe: закройте приложение перед сборкой
2. frontend/src/App.jsx отличается от присланной версии
3. frontend/src/App.css отличается от присланной версии
4. frontend/src/pipeline.js отличается от присланной версии
5. frontend/src/agentChat.js отличается от присланной версии
6. frontend/src-tauri/src/lib.rs отличается от присланной версии
7. frontend/src-tauri/src/files.rs отличается от присланной версии
8. auto_builder.py отличается от присланной версии
9. в логе сборки есть ошибки (1 мест), см. раздел 5

## 1. Среда

- python: Python 3.15.2
- node: v26.13.0
- npm: 11.20.0
- cargo: cargo 1.99.1 (5f94df478 2026-08-27)
- git: git version 2.55.0.windows.5
- Процесс streamxr.exe ЗАПУЩЕН: сборка упадёт с «Отказано в доступе». Закройте приложение.
- link.exe не найден в PATH (это нормально, если сборка Rust ранее проходила).

## 2. Файлы проекта и версии, присланные ассистентом

Статус «совпадает» значит, что файл такой же, как в последнем update.zip. «Изменён» значит, что его правили после (или ставили другую версию).

| Файл | Статус | Изменён | Размер |
|---|---|---|---|
| frontend/src/App.jsx | изменён | 20 ч назад | 36339 |
| frontend/src/App.css | изменён | 20 ч назад | 16392 |
| frontend/src/pipeline.js | изменён | 0 мин назад | 18475 |
| frontend/src/agentChat.js | изменён | 0 мин назад | 13779 |
| frontend/src/AskCard.jsx | совпадает | 1 дн назад | 996 |
| frontend/src/FilesPanel.jsx | совпадает | 1 дн назад | 3215 |
| frontend/src-tauri/src/lib.rs | изменён | 0 мин назад | 28084 |
| frontend/src-tauri/src/mcp.rs | совпадает | 2 дн назад | 13852 |
| frontend/src-tauri/src/files.rs | изменён | 20 ч назад | 28450 |
| auto_builder.py | изменён | 22 ч назад | 38294 |

Битых импортов между файлами интерфейса нет.

Команд Tauri зарегистрировано: 32, вызывается из интерфейса: 30.

## 3. Git

**Ветка и последние коммиты**
```
3868325 (HEAD -> main) перед слоем СТРИМ
e1fbf3d Поиск по опыту: эмбеддинги журнала и справка в запросе
6d902e4 (origin/main) Initial commit
```
**Изменённые файлы (status)**
```
M check_report.md
 M frontend/package.json
 M frontend/src-tauri/Cargo.toml
 M frontend/src-tauri/src/lib.rs
 M frontend/src-tauri/tauri.conf.json
 M frontend/src/agentChat.js
 M frontend/src/pipeline.js
?? frontend/src-tauri/src/local.rs
?? frontend/src/streamLayer.js
```
**Объём изменений (diff --stat)**
```
check_report.md                    | 279 +++++++++++++++----------------------
 frontend/package.json              |   2 +-
 frontend/src-tauri/Cargo.toml      |   2 +-
 frontend/src-tauri/src/lib.rs      |   4 +
 frontend/src-tauri/tauri.conf.json |   2 +-
 frontend/src/agentChat.js          |   7 +-
 frontend/src/pipeline.js           |  11 +-
 7 files changed, 136 insertions(+), 171 deletions(-)
warning: in the working copy of 'frontend/package.json', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'frontend/src-tauri/Cargo.toml', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'frontend/src-tauri/src/lib.rs', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'frontend/src-tauri/tauri.conf.json', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'frontend/src/agentChat.js', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'frontend/src/pipeline.js', LF will be replaced by CRLF the next time Git touches it
```

## 4. Файлы, менявшиеся за последние 3 дн.

- BUILD_LOG.txt — 0 мин назад
- frontend\src-tauri\tauri.conf.json — 0 мин назад
- frontend\package.json — 0 мин назад
- frontend\src-tauri\Cargo.toml — 0 мин назад
- frontend\src-tauri\capabilities\default.json — 0 мин назад
- frontend\src-tauri\src\main.rs — 0 мин назад
- frontend\src-tauri\build.rs — 0 мин назад
- HANDOFF.md — 0 мин назад
- check_report.md — 0 мин назад
- frontend\src\streamLayer.js — 0 мин назад
- frontend\src-tauri\src\local.rs — 0 мин назад
- frontend\src-tauri\src\lib.rs — 0 мин назад
- frontend\src\pipeline.js — 0 мин назад
- frontend\src\agentChat.js — 0 мин назад
- apply_stream_layer.py — 6 мин назад
- collect_focus.py — 11 мин назад
- .gitignore — 16 мин назад
- collect_snapshot.py — 18 мин назад
- collect_project_info.ps1 — 22 мин назад
- setup_permissions.ps1 — 57 мин назад
- example.txt — 1 ч назад
- frontend\src-tauri\Cargo.lock — 19 ч назад
- run_test.ps1 — 20 ч назад
- run_test.bat — 20 ч назад
- frontend\src-tauri\src\files.rs — 20 ч назад
- setup_test_profile.py — 20 ч назад
- frontend\src\App.css — 20 ч назад
- frontend\src\App.jsx — 20 ч назад
- add_clear_button.py — 20 ч назад
- frontend\src-tauri\src\lib.rs.bak_20261110_160535 — 20 ч назад
- fix_gigachat_system.py — 20 ч назад
- check_project.py — 20 ч назад
- build_and_run.ps1 — 20 ч назад
- logger.py — 20 ч назад
- auto_fix_and_run.py — 20 ч назад
- BACKLOG.md — 22 ч назад
- backlog.json — 22 ч назад
- auto_builder.py — 22 ч назад
- apply_b08.py — 22 ч назад
- apply_agent_reliability.py — 23 ч назад
- backlog.py — 1 дн назад
- agent_pack.py — 1 дн назад
- AGENT_RULES.md — 1 дн назад
- frontend\src-tauri\src\lib.rs.bak_20261110_153948 — 1 дн назад
- frontend\src\App.css.bak_20261110_155747 — 1 дн назад
- frontend\src\App.jsx.bak_20261110_155747 — 1 дн назад
- agent_log.py — 1 дн назад
- verify_python.py — 1 дн назад
- README.md — 1 дн назад
- frontend\update.zip — 1 дн назад
- frontend\src\AskCard.jsx — 1 дн назад
- frontend\src\FilesPanel.jsx — 1 дн назад
- frontend\src-tauri\src\files.rs.bak_20261110_160535 — 1 дн назад
- frontend\src-tauri\src\mcp.rs — 2 дн назад
- frontend\app-icon.png — 2 дн назад
- frontend\vite.config.js — 2 дн назад
- frontend\src\main.jsx — 2 дн назад
- frontend\index.html — 2 дн назад
- frontend\package-lock.json — 2 дн назад

## 5. Лог последней сборки (BUILD_LOG.txt)

Лог от 0 мин назад.
Найдено мест с ошибками: 1. Первые:
```
[12:06:52] ⚠️  link.exe не найден в PATH. Если сборка Rust упадёт на линковке, установите «Visual Studio Build Tools» с компонентом «Разработка классических приложений на C++».
[12:06:52] ✅ Git репозиторий готов.
[12:06:52] Генерация архитектуры Python...
[12:06:52] ✅ Backend готов.
[12:06:52] Настройка фронтенда...
[12:06:52] node_modules уже установлены (vite, react) — пропускаю.
[12:06:52] @tauri-apps/cli уже установлен — пропускаю.
[12:06:52] Проверка сборки фронтенда (vite build)...
```
Конец лога:
```
[12:06:52] Настройка фронтенда...
[12:06:52] node_modules уже установлены (vite, react) — пропускаю.
[12:06:52] @tauri-apps/cli уже установлен — пропускаю.
[12:06:52] Проверка сборки фронтенда (vite build)...
[12:06:52] Executing: npm run build
[12:06:53] > streamxr-frontend@0.1.0 build
[12:06:53] > vite build
[12:06:53] vite v8.3.6 building client environment for production...
[12:06:53] transforming...
[12:06:54] ✓ 37 modules transformed.
[12:06:54] rendering chunks...
[12:06:54] computing gzip size...
[12:06:54] dist/index.html                   0.36 kB │ gzip:  0.26 kB
[12:06:54] dist/assets/index-CxdJFt6l.css   13.39 kB │ gzip:  2.89 kB
[12:06:54] dist/assets/index-BaLwAUwT.js   294.14 kB │ gzip: 92.88 kB
[12:06:54] ✓ built in 456ms
[12:06:54] ✅ Frontend готов.
[12:06:54] Создание структуры Tauri v2...
[12:06:54] Версия: 0.1.15 → 0.1.16
[12:06:54] ✅ Структура Tauri готова.
```

## 6. Проверка сборки

**Интерфейс (vite build): успешно**

Проверка Rust пропущена. Чтобы увидеть ошибки Rust без сборки exe: python check_project.py --cargo

## 7. Данные приложения (журнал, доступ к файлам)

Папка: C:\Users\<user> Ян\AppData\Roaming\com.streamxr.desktop
- fs_audit.log — 4386 Б, 1 ч назад
- fs_roots.json — 308 Б, 19 ч назад
- journal.jsonl — 634968 Б, 45 мин назад
Журнал: событий 1439; по типам: {'request': 259, 'plan': 233, 'decision': 93, 'outcome': 9, 'exec': 845}
Доступ к папкам: D:\XR\StreamXR (запись); D:\XR\ImpulsDigitalXR (запись); D:\XR\STREAM (чтение); D:\XR\StreamWeb (чтение); D:\XR\AI_NPZ_Qwen (запись)
Последние действия с файлами:
```
1794300830 write D:\XR\StreamXR\agent_pack.py exists=false
1794305080 write D:\XR\StreamXR\apply_agent_reliability.py exists=false
1794307479 write D:\XR\StreamXR\apply_b08.py exists=false
1794318191 root_write D:\XR\StreamXR false
1794318191 root_write D:\XR\StreamXR true
1794319436 delete D:\XR\StreamXR\legacy\stream\README.md
1794319446 delete D:\XR\StreamXR\agents\README.md
1794319462 write D:\XR\StreamXR\docs\archive_agents_README.md exists=false
1794382582 mkdir D:\XR\StreamXR\new_folder
1794382626 write D:\XR\StreamXR\example.txt exists=false
```
Папка: C:\Users\<user> Ян\AppData\Local\com.streamxr.desktop

## 8. История сборок из HANDOFF.md

```
- 2026-11-10 14:59:38: ОШИБКА: Контролёр не пропустил установку: verify_python.py (этап: Tauri (ручная структура))
- 2026-11-10 15:09:26: УСПЕХ (этап: завершено)
- 2026-11-10 15:22:51: ОТМЕНА: сборка не запускалась (этап: Tauri (ручная структура))
- 2026-11-10 15:24:34: УСПЕХ (этап: завершено)
- 2026-11-10 15:41:32: УСПЕХ (этап: завершено)
- 2026-11-10 15:46:18: УСПЕХ (этап: завершено)
- 2026-11-10 15:59:49: УСПЕХ (этап: завершено)
- 2026-11-10 16:06:10: ОТМЕНА: сборка не запускалась (этап: Tauri (ручная структура))
- 2026-11-10 16:06:51: ОТМЕНА: сборка не запускалась (этап: Tauri (ручная структура))
- 2026-11-10 16:09:29: УСПЕХ (этап: завершено)
```