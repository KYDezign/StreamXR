r"""
StreamXR auto-builder (ручная сборка Tauri v2, без `tauri init`).
Запуск из D:\XR\StreamXR:  python auto_builder.py
Скрипт можно запускать повторно: готовые части не пересоздаются.
"""

import json
import os
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path

# --- КОНФИГУРАЦИЯ ---
REPO_ROOT = Path(__file__).resolve().parent
FRONTEND_DIR = REPO_ROOT / "frontend"
SRC_TAURI_DIR = FRONTEND_DIR / "src-tauri"
DB_PATH = REPO_ROOT / "streamxr" / "streamxr.db"
BUILD_LOG = REPO_ROOT / "BUILD_LOG.txt"
HANDOFF = REPO_ROOT / "HANDOFF.md"

CURRENT_STEP = "старт"


# --- УТИЛИТЫ ---
def log(msg: str, is_action: bool = True):
    ts = time.strftime("%H:%M:%S")
    prefix = "[ACTION]" if is_action else "[INFO ]"
    print(f"{prefix} {ts} | {msg}", flush=True)
    with open(BUILD_LOG, "a", encoding="utf-8") as f:
        f.write(f"[{ts}] {msg}\n")


HANDOFF_TEMPLATE = '# HANDOFF — StreamXR\n\nПоложить в `D:\\XR\\StreamXR\\HANDOFF.md` (файл в .gitignore). Прикладывать в начале новой сессии и писать «продолжай».\nСкрипт `auto_builder.py` при каждом запуске пересобирает этот файл, но раздел «Заметки сессии» в конце сохраняет.\n\n## Цель проекта\nНастольное приложение StreamXR: ИИ-помощник для разработки продуктов, презентаций, отчётов и видео-проморолика. Работает через MCP в Unreal Engine, Blender, Figma, Word, Excel, PowerPoint.\n- Выбор ИИ-провайдера и облачной модели через API. Показывать по модели: всего токенов, потрачено, осталось, когда сброс (отложено).\n- Локальная модель СТРИМ работает без интернета. Обучается на запросах пользователя и ответах облачных ИИ, помнит что сработало и что нет, как исправить, найти, восстановить.\n- Разработка только в `D:\\XR\\StreamXR` (инструменты, релизы, установщик .exe), подключено к git: https://github.com/KYDezign/StreamXR.git (логин KYDezign).\n- Установка .exe на диск C как обычное приложение (как Claude, Cursor).\n- Основа: `D:\\XR\\STREAM` (Python, большая архитектура; интерфейс в стиле старого СТРИМа) и `D:\\XR\\StreamWeb` (React, чат с GigaChat).\n- Прежний проект со всеми системами и UE-плагином: `D:\\XR\\ImpulsDigitalXR`.\n\n## Интерфейс\n- Сверху три режима: Разработка, Презентация, Монтаж («Монтаж» в самом конце, пока заглушка).\n- Вверху справа выбор ИИ-провайдера и модели, индикатор «ключ задан».\n- Боковая панель: логотип; «Проекты»; «Персонализация» (модель СТРИМ и уровень обучения, агенты, скиллы, коннекторы, плагины, редакторы, справочники); «Подключение» (GigaChat (Сбер), RouterAPI).\n- Только тёмная тема. Светлую не трогать.\n- Стиль как в старом СТРИМе: сейчас приближение по скриншоту (чёрно-серый, белая основная кнопка, пилюли, моно-заголовки капсом). Точный CSS из `D:\\XR\\STREAM\\code` не изучался: попросить файл стилей или палитру.\n\n## Правила\n- Порядок этапов: I (локальная модель СТРИМ, учится сразу), A, C, E, F, D, затем B, G, H, J. «Монтаж» в самом конце.\n- Приоритет коннекторов: Unreal Engine, Blender, Figma, PowerPoint (PowerPoint строго последним).\n- В проекте (код, коммиты, docs, установщик) не должно быть упоминаний, что он разработан ИИ.\n- Каждый скрипт в конце обновляет handoff.\n- Правила работы с кодом: AGENT_RULES.md (в корне, в .gitignore). Читать до первой правки: границы записи, безопасность, архитектура, порядок завершения работы.\n- Среда: Windows, PowerShell 5.1. У ассистента есть доступ к файлам разрешённых папок через инструмент files (блок tool). Команды из белого списка он запускает сам через shell_run (python ai_harness.py ..., verify_python.py, check_project.py, backlog.py, mistakes.py, cargo check); сборка релиза: python ai_harness.py build, каждый запуск подтверждает пользователь.\n- Бюджет: у пользователя закончились деньги на платные планы. Работаем в бесплатных рамках: без управления браузером и компьютером, без расписаний.\n\n## Стек и решения\n- Оболочка: Tauri v2 (Rust) + React на Vite. Идентификатор `com.streamxr.desktop`. Установщик NSIS в `D:\\XR\\StreamXR\\release`.\n- Python-часть из STREAM планируется как локальный сервис рядом с окном (MCP, поиск, учёт токенов, обучение СТРИМ). Не начата.\n- Стек StreamXR: Tauri v2 + React. Возврат графической оболочки на PySide6 не планируется. Python-модули опыта и Ollama сохраняются; QML не удаляется без проверки ссылок.\n- ИИ-провайдеры (Rust, `frontend/src-tauri/src/lib.rs`, ключи в хранилище Windows через keyring, не в проекте):\n  - GigaChat: OAuth `https://ngw.devices.sberbank.ru:9443/api/v2/oauth`, чат `https://api.giga.chat/v1/chat/completions`, scope `GIGACHAT_API_PERS` (B2B, CORP тоже поддержаны), галочка «Не проверять сертификаты». Модели (идентификаторы по документации Сбера): `GigaChat-3-Ultra` (физлицам в freemium), `GigaChat-2-Max`, `GigaChat-2-Pro`, `GigaChat-2` (это «GigaChat 2 Lite»; в документации явно не подписан Lite, проверяется кнопкой). Доступность моделей по тарифам в документации не найдена.\n  - RouterAPI: база `https://routerapi.ru/api/v1`, авторизация `Authorization: Bearer <ключ>`, формат OpenAI (`POST /chat/completions`, поля `model`, `messages`, ответ `choices[0].message.content`). Идентификаторы вида `разработчик/модель` из каталога routerapi.ru/models (в списке по умолчанию: `anthropic/claude-sonnet-5.5`, `deepseek/deepseek-v4-pro`, `openai/gpt-6.1-sol`, `google/gemini-2.5-flash`). Список моделей пользователя хранится в localStorage (`streamxr.routerModels`) и редактируется в форме. Эндпоинт `GET /models` (кнопка «Загрузить каталог») упомянут только на странице ошибок RouterAPI, формат не подтверждён. Коды: 401 ключ, 402 баланс, 403 модель недоступна, 429 лимит, 5xx сбой. GigaChat-моделей в видимом каталоге RouterAPI не найдено.\n  - Команды Tauri: `save_credentials`, `connection_status`, `clear_credentials`, `gigachat_chat`; `save_router_key`, `router_status`, `clear_router_key`, `router_chat`, `router_models`; `web_search`; MCP: `mcp_connect`, `mcp_disconnect`, `mcp_status`, `mcp_tools`, `mcp_call`.\n  - Ответ чата содержит `model` из ответа API, под сообщением показывается «провайдер · модель». По этому полю проверять, какая модель реально отвечает (слова самой модели о себе ненадёжны).\n- Форма «Подключение»: у каждого провайдера панель с ключом, а ниже таблица моделей с кнопкой «Проверить» (тест-запрос, статус и текст ошибки).\n- Поиск в интернете: команда `web_search` (DuckDuckGo HTML), переключатель под полем ввода. Разбор выдачи не проверен вживую.\n- Коннекторы: MCP-клиент в `src-tauri/src/mcp.rs` (stdio через `cmd /C` и HTTP). Карточки в `Персонализация → Коннекторы`: Blender `uvx blender-mcp` (нужны uv и аддон BlenderMCP, Connect), Figma HTTP `http://127.0.0.1:3845/mcp` (десктопная Figma, сервер Dev Mode MCP), Unreal Engine и PowerPoint: строка запуска пустая.\n- Ответы модели отображаются с разметкой (заголовки, списки, жирный, код).\n\n## Структура\n- `streamxr/streamxr.db` — SQLite (memory_stream, skills), `streamxr/kb`\n- `frontend/src/App.jsx`, `App.css` — интерфейс (источник правды, скрипт их не перезаписывает)\n- `frontend/src-tauri/` — Tauri v2: `Cargo.toml` (генерирует скрипт), `src/lib.rs`, `src/mcp.rs` (скрипт их не перезаписывает), `tauri.conf.json`, `capabilities`\n- `release/` — установщики; `BUILD_LOG.txt` — лог последнего запуска\n\n## Как обновлять\n1. Ассистент присылает `update.zip` (пути относительно `frontend`: `src/App.jsx`, `src/App.css`, `src-tauri/src/lib.rs`, `src-tauri/src/mcp.rs`) и `auto_builder.py`.\n2. Распаковать архив в `D:\\XR\\StreamXR\\frontend` с заменой, заменить `auto_builder.py`.\n3. `cd D:\\XR\\StreamXR` и `python auto_builder.py`. Rust-код ассистент скомпилировать у себя не может (нет сети), поэтому при ошибке сборки пользователь присылает текст ошибки. JSX ассистент проверяет esbuild.\n4. Ассистент читает исходники сам через инструмент files; bundle_StreamXR.md нужен только как запасной вариант (ключи в нём заменены на ***).\n5. Версия: auto_builder.py сам поднимает patch-версию в tauri.conf.json, package.json и Cargo.toml (bump_version, вызов внутри setup_tauri) и перед сборкой Rust спрашивает «Собрать? (да/нет)».\n6. Обновление на диске C: раздел «Персонализация → Обновление» (команды app_version, check_update, run_installer): ищет новый StreamXR_*_x64-setup.exe в папке release и запускает его. Запускается только .exe внутри release.\n\n## Проект ImpulsDigitalXR (по отчёту разведки 2026-11-08)\n- `D:\\XR\\ImpulsDigitalXR`: 11513 файлов, 9.1 ГБ. Корневой README описывает состав. Старые пути `D:\\XR\\AI_NPZ`, `ImpulseAgents`, `Assets`, `Blender` оставлены junction-ссылками. Рядом, но не внутри: `D:\\XR\\ImpulseDigitalTwin` (старый проект с git и CLAUDE.md).\n- Unreal Engine 5.8. Проекты: `AI_NPZ` (основной, цифровой двойник МНПЗ, карта `L2_MNPZ`), мастерские `Workshops\\UIKit_Dev`, `UIKit_Build_B`, `UIKit_Build_C` (разработка плагина `Kits\\ImpulseUIKit`, v0.4.0-dev). В проектах включены плагины ModelContextProtocol, EditorToolset, PythonScriptPlugin, EditorScriptingUtilities (у AI_NPZ ещё Terminal, VaRest, PixelStreaming2, OpenXR).\n- MCP для Unreal встроенный (плагин ModelContextProtocol), транспорт HTTP: AI_NPZ порт 8000, мастерские 8010 и выше. В `Workshops\\UIKit_Dev\\.mcp.json` сервер `unreal`, type http, url `http://localhost:8010/mcp`. Для AI_NPZ путь `/mcp` предположен по аналогии, не подтверждён. Отдельный MCP-сервер ставить не нужно, нужно открыть проект в редакторе. Клиент StreamXR (`mcp.rs`) HTTP поддерживает.\n- Правила работы с редактором UE (из README и TODO проекта): редактор один; записи через MCP строго по одной; перед записью остановить PIE; большие `write_graph_dsl` вешают редактор (HUD собирать по модулям); редактор не стартует при заблокированном экране Windows; перед удалением или переименованием ассетов копировать карту в `Saved/MapBackups`.\n- Инструменты проекта: Python для редактора в `AI_NPZ\\Scripts\\UE` (`uepy.py`, `ue.py`, `bpq.py`, `umg.py`, `build.py` и др.), Blender-скрипты в `AI_NPZ\\Blender\\scripts` (Blender 5.2), данные в `AI_NPZ\\Data` (AutomationML).\n- `ImpulseAgents` — плагин Claude Code: агенты orchestrator, knowledge-curator, ui-architect, ue-ui-builder, ue-blueprint-engineer, mnemo-builder, data-modeler, ue-scene-builder, qa-verifier и база знаний `kb\\` с навыками `ue-dsl`, `ui-kit`, `ue-scene`, `ue-qa`, `data-model`. Это прежний оркестратор, он работал через платный сервис.\n- СТРИМ (ImpulseDesk) уже существует: `ImpulseAgents\\desk` (PySide6/QML, порт 8765, `backend.py`, `app\\stream_chat.py`, `load_guard.py`, `BRIEF_STREAM_2.0.md`, запуск `start_stream.ps1` в корне). Ollama там уже используется. Дизайн-система Figma «СПЕКТР» (ссылки встречаются в файлах).\n- Предложение ассистента: StreamXR заменяет прежний оркестратор: навыки из `kb\\skills` подаются выбранной модели (GigaChat или RouterAPI) как инструкции, а инструменты UE, Blender, Figma приходят по MCP.\n\n## Процесс СТРИМ: чат с инструментами\nПользователь пишет обычный запрос выбранной модели и получает ответ. Если нужны файлы или программы, модель сама вызывает инструменты блоком с меткой tool и JSON-списком calls (текстовый протокол, не function calling); приложение выполняет вызовы и возвращает результаты, цикл до 10 раундов.\nРазрешения как у ассистента: чтение внутри разрешённых папок идёт сразу; обращение к новой папке вызывает вопрос в чате («Только читать / Читать и править / Отказать»); любое изменение или удаление подтверждается кнопкой (подтверждение открывает запись в папке). Для программ по MCP безопасными считаются инструменты с именами get/list/read/describe/find/search/query/inspect/view/show/fetch/count/check, остальное спрашивает.\nФильтр: из запроса убираются ключи, пароли, имя пользователя Windows. Наружу данные не уходят, кроме выбранной облачной модели: она видит то, что прочитала через инструменты.\nОбучение: каждый обмен (запрос, вызовы, решения, исходы) пишется в `journal.jsonl`; под ответом кнопки 👍/👎. Похожие прошлые случаи (3 удачных, 2 неудачных) подмешиваются в системный промпт автоматически. Случай без оценки считается удачным, если все вызовы прошли и ничего не отклонено.\nФайлы: `frontend/src/pipeline.js` (логика, тесты в Node пройдены), `agentChat.js` (цикл, проверен на имитации Tauri), `AskCard.jsx`, `FilesPanel.jsx`, `lib.rs` (журнал), `files.rs`. Старые `TaskCard.jsx` и `streamFlow.js` (карточки планов) убраны, их можно удалить из папки.\nРоли StreamXR находятся в agents/*.md и подмешиваются в системный промпт по запросу через pipeline.js. Это инструкции модели, а не самостоятельные фоновые процессы. Подключение прежних навыков и интерфейс управления агентами — отдельные задачи.\nПри отказе модели от инструментов приложение использует напоминание. Подтверждено пользователем: сборка 0.1.4; проверки Python и связок Rust/React; сборка Vite после B04; B04 отмечена пользователем проверенной в окне. Доступность каждой модели и поведение отдельных MCP-серверов проверяются отдельно.\n\n## Файловый коннектор\nОблачная модель получает инструменты `fs_roots`, `fs_list`, `fs_stat`, `fs_read`, `fs_search` (чтение), `fs_edit`, `fs_write`, `fs_mkdir` (изменение), `fs_delete` (в корзину приложения). Работает внутри приложения, без сервера и порта: `frontend/src-tauri/src/files.rs`, панель `frontend/src/FilesPanel.jsx` в `Персонализация → Коннекторы → Доступ к файлам`.\nПравила: только папки, которые пользователь добавил (у каждой режим «только чтение» или «запись»); путь проверяется после canonicalize, `..` и ссылки наружу запрещены; файлы с секретами (.env, ключи, сертификаты) не читаются и не пишутся; перед правкой копия в `fs_backups` папки данных приложения; аудит в `fs_audit.log`; риск шага (read/write/destructive) выставляет приложение, а не модель; содержимое прочитанных файлов уходит модели только по кнопке «Отправить результат модели».\nЧужая заготовка с Python-сервером FastAPI (порт 8765, `mcp_call_fs`) не используется: открытый порт без авторизации, заглушка в Rust, структура не совпадает с проектом.\n\n## Состояние сборки\n{state}\n\n## История сборок\n{history}\n\n## Что дальше (по порядку)\n1. Актуальную задачу выбирать по backlog.json и python backlog.py resume. Старая точка закрытой задачи не является указанием к повторной разработке.\n2. B08: отдельно проверить оставшиеся QML-файлы и ссылки на старую графическую оболочку. Без проверки ничего не удалять.\n3. B06: проверить изменения и подготовить коммит; B09/B10: проверить доступность моделей у провайдеров.\n4. B11: группы редакторов с собственными инструментами; затем безопасность и отбор инструментов MCP.\n5. Навыки прежнего проекта изучать по мере задач. Blender и Figma проверять отдельно; PowerPoint подключать последним среди основных коннекторов.\n6. Python-модули опыта и Ollama сохранять. Токены и монтаж отложены.\n\n{notes}\n'
def update_handoff(status: str):
    """Полностью пересобирает HANDOFF.md; история сборок сохраняется (последние 10)."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    history = []
    if HANDOFF.exists():
        try:
            old = HANDOFF.read_text(encoding="utf-8")
            if "## История сборок" in old:
                tail = old.split("## История сборок", 1)[1].split("\n## ", 1)[0]
                history = [l for l in tail.splitlines() if l.startswith("- ")]
        except OSError as e:
            log(f"⚠️ HANDOFF.md не прочитан (история сборок): {e}", is_action=False)
    notes = ""
    if HANDOFF.exists():
        try:
            old_text = HANDOFF.read_text(encoding="utf-8")
            if "## Заметки сессии" in old_text:
                block = old_text.split("## Заметки сессии", 1)[1]
                block = block.split("\n## ", 1)[0].rstrip()
                notes = "## Заметки сессии" + block
        except OSError as e:
            log(f"⚠️ HANDOFF.md не прочитан (заметки сессии): {e}", is_action=False)
    history.append(f"- {stamp}: {status} (этап: {CURRENT_STEP})")
    history = history[-10:]
    rel = REPO_ROOT / "release"
    installer = sorted(rel.glob("*.exe")) if rel.exists() else []
    state = "\n".join([
        f"- Последний запуск: {stamp}",
        f"- Статус: {status}",
        f"- Этап: {CURRENT_STEP}",
        f"- Установщик: {installer[-1] if installer else 'нет'}",
        f"- Лог: {BUILD_LOG}",
    ])
    text = HANDOFF_TEMPLATE.format(state=state, history="\n".join(history), notes=notes)
    try:
        HANDOFF.write_text(text, encoding="utf-8", newline="\n")
    except OSError as e:
        log(f"⚠️ HANDOFF.md не записан: {e}", is_action=False)


def fail(msg: str):
    log(f"❌ {msg}", is_action=False)
    update_handoff(f"ОШИБКА: {msg}")
    if "--yes" not in sys.argv[1:]:
        input("Нажмите Enter для выхода...")
    sys.exit(1)


def tool(name: str):
    """Полный путь к исполняемому файлу (npm -> npm.cmd на Windows)."""
    return shutil.which(name)


NO_CONSOLE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run(cmd: list, cwd: Path = REPO_ROOT, check: bool = True) -> int:
    exe = tool(cmd[0]) or cmd[0]
    full = [exe] + cmd[1:]
    log(f"Executing: {' '.join(cmd)}")
    proc = subprocess.Popen(
        full,
        cwd=str(cwd),
        text=True,
        encoding="utf-8",
        errors="replace",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        creationflags=NO_CONSOLE,
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.rstrip()
        if line:
            log(line, is_action=False)
    code = proc.wait()
    if check and code != 0:
        fail(f"Команда завершилась с кодом {code}: {' '.join(cmd)}")
    return code


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.name == "tauri.conf.json":
        try:
            data = json.loads(text)
            nsis = data.setdefault("bundle", {}).setdefault("windows", {}).setdefault("nsis", {})
            local = os.environ.get("LOCALAPPDATA")
            user_exe = Path(local) / "Programs" / "StreamXR" / "streamxr.exe" if local else None
            default_scope = "currentUser" if user_exe and user_exe.is_file() else "perMachine"
            scope = os.environ.get("STREAMXR_INSTALL_SCOPE", default_scope)
            if scope not in ("currentUser", "perMachine"):
                raise ValueError("Неизвестный режим установки StreamXR")
            nsis["installMode"] = scope
            nsis["installerIcon"] = "icons/icon.ico"
            nsis["uninstallerIcon"] = "icons/icon.ico"
            if scope == "currentUser":
                nsis["installerHooks"] = "./windows/current_user.nsh"
            else:
                nsis.pop("installerHooks", None)
            data["bundle"]["resources"] = {
                "icons/icon.ico": "resources/brand/stream-mark.ico",
                "../../tools/streamxr_mcp_http.cjs": "resources/mcp/streamxr_mcp_http.cjs",
                "../../tools/streamxr_mcp_server.js": "resources/mcp/streamxr_mcp_server.js",
                "../../tools/streamxr-watch/target/release/streamxr-watch.exe": "resources/mcp/streamxr-watch.exe",
                "../../figma-bridge/manifest.json": "resources/plugins/figma/manifest.json",
                "../../figma-bridge/code.js": "resources/plugins/figma/code.js",
                "../../figma-bridge/ui.html": "resources/plugins/figma/ui.html",
            }
            text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        except ValueError as e:
            raise ValueError(f"tauri.conf.json: не удалось настроить установку: {e}") from e
    path.write_text(text, encoding="utf-8", newline="\n")


def write_if_missing(path: Path, text: str):
    """Исходники интерфейса не трогаем, если они уже есть (источник правды — frontend/src)."""
    if path.exists():
        return
    write(path, text)


def make_png(path: Path, size: int = 512):
    """Простая PNG-иконка (однотонный квадрат) без внешних библиотек."""
    r, g, b = 32, 96, 220
    row = b"\x00" + bytes([r, g, b, 255]) * size
    raw = row * size

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9))
    png += chunk(b"IEND", b"")
    path.write_bytes(png)


# --- ФАЗА 1: СРЕДА ---
def check_environment():
    global CURRENT_STEP
    CURRENT_STEP = "проверка среды"
    log("🚀 STREAMXR AUTO-BUILDER STARTED")
    for exe, name in [("git", "Git"), ("node", "Node.js"), ("npm", "npm"), ("cargo", "Rust (cargo)")]:
        if not tool(exe):
            fail(f"{name} не найден в PATH.")
        log(f"✅ {name} найден.")
    # Tauri на Windows требует MSVC Build Tools; проверяем мягко
    if not tool("link"):
        log("⚠️  link.exe не найден в PATH. Если сборка Rust упадёт на линковке, "
            "установите «Visual Studio Build Tools» с компонентом «Разработка классических приложений на C++».",
            is_action=False)


def init_git():
    if not (REPO_ROOT / ".git").exists():
        run(["git", "init"])
        run(["git", "branch", "-M", "main"])
    gi = REPO_ROOT / ".gitignore"
    wanted = ["HANDOFF.md", "BUILD_LOG.txt", "frontend/node_modules/", "frontend/dist/",
              "frontend/src-tauri/target/", "frontend/src-tauri/gen/", "release/", "*.db"]
    have = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
    add = [w for w in wanted if w not in have]
    if add:
        with open(gi, "a", encoding="utf-8") as f:
            f.write("\n".join(add) + "\n")
    log("✅ Git репозиторий готов.")


# --- ФАЗА 2: PYTHON CORE ---
def generate_backend():
    global CURRENT_STEP
    CURRENT_STEP = "backend"
    log("Генерация архитектуры Python...")
    (REPO_ROOT / "streamxr" / "kb").mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS memory_stream (id INTEGER PRIMARY KEY, context TEXT, action TEXT, "
              "result TEXT, timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)")
    c.execute("CREATE TABLE IF NOT EXISTS skills (id INTEGER PRIMARY KEY, name TEXT, type TEXT, "
              "status TEXT, last_used DATETIME)")
    conn.commit()
    conn.close()
    log("✅ Backend готов.")


# --- ФАЗА 3: FRONTEND (Vite + React) ---
def setup_frontend():
    global CURRENT_STEP
    CURRENT_STEP = "frontend (Vite)"
    log("Настройка фронтенда...")
    FRONTEND_DIR.mkdir(parents=True, exist_ok=True)

    pkg = {
        "name": "streamxr-frontend",
        "private": True,
        "version": "0.1.0",
        "type": "module",
        "scripts": {
            "dev": "vite",
            "build": "vite build",
            "preview": "vite preview",
            "tauri": "tauri",
        },
    }
    pkg_path = FRONTEND_DIR / "package.json"
    if pkg_path.exists():
        try:
            old = json.loads(pkg_path.read_text(encoding="utf-8"))
            old.update({k: v for k, v in pkg.items() if k != "scripts"})
            old["scripts"] = {**old.get("scripts", {}), **pkg["scripts"]}
            pkg = old
        except json.JSONDecodeError as e:
            log(f"⚠️ package.json повреждён, будет перезаписан: {e}", is_action=False)
    write(pkg_path, json.dumps(pkg, indent=2, ensure_ascii=False))

    write_if_missing(FRONTEND_DIR / "index.html",
          '<!doctype html>\n<html lang="ru">\n<head>\n<meta charset="UTF-8" />\n'
          '<meta name="viewport" content="width=device-width, initial-scale=1.0" />\n'
          '<title>StreamXR</title>\n</head>\n<body>\n<div id="root"></div>\n'
          '<script type="module" src="/src/main.jsx"></script>\n</body>\n</html>\n')
    write_if_missing(FRONTEND_DIR / "src" / "main.jsx",
          "import React from 'react';\nimport ReactDOM from 'react-dom/client';\n"
          "import App from './App.jsx';\n\n"
          "ReactDOM.createRoot(document.getElementById('root')).render(<App />);\n")
    write_if_missing(FRONTEND_DIR / "src" / "App.jsx",
          "export default function App() {\n"
          "  return (\n"
          "    <div style={{ fontFamily: 'sans-serif', padding: 24 }}>\n"
          "      <h1>StreamXR</h1>\n"
          "      <p>Приложение запущено.</p>\n"
          "    </div>\n"
          "  );\n"
          "}\n")
    write_if_missing(FRONTEND_DIR / "vite.config.js",
          "import { defineConfig } from 'vite';\nimport react from '@vitejs/plugin-react';\n\n"
          "export default defineConfig({\n"
          "  plugins: [react()],\n"
          "  clearScreen: false,\n"
          "  server: { port: 5173, strictPort: true },\n"
          "});\n")

    if not (FRONTEND_DIR / "node_modules" / "vite").exists():
        run(["npm", "install", "react", "react-dom"], cwd=FRONTEND_DIR)
        run(["npm", "install", "--save-dev", "vite", "@vitejs/plugin-react"], cwd=FRONTEND_DIR)
    else:
        log("node_modules уже установлены (vite, react) — пропускаю.", is_action=False)

    if not (FRONTEND_DIR / "node_modules" / "@tauri-apps" / "cli").exists():
        run(["npm", "install", "@tauri-apps/api"], cwd=FRONTEND_DIR)
        run(["npm", "install", "--save-dev", "@tauri-apps/cli@^2"], cwd=FRONTEND_DIR)
    else:
        log("@tauri-apps/cli уже установлен — пропускаю.", is_action=False)

    log("Проверка сборки фронтенда (vite build)...")
    run(["npm", "run", "build"], cwd=FRONTEND_DIR)
    log("✅ Frontend готов.")


# --- ФАЗА 4: TAURI v2 (вручную) ---
def setup_tauri():
    global CURRENT_STEP
    CURRENT_STEP = "Tauri (ручная структура)"
    log("Создание структуры Tauri v2...")
    SRC_TAURI_DIR.mkdir(parents=True, exist_ok=True)

    write(SRC_TAURI_DIR / "Cargo.toml",
          '[package]\nname = "streamxr"\nversion = "0.1.0"\nedition = "2021"\n\n'
          '[lib]\nname = "streamxr_lib"\ncrate-type = ["staticlib", "cdylib", "rlib"]\n\n'
          '[build-dependencies]\ntauri-build = { version = "2", features = [] }\n\n'
          '[dependencies]\ntauri = { version = "2", features = [] }\n'
          'serde = { version = "1", features = ["derive"] }\nserde_json = "1"\n'
          'reqwest = { version = "0.12", features = ["json"] }\n'
          'sha2 = "0.10"\n'
          'uuid = { version = "1", features = ["v4"] }\n'
          'tempfile = "3"\n'
          'keyring = { version = "3", features = ["windows-native"] }\n'
          'regex = "1"\nurlencoding = "2"\n'
          'base64 = "0.22"\nscreenshots = "0.8"\nimage = "0.24"\n'
          'tokio = { version = "1", features = ["process", "io-util", "sync", "time", "rt"] }\n\n'
          "[target.'cfg(windows)'.dependencies]\n"
          'webview2-com = "0.39.1"\n'
          'windows = { version = "0.62.2", features = [\n'
          '    "Win32_Foundation",\n'
          '    "Win32_Graphics_Dwm",\n'
          '    "Win32_System_Com",\n'
          '    "Win32_System_Ole",\n'
          '    "Win32_System_Threading",\n'
          '    "Win32_System_Variant",\n'
          '    "Win32_UI_Accessibility",\n'
          '    "Win32_UI_Input_KeyboardAndMouse",\n'
          '    "Win32_UI_WindowsAndMessaging",\n'
          '] }\n')
    write(SRC_TAURI_DIR / "build.rs", "fn main() {\n    tauri_build::build()\n}\n")
    write(SRC_TAURI_DIR / "src" / "main.rs",
          '#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]\n\n'
          "fn main() {\n    streamxr_lib::run()\n}\n")
    write_if_missing(SRC_TAURI_DIR / "src" / "lib.rs",
          "#[cfg_attr(mobile, tauri::mobile_entry_point)]\n"
          "pub fn run() {\n"
          "    tauri::Builder::default()\n"
          "        .run(tauri::generate_context!())\n"
          '        .expect("error while running StreamXR");\n'
          "}\n")
    write(SRC_TAURI_DIR / "capabilities" / "default.json",
          json.dumps({
              "$schema": "../gen/schemas/desktop-schema.json",
              "identifier": "default",
              "description": "Основные права окон StreamXR",
              "windows": ["main", "work-observer"],
              "permissions": ["core:default"],
          }, indent=2))

    # Иконки: исходный PNG -> `tauri icon` генерирует icon.ico и остальные
    icons_dir = SRC_TAURI_DIR / "icons"
    if not (icons_dir / "icon.ico").exists():
        icons_dir.mkdir(exist_ok=True)
        src_png = FRONTEND_DIR / "app-icon.png"
        if not src_png.exists():
            make_png(src_png)
        run(["npm", "run", "tauri", "--", "icon", str(src_png)], cwd=FRONTEND_DIR)

    # Версию поднимаем здесь: в conf ниже она попадает уже новой.
    version = bump_version()

    # В Tauri v2 окна и безопасность лежат внутри "app"
    conf = {
        "$schema": "https://schema.tauri.app/config/2",
        "productName": "StreamXR",
        "version": version,
        "identifier": "com.streamxr.desktop",
        "build": {
            "frontendDist": "../dist",
            "devUrl": "http://localhost:5173",
            "beforeDevCommand": "npm run dev",
            "beforeBuildCommand": "npm run build",
        },
        "app": {
            "windows": [
                {"label": "main", "title": "StreamXR", "width": 1100, "height": 750, "decorations": False}
            ],
            "security": {"csp": None},
        },
        "bundle": {
            "active": True,
            "targets": ["nsis"],
            "useLocalToolsDir": True,
            "icon": [
                "icons/32x32.png",
                "icons/128x128.png",
                "icons/128x128@2x.png",
                "icons/icon.icns",
                "icons/icon.ico",
            ],
        },
    }
    write(SRC_TAURI_DIR / "tauri.conf.json", json.dumps(conf, indent=2))
    log("✅ Структура Tauri готова.")


def bump_version() -> str:
    """Поднимает patch-версию и пишет её в tauri.conf.json, Cargo.toml, package.json."""
    conf_path = SRC_TAURI_DIR / "tauri.conf.json"
    current = "0.1.0"
    if conf_path.exists():
        try:
            current = json.loads(conf_path.read_text(encoding="utf-8")).get("version", current)
        except (ValueError, OSError) as e:
            log(f"⚠️ версия из tauri.conf.json не прочитана, остаётся {current}: {e}", is_action=False)
    parts = [int(x) for x in str(current).split(".")[:3]]
    while len(parts) < 3:
        parts.append(0)
    from sx_delivery import next_version
    new = next_version(".".join(map(str, parts)), os.environ.get("STREAMXR_RELEASE_KIND", "patch"))

    cargo = SRC_TAURI_DIR / "Cargo.toml"
    if cargo.exists():
        lines = cargo.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if line.strip().startswith("version") and '"' in line:
                lines[i] = f'version = "{new}"'
                break
        cargo.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    pkg_path = FRONTEND_DIR / "package.json"
    if pkg_path.exists():
        try:
            pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
            pkg["version"] = new
            pkg_path.write_text(json.dumps(pkg, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")
        except (ValueError, OSError) as e:
            log(f"⚠️ версия в package.json не обновлена: {e}", is_action=False)

    log(f"Версия: {current} → {new}")
    return new


def build_tauri():
    global CURRENT_STEP
    CURRENT_STEP = "сборка Tauri (Rust)"
    log("🔨 Сборка Tauri. Первый раз это 10–20 минут, окно не закрывайте.")
    run(["npm", "run", "tauri", "--", "build", "--ci"], cwd=FRONTEND_DIR)
    log("🎉 BUILD SUCCESS!")


# --- ФАЗА 5: РЕЛИЗ ---
def installer_name(version):
    return f"StreamXR_{version}_x64-setup.exe"


def publish_installer(installer):
    release_dir = REPO_ROOT / "release"
    release_dir.mkdir(exist_ok=True)
    destination = release_dir / installer.name
    with tempfile.NamedTemporaryFile(dir=release_dir, suffix=".tmp", delete=False) as pending:
        pending_path = Path(pending.name)
    try:
        shutil.copy2(installer, pending_path)
        pending_path.replace(destination)
    finally:
        pending_path.unlink(missing_ok=True)
    log(f"✅ Установщик: {destination}")


def collect_release(publish=True):
    global CURRENT_STEP
    CURRENT_STEP = "релиз"
    bundle = SRC_TAURI_DIR / "target" / "release" / "bundle" / "nsis"
    config = SRC_TAURI_DIR / "tauri.conf.json"
    version = json.loads(config.read_text(encoding="utf-8"))["version"]
    installer = bundle / installer_name(version)
    if not installer.is_file() or not installer.stat().st_size:
        fail(f"Установщик текущей версии не найден: {installer}")
    if publish:
        publish_installer(installer)

    app_exe = SRC_TAURI_DIR / "target" / "release" / "streamxr.exe"
    if app_exe.exists():
        log(f"✅ Запускаемый файл без установки: {app_exe}")


if __name__ == "__main__":
    REPO_ROOT.mkdir(parents=True, exist_ok=True)
    if BUILD_LOG.exists():
        BUILD_LOG.unlink()
    check_environment()
    run(["cargo", "build", "--release", "--locked"], cwd=REPO_ROOT / "tools" / "streamxr-watch")
    init_git()
    generate_backend()
    setup_frontend()
    setup_tauri()
    if subprocess.run([sys.executable, "core_knowledge.py", "build"], cwd=str(REPO_ROOT), stdin=subprocess.DEVNULL, creationflags=NO_CONSOLE).returncode != 0:
        fail("Не удалось собрать встроенные материалы из репозитория")
    for checker in ("verify_python.py", "check_project.py"):
        if (REPO_ROOT / checker).exists():
            args = ["--no-build"] if checker == "check_project.py" else []
            if subprocess.run([sys.executable, checker, *args], cwd=str(REPO_ROOT), stdin=subprocess.DEVNULL, creationflags=NO_CONSOLE).returncode != 0:
                fail(f"Контролёр не пропустил установку: {checker}")
    log("Исходники готовы, контролёр пропустил. Дальше сборка установщика (Rust, 1-2 минуты).", is_action=False)
    answer = "да" if "--yes" in sys.argv[1:] else input("Собрать? (да/нет): ").strip().lower()
    if answer not in ("да", "д", "yes", "y"):
        log("Сборка отменена пользователем. Версия в файлах осталась новой.", is_action=False)
        update_handoff("ОТМЕНА: сборка не запускалась")
        input("Нажмите Enter для выхода...")
        sys.exit(0)
    build_tauri()
    collect_release(publish="--stage-only" not in sys.argv[1:])
    CURRENT_STEP = "завершено"
    update_handoff("УСПЕХ")
    log("🏁 BUILD PROCESS FINISHED.")
    if "--yes" not in sys.argv[1:]:
        input("Нажмите Enter для выхода...")
