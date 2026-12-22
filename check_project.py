# -*- coding: utf-8 -*-
r"""Диагностика StreamXR: что изменилось в проекте и какие есть ошибки.
Ничего не меняет и не отправляет. Секреты в отчёте маскируются.

Запуск из корня репозитория:
    python check_project.py            # лог, сверка файлов, git, данные приложения, vite build
    python check_project.py --cargo    # дополнительно cargo check (ошибки Rust без сборки exe, 3-10 минут)
    python check_project.py --no-build # без запуска сборок, только анализ файлов и логов
Результат: check_report.md рядом со скриптом."""
import hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

from repo_root import repository_root
ROOT = repository_root()
FRONT = ROOT / "frontend"
TAURI = FRONT / "src-tauri"
REPORT = ROOT / "check_report.md"
DAYS = 3

# контрольные суммы файлов, которые ассистент присылал последний раз (концы строк приведены к \n)
DELIVERED = {
    "frontend/src/App.jsx": "fb73f2b7ce6d",
    "frontend/src/App.css": "3e988a03ee6b",
    "frontend/src/pipeline.js": "78cd55ed820a",
    "frontend/src/agentChat.js": "10ad8c27dffa",
    "frontend/src/AskCard.jsx": "087bb3bdb0bb",
    "frontend/src/FilesPanel.jsx": "c025d4ce33d8",
    "frontend/src-tauri/src/lib.rs": "dc32b5231b86",
    "frontend/src-tauri/src/mcp.rs": "d594d9bb62ec",
    "frontend/src-tauri/src/files.rs": "92fa669ca21d",
    "auto_builder.py": "bd045e4558fc"
}

SECRET = re.compile(r"((?:api[_-]?key|token|secret|password|passwd|пароль|ключ)\s*[:=]\s*[\"']?)([^\s\"',;]{6,})", re.I)
KEYLIKE = re.compile(r"\b(?:sk|pk)-[A-Za-z0-9_-]{16,}\b|\bgh[pousr]_[A-Za-z0-9]{20,}\b|\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")
USERPATH = re.compile(r"([A-Za-z]:\\Users\\)[^\\\s]{1,40}", re.I)
ANSI = re.compile(r"\x1b\[[0-9;]*m")

out = []
problems = []


def mask(s):
    s = ANSI.sub("", str(s))
    s = SECRET.sub(lambda m: m.group(1) + "***", s)
    s = KEYLIKE.sub("***", s)
    return USERPATH.sub(lambda m: m.group(1) + "<user>", s)


def h(title):
    out.extend(["", f"## {title}", ""])


def code(text, limit=80):
    lines = mask(text).splitlines()
    if len(lines) > limit:
        lines = lines[:limit] + [f"… ещё {len(lines) - limit} строк"]
    out.extend(["```", *lines, "```"])


def problem(text):
    problems.append(text)


def run(cmd, cwd=ROOT, timeout=60):
    exe = shutil.which(cmd[0]) or cmd[0]
    try:
        p = subprocess.run([exe] + cmd[1:], cwd=str(cwd), capture_output=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                           text=True, encoding="utf-8", errors="replace")
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except FileNotFoundError:
        return 127, "команда не найдена"
    except subprocess.TimeoutExpired:
        return 124, f"превышено время ожидания {timeout} с"


def sha(path):
    try:
        data = path.read_bytes().replace(b"\r\n", b"\n")
    except OSError:
        return None
    return hashlib.sha256(data).hexdigest()[:12]


def ago(ts):
    d = time.time() - ts
    if d < 3600:
        return f"{int(d // 60)} мин назад"
    if d < 86400:
        return f"{int(d // 3600)} ч назад"
    return f"{int(d // 86400)} дн назад"


