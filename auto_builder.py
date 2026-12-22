r"""
StreamXR auto-builder (ручная сборка Tauri v2, без `tauri init`).
Запуск из корня репозитория:  python auto_builder.py
Скрипт можно запускать повторно: готовые части не пересоздаются.
"""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from scripts import version_sync

# --- КОНФИГУРАЦИЯ ---
from repo_root import repository_root
REPO_ROOT = repository_root()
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


HANDOFF_TEMPLATE = """# StreamXR · передача сборки

## Состояние сборки

{state}

## История сборок

{history}

## Как продолжить

Проверьте VERSION командой python scripts/version_sync.py --check.
Сводка по исходникам находится в docs/VERIFIED.md.
Сведения об установленной копии и проверке в окне фиксируйте отдельно.

{notes}
"""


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
    path.write_text(text, encoding="utf-8", newline="\n")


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
    manifest = FRONTEND_DIR / "package.json"
    if not manifest.is_file() or not (FRONTEND_DIR / "package-lock.json").is_file():
        fail("В рабочей копии отсутствуют манифесты frontend. Восстановите их из Git.")
    if not all((FRONTEND_DIR / "node_modules" / pkg).exists() for pkg in ("vite", "@tauri-apps/cli", "react")):
        run(["npm", "ci"], cwd=FRONTEND_DIR)


def setup_tauri():
    global CURRENT_STEP
    CURRENT_STEP = "конфигурация Tauri"
    config = SRC_TAURI_DIR / "tauri.conf.json"
    version_sync.check(FRONTEND_DIR.parent)
    conf = json.loads(config.read_text(encoding="utf-8"))
    nsis = conf["bundle"]["windows"]["nsis"]
    scope = os.environ.get("STREAMXR_INSTALL_SCOPE", nsis["installMode"])
    if scope not in ("currentUser", "perMachine"):
        fail("Неизвестный режим установки StreamXR")
    nsis["installMode"] = scope
    if scope == "currentUser":
        nsis["installerHooks"] = "./windows/current_user.nsh"
    else:
        nsis.pop("installerHooks", None)
    write(config, json.dumps(conf, ensure_ascii=False, indent=2) + "\n")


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
    run([sys.executable, "scripts/stream_release.py", "verify"], cwd=REPO_ROOT)
    CURRENT_STEP = "релиз"
    target = Path(os.environ.get("CARGO_TARGET_DIR", SRC_TAURI_DIR / "target"))
    if not target.is_absolute():
        target = FRONTEND_DIR / target
    bundle = target / "release" / "bundle" / "nsis"
    version = version_sync.check(REPO_ROOT)["VERSION"]
    installer = bundle / installer_name(version)
    if not installer.is_file() or not installer.stat().st_size:
        fail(f"Установщик текущей версии не найден: {installer}")
    if publish:
        publish_installer(installer)

    app_exe = target / "release" / "streamxr.exe"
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
