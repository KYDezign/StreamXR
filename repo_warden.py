#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка команды git fetch через агента StreamXR.
  python repo_warden.py          простой запрос: одна команда git fetch
"""
import os
import re
import sys
import json
import time
import shutil
import argparse
import subprocess
import urllib.request
from pathlib import Path
from datetime import datetime

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError) as error:
    print("консоль без utf-8:", error)

ROOT = Path(__file__).resolve().parent
APPDATA = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
PROFILE = Path(os.environ.get("STREAMXR_DATA_DIR") or (APPDATA / "com.streamxr.desktop"))
LIVE = PROFILE / "stream-core" / "mcp"
COMSPEC = os.environ.get("COMSPEC", "cmd.exe")
PORTS = (8766, 8765)
PORT = None
SESSION = None
PROJECT = "StreamXR"


def say(message=""):
    print(message, flush=True)


def run(args, timeout=300):
    try:
        proc = subprocess.run(args, cwd=str(ROOT), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout,
                              stdin=subprocess.DEVNULL)
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except subprocess.TimeoutExpired as error:
        return 124, "", "таймаут: " + str(error)
    except OSError as error:
        return 1, "", "запуск не удался: " + str(error)


def find_port():
    global PORT
    for port in PORTS:
        try:
            with urllib.request.urlopen("http://127.0.0.1:" + str(port) + "/health", timeout=3) as reply:
                info = json.loads(reply.read().decode("utf-8", "replace"))
        except (OSError, ValueError) as error:
            say("  порт " + str(port) + ": " + str(error))
            continue
        if info.get("ok"):
            PORT = port
            return info
    return None


def parse_body(raw):
    text = raw.strip()
    if not text:
        return {}
    if text.startswith("{") or text.startswith("["):
        try:
            return json.loads(text)
        except ValueError as error:
            say("JSON не разобран: " + str(error))
            return {}
    chunks = []
    for line in text.split("\n"):
        clean = line.rstrip("\r")
        if clean.startswith("data:"):
            chunks.append(clean[5:].strip())
    if not chunks:
        return {}
    try:
        return json.loads("\n".join(chunks))
    except ValueError as error:
        say("SSE не разобран: " + str(error))
        return {}


def post(method, params=None, notify=False, timeout=240):
    global SESSION
    payload = {"jsonrpc": "2.0", "method": method}
    if not notify:
        payload["id"] = int(time.time() * 1000) % 1000000
    if params is not None:
        payload["params"] = params
    headers = {"Content-Type": "application/json",
               "Accept": "application/json, text/event-stream"}
    if SESSION:
        headers["Mcp-Session-Id"] = SESSION
    request = urllib.request.Request("http://127.0.0.1:" + str(PORT) + "/mcp",
                                     data=json.dumps(payload).encode(), headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        raw = reply.read().decode("utf-8", "replace")
        got = reply.headers.get("Mcp-Session-Id")
        if got:
            SESSION = got
    return parse_body(raw)


def simple_test():
    say("=== Простой запрос: одна команда git fetch ===")
    if not find_port():
        say("  мост недоступен")
        return
    post("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                        "clientInfo": {"name": "repo-warden", "version": "1"}})
    post("notifications/initialized", notify=True)

    request = "Выполни команду git fetch через shell_run."
    say("  запрос: " + request)

    data = post("tools/call", {"name": "sx_submit",
                               "arguments": {"request": request, "project": PROJECT}})
    result = data.get("result") or {}
    body = ""
    for item in result.get("content") or []:
        if item.get("type") == "text":
            body += item.get("text", "")

    say("  ответ: " + body[:500])
    match = re.search(r"\b([0-9a-f]{16,})\b", body)
    if not match:
        say("  id не распознан")
        return

    path = LIVE / "results" / (match.group(1) + ".json")
    for step in range(180):
        if path.exists():
            try:
                payload = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            except (OSError, ValueError) as error:
                say("  не разобран: " + str(error))
                return
            say("")
            say(json.dumps(payload, ensure_ascii=False, indent=2))
            return
        time.sleep(1)
        if step and step % 30 == 0:
            say("  жду " + str(step) + " с")
    say("  результата нет за 180 с")


def main():
    say("Проверка команды git fetch · " + str(ROOT))
    simple_test()


if __name__ == "__main__":
    main()