# ---------- 1. среда ----------
def section_env():
    h("1. Среда")
    rows = []
    for name, args in [("python", ["python", "--version"]), ("node", ["node", "--version"]), ("npm", ["npm", "--version"]),
                       ("cargo", ["cargo", "--version"]), ("git", ["git", "--version"])]:
        code_, text = run(args, timeout=20)
        rows.append(f"- {name}: {text.strip().splitlines()[0] if code_ == 0 and text.strip() else 'НЕ НАЙДЕН'}")
        if code_ != 0:
            problem(f"{name} не найден в PATH")
    out.extend(rows)
    if os.name == "nt":
        _, tl = run(["tasklist", "/FI", "IMAGENAME eq streamxr.exe"], timeout=20)
        if "streamxr.exe" in tl.lower():
            out.append("- Процесс streamxr.exe ЗАПУЩЕН: сборка упадёт с «Отказано в доступе». Закройте приложение.")
            problem("запущен streamxr.exe: закройте приложение перед сборкой")
        else:
            out.append("- streamxr.exe не запущен.")
        if not shutil.which("link"):
            out.append("- link.exe не найден в PATH (это нормально, если сборка Rust ранее проходила).")


# ---------- 2. сверка файлов ----------
def section_files():
    h("2. Файлы проекта и версии, присланные ассистентом")
    out.append("Статус «совпадает» значит, что файл такой же, как в последнем update.zip. «Изменён» значит, что его правили после (или ставили другую версию).")
    out.append("")
    out.append("| Файл | Статус | Изменён | Размер |")
    out.append("|---|---|---|---|")
    for rel, want in DELIVERED.items():
        p = ROOT / rel
        if not p.exists():
            out.append(f"| {rel} | НЕТ ФАЙЛА | | |")
            problem(f"нет файла {rel}: не распаковано обновление?")
            continue
        got = sha(p)
        st = "совпадает" if got == want else "изменён"
        out.append(f"| {rel} | {st} | {ago(p.stat().st_mtime)} | {p.stat().st_size} |")
        if st == "изменён":
            problem(f"{rel} отличается от присланной версии")
    stale = [r for r in ("frontend/src/TaskCard.jsx", "frontend/src/streamFlow.js") if (ROOT / r).exists()]
    if stale:
        out.append("")
        out.append("Устаревшие файлы (можно удалить, в сборку не входят): " + ", ".join(stale))
    # импорты, которых нет
    out.append("")
    src = FRONT / "src"
    missing = []
    if src.exists():
        for f in list(src.glob("*.jsx")) + list(src.glob("*.js")):
            text = f.read_text(encoding="utf-8", errors="replace")
            for m in re.finditer(r"""from\s+['"](\./[^'"]+)['"]""", text):
                target = m.group(1)
                cands = [src / target, src / (target + ".js"), src / (target + ".jsx"), src / (target + ".css")]
                if not any(c.exists() for c in cands):
                    missing.append(f"{f.name}: импорт {target} не найден")
    if missing:
        out.append("Битые импорты:")
        out.extend(f"- {m}" for m in missing)
        for m in missing:
            problem(m)
    else:
        out.append("Битых импортов между файлами интерфейса нет.")
    # команды Tauri: вызываются из JS и зарегистрированы в Rust
    lib = TAURI / "src" / "lib.rs"
    if lib.exists() and src.exists():
        reg = lib.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"generate_handler!\[(.*?)\]", reg, re.S)
        registered = set()
        if m:
            registered = {x.strip().split("::")[-1] for x in m.group(1).split(",") if x.strip()}
        used = set()
        for f in src.glob("*.js*"):
            used |= set(re.findall(r"invoke\(\s*['\"]([a-z_0-9]+)['\"]", f.read_text(encoding="utf-8", errors="replace")))
            used |= set(re.findall(r"run\(\s*['\"]([a-z_0-9]+)['\"]", f.read_text(encoding="utf-8", errors="replace")))
        lacking = sorted(c for c in used if c not in registered)
        out.append("")
        out.append(f"Команд Tauri зарегистрировано: {len(registered)}, вызывается из интерфейса: {len(used)}.")
        if lacking:
            out.append("Вызываются, но не зарегистрированы в lib.rs: " + ", ".join(lacking))
            problem("не зарегистрированы команды: " + ", ".join(lacking))


