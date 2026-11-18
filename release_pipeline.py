# -*- coding: utf-8 -*-
# release_pipeline.py — конвейер релиза по требованию пользователя.
# Стадии: analyze -> web (тестовый запуск vite preview + HTTP-проверки) -> func (контролёр + маркеры)
#          -> desktop (tauri сборка + установщик, опционально установка с UAC).
# Любая красная стадия останавливает конвейер с наблюдаемой ошибкой и следующим шагом.
# Дополнительно: вшивает навык конвейера в ядро StreamXR (store json) и кладёт SKILL-файл.
import datetime
import json
import os
import re
import shutil
import signal
import subprocess
import socket
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FE = ROOT / "frontend"
DIST = FE / "dist"
REL = ROOT / "release"
REPORT = ROOT / "release_report.md"
PLAN = ROOT / "release_plan.json"

args = sys.argv[1:]
INSTALL = "--install" in args
args = [a for a in args if a != "--install"]
STAGE = "all"
if args and args[0] == "--stage" and len(args) > 1:
    STAGE = args[1]; args = args[2:]
REQ = " ".join(args).strip() or "Плановый релиз: проверка веб-контура и сборка десктопа."

log = []
def say(tag, msg):
    line = "[%s] %s" % (tag, msg)
    log.append(line)
    print(line)

def run(cmd, cwd, timeout=900):
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)

# ---------- STAGE 1: ANALYZE ----------
def analyze():
    say("ANALYZE", "требование: " + REQ)
    low = REQ.lower()
    scopes = []
    for k, pat in [("css", r"css|стил|тем|оформ|цвет|градиент|карточ"),
                   ("jsx", r"панел|вкладк|карточк|сайдбар|шапк|интерфейс|кнопк|jsx|react"),
                   ("js", r"логик|цикл|парс|агент|чат|вызов|формат|js\b"),
                   ("rust", r"rust|tauri|команд|invoke|fs_|shell|окн|трей"),
                   ("py", r"python|бэкенд|скрипт|бэклог|hygiene"),
                   ("docs", r"правил|справоч|документ")]:
        if re.search(pat, low):
            scopes.append(k)
    if not scopes:
        scopes = ["jsx", "js"]
    quoted = re.findall(r"[«\"]([A-Za-z0-9_\-\.]{3,40})[»\"]", REQ) + re.findall(r"`([^`]{3,40})`", REQ)
    plan = {"requirement": REQ, "scopes": scopes, "expect": quoted, "created": datetime.datetime.now().isoformat(timespec="seconds")}
    PLAN.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    say("ANALYZE", "зоны: " + ", ".join(scopes) + (" · маркеры: " + ", ".join(quoted) if quoted else ""))
    return plan

# ---------- STAGE 2: WEB TEST RUN ----------
def free_port(p):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", p)); return True
    except OSError:
        return False
    finally:
        s.close()

