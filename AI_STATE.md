# AI_STATE.md: срез состояния StreamXR для ИИ

Создан: 2026-12-11 16:11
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
В работе: [B110] Экспертиза UX/UI и работа СТРИМа с Figma (зона agents)
В работе: [B112] Упорядочить выпуск и обновление StreamXR на Windows (зона release)
В работе: [B113] Исправить ошибки первого урока СТРИМа в Figma (зона react-ui)
В работе: [B114] Локальная библиотека обучения и сведения об установке СТРИМа (зона stream-model)
В работе: [B115] Приоритет текущего запроса и автономный бэклог проекта (зона stream-model)
В работе: [B125] Ответ по фактам и согласованное обучение с самодиагностикой (зона stream-model)
В работе: [B127] Собственное хранилище СТРИМа и переносимое обучение без зависимости от репозитория (зона stream-model)
В работе: [B133] Карточки уроков, развитие навыков и приём учебных материалов (зона react-ui)
Последний шаг журнала: 2026-12-03 11:39:32, roy-figma, Пакетное чтение шести экранов эталона Stream DS, статус проверено в окне

Следующие готовые задачи:
  [B116] P0: Перепроверить и перенести навыки UX/UI и HUD (зона agents)
        Сверка реальных навыков с требованиями задачи B110, интеграция недостающих компонентов в UI Kit Dark.
  [B63] P0: Улучшить-оркестратор-агентов (зона agents)
  [B12] P1: Правила записи в UE и обход блокировки экрана Windows (зона unreal)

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

**MAX_ITER** (4):
  .quarantine/20261125-151523/core-exchange__latest.json:1789  "content": "# AI_STATE.md: срез состояния StreamXR для ИИ\n\nСоздан: 2026-11-24 14:37\nЧитай этот файл первым.
  .quarantine/20261125-151523/core-exchange__latest.json:4299  "content": "// SXWIRE_FIGMA_V3\r\nfunction sxHasEv(o) {\r\n  try {\r\n    return Boolean((o && o.arguments && 
  .quarantine/20261125-151523/core-exchange__latest.json:21921  "text": "изучи это Windows PowerShell 5.1\n(C) Корпорация Майкрософт (Microsoft Corporation). Все права защище
**SHELL_ALLOW** (7):
  .quarantine/20261125-151523/core-exchange__latest.json:1789  "content": "# AI_STATE.md: срез состояния StreamXR для ИИ\n\nСоздан: 2026-11-24 14:37\nЧитай этот файл первым.
  .quarantine/20261125-151523/core-exchange__latest.json:4244  "content": "# -*- coding: utf-8 -*-\r\n\"\"\"ai_harness.py: автономный контур для ИИ в проекте StreamXR.\r\n\r
  .quarantine/20261125-151523/core-exchange__latest.json:4519  "content": "use serde::{Deserialize, Serialize};\r\nuse regex::Regex;\r\nuse serde_json::{json, Value};\r\nuse
**buildSystem** (4):
  .quarantine/20261125-151523/core-exchange__latest.json:4244  "content": "# -*- coding: utf-8 -*-\r\n\"\"\"ai_harness.py: автономный контур для ИИ в проекте StreamXR.\r\n\r
  .quarantine/20261125-151523/core-exchange__latest.json:4449  "content": "// Логика СТРИМ без React и Tauri: фильтр запроса, опыт, промпт, разбор вызовов инструментов.\r\n\
  .quarantine/20261125-151523/core-exchange__latest.json:4614  "content": "# -*- coding: utf-8 -*-\n\"\"\"setup_autonomy.py: создаёт ai_harness.py и AGENTS.md, добавляет ком
**riskOf** (4):
  .quarantine/20261125-151523/core-exchange__latest.json:4244  "content": "# -*- coding: utf-8 -*-\r\n\"\"\"ai_harness.py: автономный контур для ИИ в проекте StreamXR.\r\n\r
  .quarantine/20261125-151523/core-exchange__latest.json:4449  "content": "// Логика СТРИМ без React и Tauri: фильтр запроса, опыт, промпт, разбор вызовов инструментов.\r\n\
  .quarantine/20261125-151523/core-exchange__latest.json:4614  "content": "# -*- coding: utf-8 -*-\n\"\"\"setup_autonomy.py: создаёт ai_harness.py и AGENTS.md, добавляет ком
**journal_level** (7):
  .quarantine/20261125-151523/core-exchange__latest.json:1789  "content": "# AI_STATE.md: срез состояния StreamXR для ИИ\n\nСоздан: 2026-11-24 14:37\nЧитай этот файл первым.
  .quarantine/20261125-151523/core-exchange__latest.json:4244  "content": "# -*- coding: utf-8 -*-\r\n\"\"\"ai_harness.py: автономный контур для ИИ в проекте StreamXR.\r\n\r
  .quarantine/20261125-151523/core-exchange__latest.json:4519  "content": "use serde::{Deserialize, Serialize};\r\nuse regex::Regex;\r\nuse serde_json::{json, Value};\r\nuse
**mistakesBlock** (5):
  .quarantine/20261125-151523/core-exchange__latest.json:4244  "content": "# -*- coding: utf-8 -*-\r\n\"\"\"ai_harness.py: автономный контур для ИИ в проекте StreamXR.\r\n\r
  .quarantine/20261125-151523/core-exchange__latest.json:4439  "content": "// Агент ошибок в приложении: правила «как надо» в системном сообщении и подсказка к ошибкам инстр
  .quarantine/20261125-151523/core-exchange__latest.json:4614  "content": "# -*- coding: utf-8 -*-\n\"\"\"setup_autonomy.py: создаёт ai_harness.py и AGENTS.md, добавляет ком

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
  - git fetch
  - git rev-parse
  - git branch
  - python -m pytest
  - python -V
  - python -m pip
  - python stream_status.py
  - python repo_warden.py
  - cargo test
  - cargo build
  - npm run
  - git show
  - git add
  - git commit

## Известные ошибки (всегда действуют)

knowledge/mistakes.json нет (python apply_mistakes_agent.py)

## Последний установщик

  StreamXR_0.54.49_x64-setup.exe (20.1 МБ, 2026-12-11 15:52)

