# -*- coding: utf-8 -*-
# Запускает установщик с правами администратора (UAC), ждёт установку, проверяет exe.
import datetime
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "frontend" / "dist"
REL = ROOT / "release"

setups = sorted(REL.glob("*setup.exe"), key=lambda f: f.stat().st_mtime) if REL.exists() else []
if not setups:
    print("Установщик не найден в " + str(REL))
    sys.exit(1)
setup = setups[-1]
print("Свежий установщик: " + str(setup))
print("  создан: " + datetime.datetime.fromtimestamp(setup.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"))

print("\nЗапрашиваю права администратора для установки (UAC)…")
try:
    import ctypes
    ctypes.windll.shell32.ShellExecuteW(None, "runas", str(setup), "", str(setup.parent), 1)
    print("Установщик запущен. Пройди установку до конца.")
except Exception as e:
    print("Не удалось запустить с elevation: " + str(e))
    print("Запусти PowerShell ОТ АДМИНИСТРАТОРА и повтори:")
    print("  python install_elevated.py")
    sys.exit(1)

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
        if t >= css_t - 10:
            print("    ⇒ СВЕЖИЙ: кожа и штамп skin2 внутри этого exe.")
            ok = True
        else:
            print("    ⇒ СТАРЫЙ: этот exe собран раньше текущей кожи.")
if not ok:
    print("\nУстановленный exe всё ещё старее сборки.")
    print("Возможные причины:")
    print("  1) Установка прервалась или откатилась — попробуй снова.")
    print("  2) Установщик пишет в другое место — ищи streamxr.exe на диске C:.")
    print("  3) Установлен старый ярлык — удали его и создай новый из папки установки.")
    print("\nЗапусти установщик вручную от администратора:")
    print("  " + str(setup))
else:
    print("\n✅ УСТАНОВКА УСПЕШНА!")
    print("Запускай StreamXR ярлыком с рабочего стола или из меню Пуск.")
    print("В сайдбаре у заголовков («ПРОЕКТЫ», «ЯДРО И СРЕДА») будет тусклый штамп skin2.")
    print("Активный режим и пункт сайдбара — градиентные, свитчи яркие, теги цветные.")
    print("\nЕсли штамп skin2 НЕ виден:")
    print("  1) Закрой ВСЕ окна StreamXR.")
    print("  2) Проверь, что ярлык указывает на " + str(cands[0]))
    print("  3) Запусти заново.")