# AI_STATE.md: срез состояния StreamXR для ИИ

Создан: 2026-11-20 11:30
Читай этот файл первым. Потом только нужное для текущей задачи.

## Бэклог (из backlog.py resume)

ПРОДОЛЖИТЬ С ЭТОГО МЕСТА

В работе: [NB00] Скорость ответа ИИ: реализация стриминга из Rust в React (зона providers)
В работе: [B38] Панель проекта: описание, структура, бэклог, состояние, инструменты, модели, агенты (зона react-ui)
В работе: [B39] Боковая панель проекта рядом с чатом: дерево файлов, автозаполнение паспорта (зона react-ui)
В работе: [B41] Рой: ядро roy.md и реплики зон, репликация знаний (зона stream-model)
В работе: [B42] Автоматический релизный контур: тест-запуск, per-machine, баннер релиза, самодиагностика (зона release)
В работе: [B51] Синхронизация бэклога с фактическим состоянием (зона backlog)
В работе: [B52] Полный ответ локальной модели (зона providers)
В работе: [B53] Командная палитра Ctrl+K и быстрые переходы (зона react-ui)
В работе: [B66] NB01 Создание бэклога и системы управления задачами (зона release)
В работе: [B67] NB02 Создание системы управления зависимостями задач (зона release)
В работе: [B90] Мост StreamXR <-> плагин Figma: чтение файла и экспорт PNG (зона mcp-connectors)
Точка: D:/XR/StreamXR/backlog.json
Последний шаг журнала: 2026-11-11 12:06:37, stream-model, Слой СТРИМ: локальный поиск по опыту и подбор роли через Ollama, статус записано

Следующие готовые задачи:
  [B63] P0: Улучшить-оркестратор-агентов (зона agents)
  [B12] P1: Правила записи в UE и обход блокировки экрана Windows (зона unreal)
  [B13] P1: Отбор инструментов под лимит 7000 символов, расчёт максимума (зона mcp-connectors)

Не перечитывать: HANDOFF и историю чата. Читать только файл из «Точки» и роль нужной зоны agents/<зона>.md.

## HANDOFF (первые 50 строк)

# HANDOFF — StreamXR

Положить в `D:\XR\StreamXR\HANDOFF.md` (файл в .gitignore). Прикладывать в начале новой сессии и писать «продолжай».
Скрипт `auto_builder.py` при каждом запуске пересобирает этот файл, но раздел «Заметки сессии» в конце сохраняет.

## Цель проекта
Настольное приложение StreamXR: ИИ-помощник для разработки продуктов, презентаций, отчётов и видео-проморолика. Работает через MCP в Unreal Engine, Blender, Figma, Word, Excel, PowerPoint.
- Выбор ИИ-провайдера и облачной модели через API. Показывать по модели: всего токенов, потрачено, осталось, когда сброс (отложено).
- Локальная модель СТРИМ работает без интернета. Обучается на запросах пользователя и ответах облачных ИИ, помнит что сработало и что нет, как исправить, найти, восстановить.
- Разработка только в `D:\XR\StreamXR` (инструменты, релизы, установщик .exe), подключено к git: https://github.com/KYDezign/StreamXR.git (логин KYDezign).
- Установка .exe на диск C как обычное приложение (как Claude, Cursor).
- Основа: `D:\XR\STREAM` (Python, большая архитектура; интерфейс в стиле старого СТРИМа) и `D:\XR\StreamWeb` (React, чат с GigaChat).
- Прежний проект со всеми системами и UE-плагином: `D:\XR\ImpulsDigitalXR`.

## Интерфейс
- Сверху три режима: Разработка, Презентация, Монтаж («Монтаж» в самом конце, пока заглушка).
- Вверху справа выбор ИИ-провайдера и модели, индикатор «ключ задан».
- Боковая панель: логотип; «Проекты»; «Персонализация» (модель СТРИМ и уровень обучения, агенты, скиллы, коннекторы, плагины, редакторы, справочники); «Подключение» (GigaChat (Сбер), RouterAPI).
- Только тёмная тема. Светлую не трогать.
- Стиль как в старом СТРИМе: сейчас приближение по скриншоту (чёрно-серый, белая основная кнопка, пилюли, моно-заголовки капсом). Точный CSS из `D:\XR\STREAM\code` не изучался: попросить файл стилей или палитру.