def web_test(plan):
    say("WEB", "компиляционный гейт: npm run build")
    b = run([shutil.which("npm"), "run", "build"], FE, 600)
    if b.returncode != 0:
        out = (b.stdout or "") + (b.stderr or "")
        tail = "\n".join(out.splitlines()[-14:])
        say("WEB", "ПРОВАЛ компиляции:\n" + tail)
        return False, tail
    css_assets = sorted(DIST.glob("assets/*.css"))
    js_assets = sorted(DIST.glob("assets/*.js"))
    if not css_assets or not js_assets:
        say("WEB", "ПРОВАЛ: dist пуст после сборки.")
        return False, "dist пуст"
    miss = []
    for tok in plan["expect"]:
        blob = ""
        for f in css_assets + js_assets:
            blob += f.read_text(encoding="utf-8", errors="replace")
        if tok and tok not in blob:
            miss.append(tok)
    if miss:
        say("WEB", "ПРОВАЛ: маркеры требования не найдены в бандле: " + ", ".join(miss))
        return False, "маркеры не в бандле: " + ", ".join(miss)
    port = 4173
    while not free_port(port):
        port += 1
    vite = FE / "node_modules" / ".bin" / ("vite.cmd" if os.name == "nt" else "vite")
    cmd = [str(vite), "preview", "--port", str(port), ] if vite.exists() else [shutil.which("npx"), "vite", "preview", "--port", str(port), ]
    say("WEB", "тестовый запуск веб-контура: http://127.0.0.1:%d/" % port)
    srv = subprocess.Popen(cmd, cwd=str(FE), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    try:
        ok = False
        for _ in range(80):
            time.sleep(0.5)
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=4) as r:
                    html = r.read().decode("utf-8", "replace")
                    if r.status == 200 and "<div id=\"root\">" in html:
                        ok = True
                        break
            except Exception:
                continue
        if not ok:
            say("WEB", "ПРОВАЛ: preview не ответил 200 с корнем приложения.")
            return False, "preview не поднялся"
        m = re.search(r'src="(/assets/[^"]+\.js)"', html)
        cm = re.search(r'href="(/assets/[^"]+\.css)"', html)
        fetched = 0
        for rel_path in [x for x in [m and m.group(1), cm and cm.group(1)] if x]:
            with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, rel_path), timeout=5) as r:
                if r.status == 200 and len(r.read()) > 1000:
                    fetched += 1
        say("WEB", "ОК: index 200, активов отдано %d/2, маркеры в бандле на месте." % fetched)
        return fetched >= 1, "" if fetched >= 1 else "активы не отдаются"
    finally:
        srv.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGTERM)
        try:
            srv.wait(timeout=5)
        except Exception:
            srv.kill()

# ---------- STAGE 3: FUNCTIONAL ----------
def func_test(plan):
    say("FUNC", "контролёр качества: verify_python.py")
    v = run([sys.executable, "verify_python.py"], ROOT, 300)
    out = (v.stdout or "") + (v.stderr or "")
    errs = [l for l in out.splitlines() if l.startswith("E ")]
    if errs:
        say("FUNC", "ПРОВАЛ контролёра:\n" + "\n".join(errs[:8]))
        return False, "\n".join(errs[:8])
    checks = []
    if "js" in plan["scopes"] or "jsx" in plan["scopes"]:
        chat = FE / "src" / "agentChat.js"
        t = chat.read_text(encoding="utf-8-sig", errors="replace") if chat.exists() else ""
        checks.append(("цикл агента на месте", "for (let iter = 0; iter <= MAX_ITER" in t))
        checks.append(("fallback-парсер вызовов", "sxFallbackCalls" in t))
    if "css" in plan["scopes"]:
        css = (FE / "src" / "App.css").read_text(encoding="utf-8-sig", errors="replace")
        checks.append(("слой кожи в App.css", "SX STREAM SKIN v3" in css))
    bad = [n for n, okk in checks if not okk]
    for n, okk in checks:
        say("FUNC", ("ОК  " if okk else "ПРОВАЛ ") + n)
    if bad:
        return False, "функциональные проверки: " + ", ".join(bad)
    say("FUNC", "ОК: функциональные проверки пройдены.")
    return True, ""

# ---------- STAGE 4: DESKTOP ----------
def desktop(plan):
    say("DESKTOP", "финальная сборка десктопа (tauri + установщик)")
    env = dict(os.environ); env["PYTHONIOENCODING"] = "utf-8"; env["PYTHONUTF8"] = "1"
    subprocess.run(["taskkill", "/IM", "streamxr.exe", "/F"], capture_output=True)
    time.sleep(1)
    p = subprocess.Popen([sys.executable, "auto_builder.py"], cwd=str(ROOT), stdin=subprocess.PIPE,
                         text=True, encoding="utf-8", errors="replace", env=env)
    p.communicate(input="да\ny\nyes\n\n\n")
    if p.returncode != 0:
        say("DESKTOP", "ПРОВАЛ сборки установщика, код " + str(p.returncode))
        return False, "auto_builder код " + str(p.returncode)
    setups = sorted(REL.glob("*setup.exe"), key=lambda f: f.stat().st_mtime)
    if not setups:
        say("DESKTOP", "ПРОВАЛ: установщик не найден.")
        return False, "нет setup.exe"
    setup = setups[-1]
    say("DESKTOP", "ОК: " + setup.name)
    if INSTALL:
        import ctypes
        ctypes.windll.shell32.ShellExecuteW(None, "runas", str(setup), "", str(setup.parent), 1)
        input(">>> Пройди установку и нажми Enter <<<")
        for c in [Path("C:/Program Files/StreamXR/streamxr.exe")]:
            if c.exists():
                say("DESKTOP", "установлено: " + str(c) + " · " + datetime.datetime.fromtimestamp(c.stat().st_mtime).strftime("%H:%M:%S"))
    return True, ""