# ---------- 3. git ----------
def section_git():
    h("3. Git")
    if not (ROOT / ".git").exists():
        out.append("Репозитория нет.")
        return
    for title, args in [("Ветка и последние коммиты", ["git", "log", "--oneline", "-n", "6", "--decorate"]),
                        ("Изменённые файлы (status)", ["git", "status", "--short"]),
                        ("Объём изменений (diff --stat)", ["git", "diff", "--stat"])]:
        _, text = run(args, timeout=30)
        out.append(f"**{title}**")
        code(text.strip() or "(пусто)", 40)


# ---------- 4. что менялось ----------
def section_recent():
    h(f"4. Файлы, менявшиеся за последние {DAYS} дн.")
    cutoff = time.time() - DAYS * 86400
    skip = {"node_modules", "target", "dist", ".git", "release", "gen"}
    items = []
    for base in (ROOT, FRONT, FRONT / "src", TAURI, TAURI / "src", TAURI / "capabilities"):
        if not base.exists():
            continue
        for p in base.iterdir():
            if p.is_file() and p.stat().st_mtime >= cutoff and p.name not in skip:
                items.append((p.stat().st_mtime, p))
    items.sort(reverse=True)
    for ts, p in items[:60]:
        out.append(f"- {p.relative_to(ROOT)} — {ago(ts)}")
    if not items:
        out.append("Ничего.")


# ---------- 5. лог сборки ----------
ERR = re.compile(r"(\berror(\[E\d+\])?:|\bfailed\b|panic|❌|Отказано|os error|не найден|cannot find|unresolved|expected .* found|Error:)", re.I)


def section_log():
    h("5. Лог последней сборки (BUILD_LOG.txt)")
    log = ROOT / "BUILD_LOG.txt"
    if not log.exists():
        out.append("Файла нет: сборка ещё не запускалась или лог удалён.")
        return
    out.append(f"Лог от {ago(log.stat().st_mtime)}.")
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    blocks = []
    i = 0
    while i < len(lines):
        if ERR.search(lines[i]) and not re.search(r"⚠|warning|предупрежд", lines[i], re.I):
            blocks.append("\n".join(lines[i:i + 8]))
            i += 8
        else:
            i += 1
    if blocks:
        out.append(f"Найдено мест с ошибками: {len(blocks)}. Первые:")
        for b in blocks[:6]:
            code(b, 12)
        problem(f"в логе сборки есть ошибки ({len(blocks)} мест), см. раздел 5")
    else:
        out.append("Ошибок в логе не найдено.")
    out.append("Конец лога:")
    code("\n".join(lines[-20:]), 20)
    if any("BUILD SUCCESS" in l for l in lines):
        out.append("Сборка в логе завершилась успешно.")


# ---------- 6. проверки сборок ----------
def parse_rust(text):
    errs = []
    lines = text.splitlines()
    for i, l in enumerate(lines):
        if re.match(r"^error(\[E\d+\])?:", l) and "aborting" not in l and "could not compile" not in l:
            errs.append("\n".join(lines[i:i + 9]))
    return errs