## Правила
- Порядок этапов: I (локальная модель СТРИМ, учится сразу), A, C, E, F, D, затем B, G, H, J. «Монтаж» в самом конце.
- Приоритет коннекторов: Unreal Engine, Blender, Figma, PowerPoint (PowerPoint строго последним).
- В проекте (код, коммиты, docs, установщик) не должно быть упоминаний, что он разработан ИИ.
- Каждый скрипт в конце обновляет handoff.
- Правила работы с кодом: AGENT_RULES.md (в корне, в .gitignore). Читать до первой правки: границы записи, безопасность, архитектура, порядок завершения работы.
- Среда: Windows, PowerShell 5.1. У ассистента есть доступ к файлам разрешённых папок через инструмент files (блок tool). Команды из белого списка он запускает сам через shell_run (python ai_harness.py ..., verify_python.py, check_project.py, backlog.py, mistakes.py, cargo check); сборка релиза: python ai_harness.py build, каждый запуск подтверждает пользователь.
- Бюджет: у пользователя закончились деньги на платные планы. Работаем в бесплатных рамках: без управления браузером и компьютером, без расписаний.

## Стек и решения
- Оболочка: Tauri v2 (Rust) + React на Vite. Идентификатор `com.streamxr.desktop`. Установщик NSIS в `D:\XR\StreamXR\release`.
- Python-часть из STREAM планируется как локальный сервис рядом с окном (MCP, поиск, учёт токенов, обучение СТРИМ). Не начата.
- Стек StreamXR: Tauri v2 + React. Возврат графической оболочки на PySide6 не планируется. Python-модули опыта и Ollama сохраняются; QML не удаляется без проверки ссылок.
- ИИ-провайдеры (Rust, `frontend/src-tauri/src/lib.rs`, ключи в хранилище Windows через keyring, не в проекте):
  - GigaChat: OAuth `https://ngw.devices.sberbank.ru:9443/api/v2/oauth`, чат `https://api.giga.chat/v1/chat/completions`, scope `GIGACHAT_API_PERS` (B2B, CORP тоже поддержаны), галочка «Не проверять сертификаты». Модели (идентификаторы по документации Сбера): `GigaChat-3-Ultra` (физлицам в freemium), `GigaChat-2-Max`, `GigaChat-2-Pro`, `GigaChat-2` (это «GigaChat 2 Lite»; в документации явно не подписан Lite, проверяется кнопкой). Доступность моделей по тарифам в документации не найдена.
  - RouterAPI: база `https://routerapi.ru/api/v1`, авторизация `Authorization: Bearer <ключ>`, формат OpenAI (`POST /chat/completions`, поля `model`, `messages`, ответ `choices[0].message.content`). Идентификаторы вида `разработчик/модель` из каталога routerapi.ru/models (в списке по умолчанию: `anthropic/claude-sonnet-5.5`, `deepseek/deepseek-v4-pro`, `openai/gpt-6.1-sol`, `google/gemini-2.5-flash`). Список моделей пользователя хранится в localStorage (`streamxr.routerModels`) и редактируется в форме. Эндпоинт `GET /models` (кнопка «Загрузить каталог») упомянут только на странице ошибок RouterAPI, формат не подтверждён. Коды: 401 ключ, 402 баланс, 403 модель недоступна, 429 лимит, 5xx сбой. GigaChat-моделей в видимом каталоге RouterAPI не найдено.
  - Команды Tauri: `save_credentials`, `connection_status`, `clear_credentials`, `gigachat_chat`; `save_router_key`, `router_status`, `clear_router_key`, `router_chat`, `router_models`; `web_search`; MCP: `mcp_connect`, `mcp_disconnect`, `mcp_status`, `mcp_tools`, `mcp_call`.
  - Ответ чата содержит `model` из ответа API, под сообщением показывается «провайдер · модель». По этому полю проверять, какая модель реально отвечает (слова самой модели о себе ненадёжны).
