r"""
collect_focus.py - точечная выгрузка кода и данных модели СТРИМ и приложения StreamXR.

Запуск (PowerShell):
    python collect_focus.py              (только StreamXR)
    python collect_focus.py --with-old   (плюс файлы старых проектов как справка)

Читает только нужные файлы (по списку ниже), маскирует ключи и токены,
пишет результат в D:\XR\StreamXR\_snapshot\FOCUS_01.md, FOCUS_02.md ...
Ничего в проектах не меняет. Только стандартная библиотека.
"""
import argparse
import datetime
import glob
import os
import re
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

XR = Path(r"D:\XR")
SX = XR / "StreamXR"
ST = XR / "STREAM"
IMP = XR / "ImpulsDigitalXR" / "ImpulseAgents" / "desk"

# (корень, glob относительно корня, режим) ; режим: full - весь файл, head - первые строки
SPECS = [
    # --- StreamXR: приложение ---
    (SX, "AGENT_RULES.md", "full"),
    (SX, "docs/ARCHITECTURE.md", "full"),
    (SX, "agents/*.md", "full"),
    (SX, "frontend/src/pipeline.js", "full"),
    (SX, "frontend/src/agentChat.js", "full"),
    (SX, "frontend/src/AskCard.jsx", "full"),
    (SX, "frontend/src/FilesPanel.jsx", "full"),
    (SX, "frontend/src/App.jsx", "full"),
    (SX, "frontend/src-tauri/src/lib.rs", "full"),
    (SX, "frontend/src-tauri/src/files.rs", "full"),
    (SX, "frontend/src-tauri/src/mcp.rs", "full"),
    (SX, "frontend/src-tauri/tauri.conf.json", "full"),
    (SX, "frontend/src-tauri/capabilities/*.json", "full"),
    (SX, "streamxr/**/*.py", "full"),
    (SX, "tests/**/*.py", "full"),
    (SX, "apply_*.py", "head"),
    (SX, "auto_builder.py", "head"),
    (SX, "backlog.py", "head"),
    (SX, "logs/agent_log.jsonl", "head"),
    # --- STREAM: модель СТРИМ, обучение, ассистент ---
    (ST, "share/Modelfile*", "full"),
    (ST, "code/tools/stream1/*.py", "full"),
    (ST, "code/tools/local_assistant_backend.py", "full"),
    (ST, "code/tools/providers_enhanced.py", "full"),
    (ST, "code/desk/app/stream_chat.py", "full"),
    (ST, "code/desk/app/ai_bridge.py", "full"),
    (ST, "code/desk/app/assistant.py", "full"),
    (ST, "code/desk/app/providers.py", "full"),
    (ST, "code/desk/app/model_hub.py", "full"),
    (ST, "code/desk/app/router.py", "full"),
    (ST, "code/desk/learn.py", "full"),
    (ST, "code/desk/chat_send.py", "full"),
    (ST, "code/stream_core.txt", "head"),
    (ST, "training/adapters/*/report.json", "full"),
    (ST, "training/adapters/*/README.md", "head"),
    (ST, "training/adapters/*/Modelfile*", "full"),
    (ST, "training/adapters/*/adapter_config.json", "full"),
    (ST, "data/state/settings.json", "full"),
    (ST, "data/state/learn_stats.json", "full"),
    (ST, "data/state/agents_registry.json", "head"),
    (ST, "data/state/training/*.jsonl", "head"),
    (ST, "data/state/journal.jsonl", "head"),
    (ST, "data/state/chat.jsonl", "head"),
    # --- прежний СТРИМ (PySide6) ---
    (IMP, "app/stream_chat.py", "full"),
    (IMP, "backend.py", "head"),
]

