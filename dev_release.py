# -*- coding: utf-8 -*-
r"""B42: автоматический релизный контур StreamXR.
Шаги: проверки Python -> auto_builder (автоответ «да») -> тест-запуск собранного
frontend\src-tauri\target\release\StreamXR.exe -> release\LATEST.json.
Тест-запуск идёт с отдельным профилем WebView2 (своя папка localStorage), основное окно не затрагивается.
Запуск: python dev_release.py   (из чата — через shell_run, идёт в фоне, лог logs\dev_release.log)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from auto_builder import NO_CONSOLE, installer_name
from scripts import version_sync

ROOT = Path(__file__).resolve().parent
TARGET = Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "frontend" / "src-tauri" / "target"))
if not TARGET.is_absolute():
    TARGET = ROOT / "frontend" / TARGET
EXE = TARGET / "release" / "StreamXR.exe"
RELEASE = ROOT / "release"
CONF = ROOT / "frontend" / "src-tauri" / "tauri.conf.json"


def run(cmd, cwd=ROOT, timeout=3000):
    print(">>> " + " ".join(str(c) for c in cmd), flush=True)
    p = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         encoding="utf-8", errors="replace", creationflags=NO_CONSOLE,
                         env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"))
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        print("СТОП: превышено время выполнения команды.")
        return 1
    tail = (out or "").splitlines()[-40:]
    print("\n".join(tail) if tail else "(без вывода)", flush=True)
    return p.returncode


def recover_nsis():
    """Повторяет упаковку при ошибке запуска 32-битного NSIS."""
    log = ROOT / "BUILD_LOG.txt"
    if not log.exists() or "os error 623" not in log.read_text(encoding="utf-8", errors="replace"):
        return False
    compiler_dir = Path.home() / "AppData" / "Local" / "tauri" / "NSIS"
    if not (compiler_dir / "Bin" / "makensis.exe").is_file():
        compiler_dir = Path(os.environ.get("LOCALAPPDATA", "")) / "tauri" / "NSIS"
    compiler = compiler_dir / "Bin" / "makensis.exe"
    script = EXE.parent / "nsis" / "x64" / "installer.nsi"
    if not compiler.is_file() or not script.is_file():
        return False
    # Используем только нативный 64-битный компилятор из локального кэша.
    import struct
    with compiler.open("rb") as binary:
        binary.seek(60)
        offset = struct.unpack("<I", binary.read(4))[0]
        binary.seek(offset + 4)
        if binary.read(2) != b"\x64\x86":
            return False
    env = dict(os.environ, NSISDIR=str(compiler_dir))
    result = subprocess.run(
        [str(compiler), "-INPUTCHARSET", "UTF8", "-OUTPUTCHARSET", "UTF8",
         "-V2", "-XTarget x86-unicode", str(script)],
        cwd=script.parent, env=env, creationflags=NO_CONSOLE, timeout=300,
    )
    output = script.parent / "nsis-output.exe"
    if result.returncode != 0 or not output.is_file():
        return False
    version = version_sync.check(ROOT)["VERSION"]
    target = EXE.parent / "bundle" / "nsis" / installer_name(version)
    shutil.copy2(output, target)
    print("NSIS: упаковка нативным 64-битным компилятором завершена.", flush=True)
    return True


def build_and_test():
    if run([sys.executable, "scripts/version_sync.py", "--check"]) != 0:
        return 1
    run([sys.executable, "repo_hygiene.py", "--brief"])  # B43: только предупреждение
    if run([sys.executable, "mistakes.py", "check"]) != 0:
        print("СТОП: найдены известные ошибки кода (список выше), релиз не собран.")
        return 1
    package_built = sys.argv[1:] == ["--package-built"]
    if sys.argv[1:] and not package_built:
        print("Запуск: python dev_release.py [--package-built]")
        return 2
    if not package_built and run([sys.executable, "auto_builder.py", "--stage-only", "--yes"]) != 0:
        if not recover_nsis():
            run([sys.executable, "mistakes.py", "learn", "BUILD_LOG.txt"])
            print("СТОП: сборка не прошла.")
            return 1
    if not EXE.exists():
        print("СТОП: нет собранного exe: " + str(EXE))
        return 1
    config = json.loads(CONF.read_text(encoding="utf-8-sig"))
    version = version_sync.check(ROOT)["VERSION"]
    if package_built:
        file_version = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "(Get-Item -LiteralPath $env:STREAMXR_BUILD_EXE).VersionInfo.FileVersion"],
            env=dict(os.environ, STREAMXR_BUILD_EXE=str(EXE)),
            capture_output=True, text=True, timeout=15, creationflags=NO_CONSOLE,
        )
        if file_version.returncode != 0 or file_version.stdout.strip() != version:
            print("СТОП: версия собранного приложения не совпадает с конфигурацией.")
            return 1
        npm = shutil.which("npm.cmd") or shutil.which("npm")
        if not npm or run([npm, "run", "tauri", "--", "build", "--bundles", "nsis", "--ci"], cwd=ROOT / "frontend") != 0:
            print("СТОП: упаковка NSIS не завершилась.")
            return 1
    installer = EXE.parent / "bundle" / "nsis" / installer_name(version)
    if not installer.is_file():
        print("СТОП: не собран установщик версии " + version)
        return 1
    if run([sys.executable, "scripts/stream_release.py", "verify"]) != 0:
        print("СТОП: состав выпуска расходится с исходниками.")
        return 1
    if not smoke_test():
        return 1
    from sx_delivery import publish_verified_release
    scope = config["bundle"]["windows"]["nsis"]["installMode"]
    if scope == "currentUser" and os.environ.get("LOCALAPPDATA"):
        installation = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "StreamXR"
        if (installation / "StreamXR.exe").is_file():
            publish_verified_release(installation / "data" / "updates", installer, version, scope=scope)
    publish_verified_release(RELEASE, installer, version, scope=scope)
    print("Релиз готов: " + version + " собран и проверен в тестовом запуске.")
    return 0


def smoke_test():
    version = version_sync.check(ROOT)["VERSION"]
    with tempfile.TemporaryDirectory(prefix="streamxr_devtest_", ignore_cleanup_errors=True) as tmp:
        webview = Path(tmp) / "webview"
        bridge = Path(tmp) / "data" / "stream-core" / "mcp"
        bridge.mkdir(parents=True)
        env = dict(os.environ, WEBVIEW2_USER_DATA_FOLDER=str(webview),
                   STREAMXR_PROFILE="devtest", STREAMXR_DATA_DIR=str(Path(tmp) / "data"))
        server = EXE.parent / "resources" / "mcp" / "streamxr_mcp_server.js"
        request = {"jsonrpc":"2.0", "id":1, "method":"tools/list"}
        reply = subprocess.run(["node", str(server)], input=json.dumps(request) + "\n", env=env,
                               capture_output=True, encoding="utf8", timeout=15, creationflags=NO_CONSOLE)
        if reply.returncode:
            print("СТОП: комплектный сервер MCP не запустился. " + reply.stderr[:600], flush=True)
            return False
        catalog = json.loads(reply.stdout).get("result", {}).get("tools", [])
        if not {"sx_submit", "sx_result"} <= {tool.get("name") for tool in catalog}:
            print("СТОП: сервер MCP не подтвердил команды отправки и получения поручений.", flush=True)
            return False
        print(">>> тест-запуск " + str(EXE), flush=True)
        proc = subprocess.Popen([str(EXE)], env=env, cwd=EXE.parent, creationflags=NO_CONSOLE)
        try:
            deadline = time.monotonic() + 35
            while proc.poll() is None and time.monotonic() < deadline:
                try:
                    status = json.loads((bridge / "desktop.json").read_text(encoding="utf-8"))
                    if status.get("version") == version and status.get("actionsReady"):
                        print("Проверено живое подключение MCP в тестовом профиле.", flush=True)
                        return True
                except (OSError, ValueError):
                    pass
                time.sleep(1)
            print("СТОП: тестовый StreamXR не подтвердил готовность MCP.", flush=True)
            return False
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)
                time.sleep(2)  # WebView2 освобождает файлы тестового профиля после выхода приложения.


def main():
    log_dir = ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    if os.name != "nt":
        return build_and_test()

    import msvcrt
    with (log_dir / "dev_release.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            print("Сборка уже выполняется. Смотрите текущий лог релиза.")
            return 0
        return build_and_test()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        print(f"СТОП: {error}")
        sys.exit(1)
