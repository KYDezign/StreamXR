# -*- coding: utf-8 -*-
# Ставит СВЕЖУЮ сборку на C: (установленный exe несёт css внутри себя).
# 1) закрывает старые окна streamxr.exe  2) собирает установщик  3) запускает его
# 4) после установки проверяет, что exe на C: новее css в dist.
import datetime
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "frontend" / "dist"
REL = ROOT / "release"

print("Закрываю_running_окна StreamXR, чтобы установщик мог заменить файлы…")
subprocess.run(["taskkill", "/IM", "streamxr.exe", "/F"], capture_output=True)
time.sleep(1)

env = dict(os.environ); env["PYTHONIOENCODING"] = "utf-8"; env["PYTHONUTF8"] = "1"
print("Сборка установщика (Rust, 1–2 минуты)…")
p = subprocess.Popen([sys.executable, "auto_builder.py"], cwd=str(ROOT), stdin=subprocess.PIPE,
                     text=True, encoding="utf-8", errors="replace", env=env)
p.communicate(input="да\ny\nyes\n\n\n")
if p.returncode != 0:
    print("Сборка не удалась (код " + str(p.returncode) + ").")
    sys.exit(p.returncode)

setups = sorted(REL.glob("*setup.exe"), key=lambda f: f.stat().st_mtime) if REL.exists() else []
if not setups:
    print("Установщик не найден в " + str(REL))
    sys.exit(1)
setup = setups[-1]
print("\nСвежий установщик: " + str(setup))
print("  создан: " + datetime.datetime.fromtimestamp(setup.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"))
print("Запускаю установку…")
subprocess.Popen([str(setup)])

input("\n>>> Пройди установку до конца и нажми Enter здесь <<<")

def mt(x):
    return x.stat().st_mtime if x.exists() else 0

dist_css = sorted(DIST.rglob("*.css"))
css_t = max((mt(f) for f in dist_css), default=0)
cands = [Path("C:/Program Files/StreamXR/streamxr.exe"),
         Path(os.environ.get("LOCALAPPDATA", "") or ".") / "StreamXR" / "streamxr.exe"]
print("\n--- ПРОВЕРКА УСТАНОВКИ ---")
ok = False
for c in cands:
    t = mt(c)
    if t:
        print("  " + str(c))
        print("    exe: " + datetime.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M:%S"))
        print("    css: " + datetime.datetime.fromtimestamp(css_t).strftime("%Y-%m-%d %H:%M:%S"))
        if t >= css_t - 5:
            print("    ⇒ СВЕЖИЙ: кожа и штамп skin2 внутри этого exe.")
            ok = True
        else:
            print("    ⇒ СТАРЫЙ: этот exe собран раньше текущей кожи.")
if not ok:
    print("Установленный exe всё ещё старее сборки. Запусти установщик вручную:")
    print("  " + str(setup))
else:
    print("\nЗапускай StreamXR ярлыком — в сайдбаре у заголовков будет штамп skin2,")
    print("активный режим и пункт сайдбара — градиентные, свитчи яркие, теги цветные.")