def section_builds(do_vite, do_cargo):
    h("6. Проверка сборки")
    if do_vite and (FRONT / "package.json").exists():
        code_, text = run(["npm", "run", "build"], cwd=FRONT, timeout=240)
        out.append(f"**Интерфейс (vite build): {'успешно' if code_ == 0 else 'ОШИБКА'}**")
        if code_ != 0:
            code(text[-3500:], 50)
            problem("vite build завершился с ошибкой (интерфейс не собирается)")
    elif do_vite:
        out.append("Интерфейс: package.json не найден.")
    if do_cargo and TAURI.exists():
        out.append("")
        out.append("Идёт cargo check…")
        print("cargo check: подождите, это может занять несколько минут…", flush=True)
        code_, text = run(["cargo", "check", "--message-format", "human", "--color", "never"], cwd=TAURI, timeout=1500)
        errs = parse_rust(text)
        warn = len(re.findall(r"^warning:", text, re.M))
        out.append(f"**Rust (cargo check): {'успешно' if code_ == 0 else 'ОШИБКИ'}**; предупреждений: {warn}")
        if code_ != 0:
            if errs:
                out.append(f"Ошибок: {len(errs)}. Первые:")
                for e in errs[:8]:
                    code(e, 12)
                problem(f"Rust не компилируется: ошибок {len(errs)}")
            else:
                code(text[-3500:], 50)
                problem("cargo check завершился с ошибкой")
    elif not do_cargo:
        out.append("")
        out.append("Проверка Rust пропущена. Чтобы увидеть ошибки Rust без сборки exe: python check_project.py --cargo")


# ---------- 7. данные приложения ----------
def section_appdata():
    h("7. Данные приложения (журнал, доступ к файлам)")
    bases = [Path(os.environ.get(k, "")) / "com.streamxr.desktop" for k in ("APPDATA", "LOCALAPPDATA") if os.environ.get(k)]
    found = False
    for d in bases:
        if not d.exists():
            continue
        found = True
        out.append(f"Папка: {mask(d)}")
        for p in sorted(d.iterdir()):
            if p.is_file():
                out.append(f"- {p.name} — {p.stat().st_size} Б, {ago(p.stat().st_mtime)}")
        j = d / "journal.jsonl"
        if j.exists():
            lines = j.read_text(encoding="utf-8", errors="replace").splitlines()
            types = {}
            for l in lines:
                try:
                    t = json.loads(l).get("type", "?")
                except json.JSONDecodeError:
                    t = "битая строка"
                types[t] = types.get(t, 0) + 1
            out.append(f"Журнал: событий {len(lines)}; по типам: {types}")
        r = d / "fs_roots.json"
        if r.exists():
            try:
                roots = json.loads(r.read_text(encoding="utf-8"))
                out.append("Доступ к папкам: " + "; ".join(f"{mask(x['path'])} ({'запись' if x.get('write') else 'чтение'})" for x in roots))
            except (json.JSONDecodeError, KeyError):
                out.append("fs_roots.json повреждён")
                problem("fs_roots.json повреждён")
        a = d / "fs_audit.log"
        if a.exists():
            out.append("Последние действия с файлами:")
            code("\n".join(a.read_text(encoding="utf-8", errors="replace").splitlines()[-10:]), 10)
    if not found:
        out.append("Папка данных не найдена: приложение ещё не запускалось или это не Windows.")


# ---------- 8. handoff ----------
def section_handoff():
    h("8. История сборок из HANDOFF.md")
    p = ROOT / "HANDOFF.md"
    if not p.exists():
        out.append("HANDOFF.md нет.")
        return
    text = p.read_text(encoding="utf-8", errors="replace")
    if "## История сборок" in text:
        tail = text.split("## История сборок", 1)[1].split("\n## ", 1)[0]
        code("\n".join(l for l in tail.splitlines() if l.startswith("- "))[-1500:], 12)


def main():
    args = set(sys.argv[1:])
    no_build = "--no-build" in args
    section_env()
    section_files()
    section_git()
    section_recent()
    section_log()
    section_builds(not no_build, "--cargo" in args)
    section_appdata()
    section_handoff()
    head = [f"# Диагностика StreamXR ({time.strftime('%Y-%m-%d %H:%M')})", "", "## Итог", ""]
    if problems:
        head.append(f"Найдено проблем: {len(problems)}")
        head.extend(f"{i}. {p}" for i, p in enumerate(problems, 1))
    else:
        head.append("Проблем не найдено.")
    REPORT.write_text("\n".join(head + out), encoding="utf-8")
    print(f"Готово: {REPORT}")
    print("Проблем:", len(problems))
    for p in problems:
        print(" -", p)


if __name__ == "__main__":
    main()
