"""Временный скрипт: добавление задач в бэклог через subprocess (обход дробления шеллом)."""
import subprocess, sys, os

tasks = [
    {"title": "Улучшить оркестратор агентов ImpulsDigitalXR", "pri": "P0", "zone": "stream-model", "note": "Модульное управление состоянием, эскалация, рой, прозрачность"},
    {"title": "Перенести недостающие компоненты UI Kit в мастерскую", "pri": "P1", "zone": "react-ui", "note": "ImpulseUIKit в Workshops/UIKit_Dev, сверить contract.json с WBP_Gallery"},
    {"title": "Обновить документацию анализа и аудита ImpulsDigitalXR", "pri": "P2", "zone": "docs", "note": "Анализ_2026-10-23.md и Аудит_выравнивания_2026-10-28.md обновить по фактам"},
]

ok = 0
fail = 0
for t in tasks:
    args = [sys.executable, "backlog.py", "add", "--title", t["title"], "--pri", t["pri"], "--zone", t["zone"], "--note", t["note"]]
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
    if r.returncode == 0:
        ok += 1
        print(f"OK: {t['title']}")
        if r.stdout.strip():
            print(f"  {r.stdout.strip()}")
    else:
        fail += 1
        print(f"FAIL: {t['title']}")
        if r.stderr.strip():
            print(f"  {r.stderr.strip()}")

print(f"\nИтого: {ok} добавлено, {fail} ошибок")

# Самоудаление
try:
    os.remove(__file__)
except Exception:
    pass