- Форма «Подключение»: у каждого провайдера панель с ключом, а ниже таблица моделей с кнопкой «Проверить» (тест-запрос, статус и текст ошибки).
- Поиск в интернете: команда `web_search` (DuckDuckGo HTML), переключатель под полем ввода. Разбор выдачи не проверен вживую.
- Коннекторы: MCP-клиент в `src-tauri/src/mcp.rs` (stdio через `cmd /C` и HTTP). Карточки в `Персонализация → Коннекторы`: Blender `uvx blender-mcp` (нужны uv и аддон BlenderMCP, Connect), Figma HTTP `http://127.0.0.1:3845/mcp` (десктопная Figma, сервер Dev Mode MCP), Unreal Engine и PowerPoint: строка запуска пустая.
- Ответы модели отображаются с разметкой (заголовки, списки, жирный, код).

## Структура
- `streamxr/streamxr.db` — SQLite (memory_stream, skills), `streamxr/kb`
- `frontend/src/App.jsx`, `App.css` — интерфейс (источник правды, скрипт их не перезаписывает)
- `frontend/src-tauri/` — Tauri v2: `Cargo.toml` (генерирует скрипт), `src/lib.rs`, `src/mcp.rs` (скрипт их не перезаписывает), `tauri.conf.json`, `capabilities`
- `release/` — установщики; `BUILD_LOG.txt` — лог последнего запуска


## Ключевые места в коде

**MAX_ITER** (1):
  frontend/src/agentChat.js:30  const MAX_ITER = 24;
**SHELL_ALLOW** (2):
  .stream_backup/20261119_105130/frontend/src-tauri/src/lib.rs:1254  const SHELL_ALLOW: [&str; 13] = [
  frontend/src-tauri/src/lib.rs:1256  const SHELL_ALLOW: [&str; 16] = [
**buildSystem** (1):
  frontend/src/pipeline.js:307  export function buildSystem({ toolsText, experience, project, mode, roots, roleText: roleIn, request }) {
**riskOf** (1):
  frontend/src/pipeline.js:47  export function riskOf(connector, tool) {
**journal_level** (2):
  .stream_backup/20261119_105130/frontend/src-tauri/src/lib.rs:995  fn journal_level(app: tauri::AppHandle) -> Result<StreamLevel, String> {
  frontend/src-tauri/src/lib.rs:997  fn journal_level(app: tauri::AppHandle) -> Result<StreamLevel, String> {
**mistakesBlock** (1):
  frontend/src/mistakes.js:31  export function mistakesBlock(request) {

## Белый список shell_run

  - python verify_python.py
  - python programs.py
  - python check_project.py
  - python backlog.py
  - python -m py_compile
  - git status
  - git log
  - git diff
  - cargo check
  - python dev_release.py
  - python repo_hygiene.py
  - python ai_harness.py
  - python mistakes.py
  - python stream_self.py
  - python stream_selfknowledge.py
  - python auto_builder.py

## Известные ошибки (всегда действуют)

- M006 [ai-behavior] ИИ пишет «файл создан», хотя вызов инструмента не выполнился
  Как надо: Не пиши «готово/создано/записано», пока инструмент не вернул «готово». Нет подтверждения от инструмента: так и скажи.
- M007 [ai-behavior] ИИ сдался после первой ошибки и сделал выводы по названиям папок
  Как надо: Одна ошибка не повод останавливаться: попробуй другой путь минимум дважды. Не описывай содержимое по названиям, сначала прочитай файлы. Нет данных: назови точную ошибку и что проверил.
- M013 [windows] Команды PowerShell с запятой или несколькими командами в строке
  Как надо: Команды для PowerShell давай блоком, по одной на строку, без знаков препинания в конце.
- M020 [ai-behavior] Заявил, что код собирается или проверен, хотя сборка не запускалась
  Как надо: Различай «записано», «проверено статически», «собрано», «проверено в окне». Не называй проверенным то, что не запускалось.

## Последний установщик

  StreamXR_0.1.135_x64-setup.exe (3.4 МБ, 2026-11-19 15:30)

