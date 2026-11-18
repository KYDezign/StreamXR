#!/usr/bin/env python3
"""Перекодировать ctx.txt (UTF-16 из PowerShell) в UTF-8 и разбить на части."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "ctx.txt"
OUT = ROOT / "ctx_utf8"
PART = 250


def decode(raw: bytes):
    for enc in ("utf-8-sig", "utf-16", "cp1251"):
        try:
            text = raw.decode(enc)
        except (UnicodeDecodeError, UnicodeError):
            continue
        if text.count("\x00") == 0:
            return text, enc
    return raw.decode("utf-8", errors="replace"), "utf-8/replace"


def main():
    if not SRC.is_file():
        print("нет файла: %s" % SRC)
        return 2
    raw = SRC.read_bytes()
    print("размер: %d байт" % len(raw))
    print("первые байты: %s" % raw[:12].hex(" "))

    text, enc = decode(raw)
    print("кодировка: %s" % enc)
    print("строк: %d" % text.count("\n"))

    OUT.mkdir(exist_ok=True)
    full = OUT / "ctx_full.txt"
    full.write_text(text, encoding="utf-8", newline="\n")
    print("записан: %s" % full)

    lines = text.splitlines()
    n = 0
    for i in range(0, len(lines), PART):
        n += 1
        part = OUT / ("ctx_part%02d.txt" % n)
        part.write_text("\n".join(lines[i:i + PART]) + "\n", encoding="utf-8", newline="\n")
        print("  часть %d: строки %d-%d -> %s" % (n, i + 1, min(i + PART, len(lines)), part.name))
    print("готово, частей: %d" % n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
