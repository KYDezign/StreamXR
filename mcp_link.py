#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Разведка MCP-связки StreamXR <-> внешний клиент (Qwen/Codex).
   python mcp_link.py  -> найти очередь поручений, сервер, порт; выдать JSON-шаблон.
"""
import json
import os
import re
from pathlib import Path

from repo_root import repository_root
ROOT = repository_root()
REPORT = ROOT / "logs" / "mcp_link.md"
KEYS = ("sx_mcp_poll", "sx_mcp_finish", "mcp_queue", "mcp_server", "mcp_jobs")
lines_out = []


def say(text):
    print(text)
    lines_out.append(text)


def show(path, pattern, before=3, after=34):
    if not path.exists():
        say("  нет файла: " + str(path))
        return
    body = path.read_text(encoding="utf-8", errors="replace")
    found = re.search(pattern, body)
    if not found:
        say("  не найдено '" + pattern + "' в " + path.name)
        return
    rows = body.splitlines()
    index = body[:found.start()].count("\n")
    low = max(0, index - before)
    high = min(len(rows), index + after)
    say("  ---- " + path.name + " строки " + str(low + 1) + "-" + str(high) + " ----")
    for number in range(low, high):
        say(str(number + 1).rjust(5) + ": " + rows[number])


say("== 1. Где очередь поручений (lib.rs) ==")
lib = ROOT / "frontend" / "src-tauri" / "src" / "lib.rs"
show(lib, r"fn\s+sx_mcp_poll")
show(lib, r"fn\s+sx_mcp_finish")

say("\n== 2. Упоминания MCP-сервера в исходниках ==")
hits = []
for folder in ("frontend/src-tauri/src", "frontend/src", "tools", "scripts"):
    base = ROOT / folder
    if not base.exists():
        continue
    for path in base.rglob("*"):
        if not path.is_file() or path.suffix not in (".rs", ".js", ".jsx", ".mjs", ".py", ".ps1"):
            continue
        try:
            body = path.read_text(encoding="utf-8", errors="replace")
        except OSError as err:
            say("  пропуск " + path.name + ": " + str(err))
            continue
        for key in KEYS:
            if key in body:
                hits.append(str(path.relative_to(ROOT)) + " -> " + key)
for row in sorted(set(hits)):
    say("  " + row)
if not hits:
    say("  упоминаний нет")

say("\n== 3. Готовый серверный скрипт ==")
found_server = []
for path in ROOT.rglob("*"):
    if not path.is_file():
        continue
    if any(part in ("node_modules", "target", ".git", ".quarantine", "logs") for part in path.parts):
        continue
    name = path.name.lower()
    if "mcp" in name and ("server" in name or "bridge" in name or "serve" in name):
        found_server.append(str(path.relative_to(ROOT)))
for row in found_server:
    say("  " + row)
if not found_server:
    say("  готового MCP-сервера нет — его надо добавить")

say("\n== 4. Файлы очереди в профиле приложения ==")
queue_files = []
for env in ("APPDATA", "LOCALAPPDATA"):
    base = os.environ.get(env)
    if not base:
        continue
    for folder in Path(base).glob("*stream*"):
        if not folder.is_dir():
            continue
        for path in folder.rglob("*"):
            if path.is_file() and ("mcp" in path.name.lower() or "job" in path.name.lower()):
                queue_files.append(str(path))
for row in queue_files:
    say("  " + row)
if not queue_files:
    say("  файлов очереди не найдено")

say("\n== 5. Шаблон для Qwen: Добавить с использованием JSON ==")
template = {
    "mcpServers": {
        "streamxr": {
            "command": "node",
            "args": [str(ROOT / "tools" / "streamxr_mcp_server.js").replace("\\", "/")],
        }
    }
}
say(json.dumps(template, ensure_ascii=False, indent=2))
say("\nВнимание: путь выше — целевой. Сервер появится после следующего шага.")

REPORT.parent.mkdir(parents=True, exist_ok=True)
REPORT.write_text("\n".join(lines_out) + "\n", encoding="utf-8")
print("\nОтчёт: " + str(REPORT))