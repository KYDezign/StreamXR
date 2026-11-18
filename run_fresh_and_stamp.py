# -*- coding: utf-8 -*-
# Доказывает, какой css реально загружен: добавляет видимый штамп "skin2" в сайдбар,
# пересобирает, сравнивает времена dist/установленного exe/свежего exe и запускает свежий.
import datetime
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CSS = ROOT / "frontend" / "src" / "App.css"
DIST = ROOT / "frontend" / "dist"
FRESH = ROOT / "frontend" / "src-tauri" / "target" / "release" / "streamxr.exe"

STAMP = """
/* === SX BUILD STAMP v2 === */
.cat-head::after{content:"skin2";margin-left:8px;font:700 9px/1 ui-monospace,Consolas,monospace;color:var(--sx-dim);letter-spacing:.08em}
/* === /SX BUILD STAMP v2 === */
"""
css = CSS.read_text(encoding="utf-8-sig")
if "SX BUILD STAMP v2" not in css:
    css = css.rstrip() + "\n" + STAMP
    CSS.write_text(css, encoding="utf-8")
    print("Штамп skin2 добавлен в App.css (виден у заголовков сайдбара).")
else:
    print("Штамп уже есть.")

npm = shutil.which("npm")
if npm:
    b = subprocess.run([npm, "run", "build"], cwd=str(ROOT / "frontend"), capture_output=True, encoding="utf-8", errors="replace")
    print("npm run build: код " + str(b.returncode))
    if b.returncode != 0:
        print((b.stdout or "") + (b.stderr or ""))
        sys.exit(1)

dist_css = sorted(DIST.rglob("*.css"))
stamp_in_dist = any("skin2" in f.read_text(encoding="utf-8", errors="replace") for f in dist_css)
print("Штамп skin2 в dist css: " + ("ДА" if stamp_in_dist else "НЕТ"))

def mt(p):
    return p.stat().st_mtime if p and p.exists() else 0

def fmt(t):
    return datetime.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M:%S") if t else "нет файла"

installed = []
for base in [Path("C:/Program Files/StreamXR"), Path(os.environ.get("LOCALAPPDATA", "") or ".") / "StreamXR"]:
    exe = base / "streamxr.exe"
    if exe.exists():
        installed.append(exe)

print("\n--- ВРЕМЕНА ФАЙЛОВ (кто свежее) ---")
print("  dist css            : " + fmt(max((mt(f) for f in dist_css), default=0)))
print("  свежий бинарник     : " + fmt(mt(FRESH)) + "   " + str(FRESH))
for e in installed:
    print("  УСТАНОВЛЕННЫЙ exe   : " + fmt(mt(e)) + "   " + str(e))
    if mt(e) < max((mt(f) for f in dist_css), default=0):
        print("    ⇒ установленный exe СТАРЕЕ текущей сборки — он и показывает плоский вид.")

print("\n--- ВЕРДИКТ ---")
if installed and mt(FRESH) > max([mt(e) for e in installed] + [0]):
    print("  Запущенное/установленное приложение старое. Свежая кожа — в новом бинарнике.")
print("  Запускаю СВЕЖИЙ бинарник напрямую (окно с штампом skin2 в сайдбаре):")
if FRESH.exists():
    subprocess.Popen([str(FRESH)], cwd=str(FRESH.parent), creationflags=subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0)
    print("  открыт: " + str(FRESH))
else:
    print("  свежий бинарник не найден — собери: python auto_builder.py")

print("\nПроверка в открывшемся окне:")
print("  1) У заголовков сайдбара («ПРОЕКТЫ», «ЯДРО И СРЕДА»…) виден тусклый штамп skin2 → css загружен свежий.")
print("  2) Активный пункт сайдбара и активный режим — градиентные; свитчи яркие; теги цветные.")
print("  3) Если штампа НЕТ — окно всё ещё старое: закрой ВСЕ окна StreamXR и поставь")
print("     release\\StreamXR_*_x64-setup.exe, затем запускай только ярлык установленной версии.")