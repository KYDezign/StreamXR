# -*- coding: utf-8 -*-
r"""B42: автоматический релизный контур StreamXR.
Шаги: проверки Python -> auto_builder (автоответ «да») -> тест-запуск собранного
frontend\src-tauri\target\release\StreamXR.exe -> release\LATEST.json.
Тест-запуск идёт с отдельным профилем WebView2 (своя папка localStorage), основное окно не затрагивается.
Запуск: python dev_release.py   (из чата — через shell_run, идёт в фоне, лог logs\dev_release.log)
"""
import glob
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXE = ROOT / "frontend" / "src-tauri" / "target" / "release" / "StreamXR.exe"
RELEASE = ROOT / "release"
CONF = ROOT / "frontend" / "src-tauri" / "tauri.conf.json"


def run(cmd, feed=None, timeout=3000):
    print(">>> " + " ".join(str(c) for c in cmd), flush=True)
    p = subprocess.Popen(cmd, cwd=str(ROOT), stdin=subprocess.PIPE if feed is not None else subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         encoding="utf-8", errors="replace")
    out, _ = p.communicate(feed, timeout=timeout)
    tail = (out or "").splitlines()[-40:]
    print("\n".join(tail) if tail else "(без вывода)", flush=True)
    return p.returncode


def main():
    run([sys.executable, "repo_hygiene.py", "--brief"])  # B43: только предупреждение
    if run([sys.executable, "mistakes.py", "check"]) != 0:
        print("СТОП: найдены известные ошибки кода (список выше), релиз не собран.")
        return 1
    for script in ("verify_python.py", "check_project.py"):
        if run([sys.executable, script]) != 0:
            print("СТОП: проверки не прошли, релиз не собран.")
            return 1
    if run([sys.executable, "auto_builder.py"], feed="да\n" + "\n" * 6) != 0:
        run([sys.executable, "mistakes.py", "learn", "BUILD_LOG.txt"])
        print("СТОП: сборка не прошла.")
        return 1
    if not EXE.exists():
        print("СТОП: нет собранного exe: " + str(EXE))
        return 1
    version = json.loads(CONF.read_text(encoding="utf-8-sig"))["version"]
    if not glob.glob(str(RELEASE / ("StreamXR_" + version + "_*.exe"))):
        print("СТОП: в release нет установщика версии " + version)
        return 1
    tmp = tempfile.mkdtemp(prefix="streamxr_devtest_")
    env = dict(os.environ, WEBVIEW2_USER_DATA_FOLDER=tmp, STREAMXR_PROFILE="devtest", STREAMXR_DATA_DIR=tmp)
    print(">>> тест-запуск " + str(EXE) + " (профиль WebView2: " + tmp + ")", flush=True)
    proc = subprocess.Popen([str(EXE)], env=env, cwd=str(EXE.parent))
    time.sleep(12)
    alive = proc.poll() is None
    if alive:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    webview_ok = any(Path(tmp).iterdir())
    if not alive or not webview_ok:
        print("СТОП: тест-запуск не прошёл (окно живо=" + str(alive) + ", WebView2 создал профиль=" + str(webview_ok) + ").")
        return 1
    RELEASE.mkdir(parents=True, exist_ok=True)
    note = {"version": version, "tested": True, "ts": time.strftime("%Y-%m-%d %H:%M:%S")}
    (RELEASE / "LATEST.json").write_text(json.dumps(note, ensure_ascii=False, indent=1), encoding="utf-8")
    print("УСПЕХ: релиз " + version + " собран и проверен в тест-запуске.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
