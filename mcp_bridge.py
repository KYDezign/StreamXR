#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Мост StreamXR <-> MCP-клиент v2: чтение проекта + поручения СТРИМу.

  python mcp_bridge.py            -> папки очереди + сервер v2 + проверка + JSON
  python mcp_bridge.py --probe    -> состояние очереди и heartbeat
  python mcp_bridge.py --remove   -> убрать сервер и конфиг
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from repo_root import repository_root
ROOT = repository_root()
SERVER = ROOT / "tools" / "streamxr_mcp_server.js"
CONFIG = ROOT / "mcp_qwen.json"
installed_profile = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/StreamXR/data/profile"
PROFILE = (Path(os.environ["STREAMXR_DATA_DIR"]) if os.environ.get("STREAMXR_DATA_DIR")
           else installed_profile if (installed_profile / "stream-core").is_dir()
           else Path(os.environ.get("APPDATA", "")) / "com.streamxr.desktop")
BRIDGE = PROFILE / "stream-core" / "mcp"
NOTES = []

def run(cmd, cwd=None, timeout=300):
    try:
        line = subprocess.list2cmdline(cmd) if isinstance(cmd, list) and os.name == "nt" else cmd
        proc = subprocess.run(line, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, shell=isinstance(line, str))
        return proc.returncode == 0, (proc.stdout + proc.stderr)
    except (OSError, subprocess.SubprocessError) as err:
        NOTES.append(str(err))
        return False, str(err)


def make_dirs():
    made = []
    for sub in ("", "inbox", "active", "results"):
        target = BRIDGE / sub if sub else BRIDGE
        if not target.exists():
            target.mkdir(parents=True, exist_ok=True)
            made.append(str(target))
    return made


def install():
    node = shutil.which("node")
    if not node:
        print("  Node.js не найден в PATH")
        return False
    if not SERVER.is_file():
        print("  Не найден штатный MCP-сервер:", SERVER)
        return False
    ok, out = run([node, "--check", str(SERVER)])
    print("  синтаксис сервера:", "OK" if ok else "FAIL " + out[-300:])
    if not ok:
        return False
    payload = {"mcpServers": {"streamxr": {
        "command": "node", "args": [str(SERVER).replace("\\", "/")]}}}
    CONFIG.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("  сервер:", SERVER)
    print("  конфиг:", CONFIG)
    print("\n== JSON ДЛЯ КЛИЕНТА ==")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return True


def smoke():
    node = shutil.which("node")
    if not node:
        return
    request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n"
    try:
        proc = subprocess.run([node, str(SERVER)], input=request, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.SubprocessError) as err:
        NOTES.append(str(err))
        return
    names = []
    for chunk in proc.stdout.splitlines():
        try:
            row = json.loads(chunk)
        except ValueError:
            continue
        for tool in (row.get("result") or {}).get("tools", []):
            names.append(tool.get("name"))
    print("  смоук-тест tools/list:", ", ".join(names) if names else "нет ответа")


def probe():
    print("\n== ОЧЕРЕДЬ ==")
    print("  путь:", BRIDGE)
    for sub in ("inbox", "active", "results"):
        folder = BRIDGE / sub
        items = sorted(folder.glob("*.json")) if folder.exists() else []
        print("  " + sub + ":", len(items))
        for item in items[-5:]:
            print("    ", item.name)
    heart = BRIDGE / "desktop.json"
    if heart.exists():
        try:
            data = json.loads(heart.read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            NOTES.append(str(err))
            data = {}
        print("  heartbeat: проект=" + str(data.get("project")) +
              " готов=" + str(data.get("ready")) +
              " версия=" + str(data.get("version")))
    else:
        print("  heartbeat нет — открой StreamXR и выбери проект")
    live = PROFILE / "stream-core" / "projects" / "streamxr" / "backlog.json"
    print("  живой бэклог:", live, "существует" if live.exists() else "нет")


def selfcheck():
    ok, out = run([sys.executable, "verify_python.py"], cwd=ROOT, timeout=600)
    mine = [row for row in out.splitlines() if "mcp_bridge.py" in row]
    print("  verify_python:", "OK" if ok else "FAIL")
    for row in mine:
        print("   ", row)


def remove():
    if CONFIG.exists():
        CONFIG.unlink()
        print("  Удалена конфигурация:", CONFIG)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--remove", action="store_true")
    args = parser.parse_args()
    print("Мост StreamXR ↔ MCP-клиент v2 |", ROOT)
    if args.remove:
        remove()
        return
    if args.probe:
        probe()
        return
    print("\n== ОЧЕРЕДЬ ==")
    made = make_dirs()
    print("  создано:", ", ".join(made) if made else "папки уже есть")
    print("\n== УСТАНОВКА ==")
    if install():
        smoke()
    print("\n== КОНТРОЛЁР ==")
    selfcheck()
    print("\n== ДАЛЬШЕ ==")
    print("  1) Qwen → Настройки → MCP → Добавить с использованием JSON → JSON выше")
    print("  2) открой StreamXR, выбери проект StreamXR (приложение пишет heartbeat)")
    print("  3) в чате Qwen: попроси sx_desktop, затем sx_submit с задачей и sx_result")
    if NOTES:
        print("Замечания:", len(NOTES))


if __name__ == "__main__":
    main()