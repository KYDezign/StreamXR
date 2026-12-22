#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сторож моста StreamXR: поднимает node, если /health перестал отвечать."""
import os
import json
import time
import shutil
import subprocess
import hashlib
import sys
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parent.parent
BRIDGE = ROOT / "tools" / "streamxr_mcp_http.cjs"
VAULT = ROOT / ".quarantine" / "keepalive"
JOURNAL = VAULT / "journal.jsonl"
NODE = shutil.which("node") or ""
sys.path.insert(0, str(ROOT))
from streamxr.runtime.figma_mcp_auth import local_key, local_request


def record(entry):
    VAULT.mkdir(parents=True, exist_ok=True)
    with JOURNAL.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def healthy():
    try:
        info = local_request(timeout=3)
        return bool(info.get("ok"))
    except (OSError, ValueError) as error:
        record({"check": "fail", "error": str(error),
                "at": datetime.now().isoformat(timespec="seconds")})
        return False


def start():
    if not NODE or not BRIDGE.exists():
        record({"start": "skip", "reason": "нет node или моста"})
        return
    try:
        env = os.environ.copy()
        env.pop("STREAMXR_MCP_BEARER", None)
        env["STREAMXR_MCP_BEARER_SHA256"] = hashlib.sha256(local_key().encode("ascii")).hexdigest()
        subprocess.Popen([NODE, str(BRIDGE)], stdin=subprocess.DEVNULL, env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=0x00000008 | 0x08000000, close_fds=True)
        record({"start": "spawn", "at": datetime.now().isoformat(timespec="seconds")})
    except OSError as error:
        record({"start": "error", "error": str(error)})


def main():
    record({"started": datetime.now().isoformat(timespec="seconds")})
    misses = 0
    while True:
        if healthy():
            misses = 0
        else:
            misses += 1
            if misses >= 3:
                start()
                misses = 0
                time.sleep(5)
        time.sleep(5)


if __name__ == "__main__":
    main()