SKIP_PARTS = {"node_modules", "__pycache__", ".git", "downloads", "target", "dist", "archive", "backups"}
SECRET_NAME_RE = re.compile(r"(^\.env|\.pem$|\.key$|\.pfx$|\.p12$|credential|secret|\.kdbx$)", re.I)
REDACT = [
    (re.compile(r"(?i)((?:api[_-]?key|secret|token|password|passwd|authorization|auth[_-]?key|"
                r"client[_-]?secret|credentials?|access[_-]?key)[\"']?\s*[:=]\s*[\"']?)([^\s\"',;)]{6,})"),
     r"\1<redacted>"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{16,}"), r"\1<redacted>"),
]
LONG_RE = re.compile(r"\b[A-Za-z0-9+=_\-]{40,}\b")
USER_RE = re.compile(re.escape(os.environ.get("USERNAME", "\0")), re.I)


def redact(t):
    for rx, rep in REDACT:
        t = rx.sub(rep, t)
    t = LONG_RE.sub(lambda m: "<redacted-token>" if re.search(r"\d", m.group(0)) and re.search(
        r"[A-Za-z]", m.group(0)) else m.group(0), t)
    if os.environ.get("USERNAME"):
        t = USER_RE.sub("<user>", t)
    return t


def read(path, limit):
    try:
        raw = Path(path).read_bytes()[:limit]
    except Exception as e:
        return None, str(e)
    if b"\x00" in raw[:4096]:
        return None, "бинарный"
    for enc in ("utf-8", "utf-8-sig", "cp1251"):
        try:
            return raw.decode(enc), ""
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), ""


def run(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=20, encoding="utf-8", errors="replace")
        return (r.stdout or "").strip() + (("\n" + r.stderr.strip()) if r.returncode else "")
    except Exception as e:
        return f"(не удалось: {e})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(SX / "_snapshot"))
    ap.add_argument("--part-kb", type=int, default=170)
    ap.add_argument("--file-kb", type=int, default=90, help="максимум на файл (full)")
    ap.add_argument("--with-old", action="store_true",
                    help="добавить файлы старых проектов (STREAM, ImpulseAgents) как справку")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    blocks, missing, seen = [], [], set()

    env = ["## Ollama\n```", "ollama list:\n" + run(["ollama", "list"]),
           "\nollama ps:\n" + run(["ollama", "ps"]), "```\n"]
    blocks.append("\n".join(env))

    for root, pattern, mode in SPECS:
        if root != SX and not args.with_old:
            continue
        full_pat = str(root / pattern)
        files = sorted(glob.glob(full_pat, recursive=True))
        files = [f for f in files if Path(f).is_file()
                 and not (set(p.lower() for p in Path(f).parts) & SKIP_PARTS)]
        if not files:
            missing.append(f"{root.name}/{pattern}")
            continue
        for f in files:
            if f in seen:
                continue
            seen.add(f)
            p = Path(f)
            if SECRET_NAME_RE.search(p.name):
                blocks.append(f"\n===== {root.name}/{p.relative_to(root)} =====\n(пропущен: имя похоже на секрет)\n")
                continue
            if mode == "head":
                text, err = read(f, 120_000)
                if text is None:
                    continue
                lines = text.splitlines()
                limit_lines = 6 if p.suffix == ".jsonl" else 120
                body = "\n".join(l[:600] for l in lines[:limit_lines])
                note = f"(первые {min(limit_lines, len(lines))} из ~{len(lines)} строк)"
            else:
                text, err = read(f, args.file_kb * 1024)
                if text is None:
                    blocks.append(f"\n===== {root.name}/{p.relative_to(root)} =====\n({err})\n")
                    continue
                body, note = text, ""
            mt = datetime.datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            blocks.append(f"\n===== {root.name}/{p.relative_to(root)} [{p.stat().st_size} Б, {mt}] {note} =====\n"
                          f"{redact(body)}\n")

    for old in out.glob("FOCUS_*.md"):
        old.unlink()
    parts, cur, size = [], [], 0
    limit = args.part_kb * 1024
    for b in blocks:
        if cur and size + len(b) > limit:
            parts.append(cur)
            cur, size = [], 0
        cur.append(b)
        size += len(b)
    if cur:
        parts.append(cur)
    for i, part in enumerate(parts, 1):
        head = f"# Фокус-выгрузка, часть {i}/{len(parts)}\n"
        if i == 1 and missing:
            head += "\nНе найдено: " + ", ".join(missing) + "\n"
        (out / f"FOCUS_{i:02d}.md").write_text(head + "".join(part), encoding="utf-8")

    print(f"Готово: {len(seen)} файлов, {len(parts)} частей в {out}")
    if missing:
        print("Не найдено по шаблонам:", ", ".join(missing))
    print("Приложи к чату все FOCUS_*.md")


if __name__ == "__main__":
    main()