# ---------- НАВЫК ДЛЯ ЯДРА ----------
SKILL = {
    "id": "release-pipeline",
    "name": "Релиз: конвейер по требованию",
    "trigger": "релиз, сборка, установить, обновить, release, pipeline",
    "body": "Требование -> python release_pipeline.py \"<требование>\" (analyze+web+func). Зелено -> python release_pipeline.py --stage desktop \"<требование>\" и только потом установка. Читай release_report.md и release_plan.json. Не заявляй об успехе без ОТКРЫТЫХ стадий WEB и FUNC. Красная стадия: приведи наблюдаемую ошибку и следующий шаг, не повторяй тот же вызов.",
    "enabled": True,
    "uses": 0,
}
def teach():
    md = ROOT / "RELEASE_PIPELINE_SKILL.md"
    md.write_text("# " + SKILL["name"] + "\n\nid: " + SKILL["id"] + "\nтриггер: " + SKILL["trigger"] + "\n\n- " + SKILL["body"].replace(". ", ".\n- ") + "\n", encoding="utf-8")
    base = Path(os.environ.get("APPDATA", "")) / "com.streamxr.desktop" if os.environ.get("APPDATA") else None
    if base and base.exists():
        for f in sorted(base.glob("*.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8-sig"))
            except Exception:
                continue
            if isinstance(d, dict) and isinstance(d.get("skills"), list):
                if any(s.get("id") == SKILL["id"] for s in d["skills"]):
                    say("TEACH", "навык уже в ядре: " + f.name)
                    return
                shutil.copy2(f, f.with_suffix(".json.bak"))
                d["skills"].append(dict(SKILL))
                f.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
                say("TEACH", "навык вшит в ядро: " + f.name)
                return
    say("TEACH", "store ядра не найден; навык лежит файлом RELEASE_PIPELINE_SKILL.md (импорт через ядро).")

# ---------- MAIN ----------
plan = analyze()
results = []
if STAGE in ("all", "web"):
    ok, err = web_test(plan); results.append(("WEB", ok, err))
    if not ok: STAGE = "stop"
if STAGE in ("all", "func"):
    ok, err = func_test(plan); results.append(("FUNC", ok, err))
    if not ok: STAGE = "stop"
if STAGE in ("all", "desktop"):
    ok, err = desktop(plan); results.append(("DESKTOP", ok, err))
teach()

verdict = all(r[1] for r in results)
rep = ["# Отчёт конвейера релиза", "", "Требование: " + REQ, "", "Время: " + datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), ""]
for name, ok, err in results:
    rep.append("- " + name + ": " + ("ПРОЙДЕНО" if ok else "ПРОВАЛ") + (("\n  " + err.replace("\n", "\n  ")) if err and not ok else ""))
rep.append("")
rep.append("Вердикт: " + ("можно ставить и пользоваться" if verdict else "установка запрещена до устранения провалов"))
REPORT.write_text("\n".join(rep) + "\n", encoding="utf-8")
say("REPORT", str(REPORT))
say("VERDICT", "ЗЕЛЁНЫЙ конвейер" if verdict else "КРАСНЫЙ конвейер — десктоп не ставим")
sys.exit(0 if verdict else 1)