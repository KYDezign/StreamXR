# -*- coding: utf-8 -*-
r"""Агент чистоты репозитория StreamXR (repo-hygiene).

Ищет в репозитории то, что не относится к разработке: резервные копии рядом с кодом, одноразовые
скрипты, случайные архивы и установщики, дубликаты, пустые папки, файлы, которые должны быть в
.gitignore, секреты в коде. Ничего не удаляет: подтверждённое переносится в карантин ВНЕ репозитория
(<родитель>\_StreamXR_quarantine\<время>\...) с манифестом, откуда `restore` возвращает всё назад.

  python repo_hygiene.py                     полный аудит, отчёт logs\hygiene_report.md
  python repo_hygiene.py --brief             то же, но коротко (для сборочного контура)
  python repo_hygiene.py apply [--medium] [--only=вид] [--yes]   без --yes только показывает план
  python repo_hygiene.py restore [ВРЕМЯ]     вернуть из карантина (без аргумента: список)

Файлы, помеченные «review», агент только показывает: решение за человеком.
Список исключений: hygiene_keep.txt в корне (по строке на путь или маску, # — комментарий).
Всё, что в нём, агент не показывает и не переносит.
"""
import datetime
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
QROOT = ROOT.parent / "_StreamXR_quarantine"
REPORT = ROOT / "logs" / "hygiene_report.md"

# Каталоги, в которые агент не заходит.
SKIP_DIRS = {".git", "node_modules", "target", "release", "legacy", "logs", "dist", "gen", ".venv", "venv", "_to_delete", "_snapshot"}
CACHE_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
# Файлы и папки проекта, которые нельзя трогать никогда.
PROTECTED = {
    "auto_builder.py", "check_project.py", "verify_python.py", "backlog.py", "agent_log.py", "dev_release.py",
    "repo_hygiene.py", "agent_pack.py", "README.md", "AGENT_RULES.md", "HANDOFF.md", "VERSION", "backlog.json",
    "BACKLOG.md", "requirements.txt", ".gitignore", "package.json", "package-lock.json", "Cargo.toml", "Cargo.lock",
    "tauri.conf.json", "streamxr.db", "vite.config.js", "index.html", "main.rs", "lib.rs", "build.rs",
}
PROTECTED_DIRS = ("agents/", "docs/", "streamxr/", "tests/", "tools/", "frontend/src/", "frontend/src-tauri/src/",
                  "frontend/src-tauri/capabilities/", "frontend/src-tauri/icons/", "assets/")
CODE_EXT = {".py", ".rs", ".js", ".jsx", ".json", ".toml", ".yml", ".yaml", ".ps1", ".bat", ".qml", ".html", ".css"}
SECRET_EXT = CODE_EXT | {".md", ".txt", ".env", ".cfg", ".ini"}
BACKUP_RE = re.compile(r"(\.bak($|[._-])|\.orig$|\.rej$|~$|\.swp$|\.tmp$|\.old$)", re.I)
ONESHOT_RE = re.compile(r"^(apply|patch|fix|add|hotfix|migrate|scratch|tmp|auto_fix)[_-].*\.(py|ps1|bat|js)$", re.I)
COPYNAME_RE = re.compile(r"(\(\d+\)|копия|[ _-]copy\b|_old\b|_new\b|_final|[ _-]backup\b)", re.I)
JUNK_NAMES = {"thumbs.db", "desktop.ini", ".ds_store", "nul"}
ARCHIVE_EXT = {".zip", ".7z", ".rar", ".tar", ".gz", ".exe", ".msi", ".iso", ".dmg"}
OFFICE_EXT = {".docx", ".xlsx", ".pptx", ".pdf", ".psd"}
GENERATED = {"check_report.md", "BUILD_LOG.txt"}
WANT_IGNORE = ["*.bak*", "*.orig", "*.rej", "Thumbs.db", "desktop.ini", ".DS_Store", "check_report.md", "update.zip", "__pycache__/", "_snapshot/", "_StreamXR_quarantine/"]
SECRET_RES = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)(api[_-]?key|secret|token|password|authorization)\s*[:=]\s*[\"'][A-Za-z0-9_\-/+=.]{24,}[\"']"),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}"),
    re.compile(r"\bghp_[A-Za-z0-9]{30,}"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}"),
]
MAX_KEEP_BACKUPS = 3


class F:
    def __init__(self, rel, kind, reason, conf, action, extra=""):
        self.rel, self.kind, self.reason, self.conf, self.action, self.extra = rel, kind, reason, conf, action, extra


def git(*args, stdin=None):
    """Запуск git. stdin передаётся байтами: на Windows текстовый режим добавил бы \r к путям."""
    try:
        data = stdin.encode("utf-8") if isinstance(stdin, str) else stdin
        r = subprocess.run(["git", *args], cwd=str(ROOT), input=data, capture_output=True, timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode, r.stdout.decode("utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return 127, ""


def rel_of(p):
    return p.relative_to(ROOT).as_posix()


def is_protected(rel):
    if Path(rel).name in PROTECTED or (rel + "/").startswith(PROTECTED_DIRS):
        return True
    return any(pd.startswith(rel + "/") for pd in PROTECTED_DIRS)  # родители защищённых папок


def walk():
    files, dirs = [], []
    for base, dn, fn in os.walk(ROOT):
        dn[:] = [d for d in dn if d not in SKIP_DIRS and d != QROOT.name]
        for d in dn:
            dirs.append(Path(base) / d)
        for f in fn:
            files.append(Path(base) / f)
    return files, dirs


def human(n):
    for u in ("Б", "КБ", "МБ", "ГБ"):
        if n < 1024 or u == "ГБ":
            return f"{n:.0f} {u}" if u == "Б" else f"{n:.1f} {u}"
        n /= 1024


def audit():
    out = []
    files, dirs = walk()
    rc, tr = git("ls-files", "-z")
    have_git = rc == 0
    tracked = set(x for x in tr.split("\0") if x) if have_git else set()
    rels = [rel_of(p) for p in files + dirs]
    ignored = set()
    if have_git and rels:
        _, ig = git("check-ignore", "--no-index", "-z", "--stdin", stdin="\0".join(rels) + "\0")
        ignored = set(x for x in ig.split("\0") if x)

    def under_ignored(rel):
        parts = rel.split("/")
        return any("/".join(parts[:i + 1]) in ignored for i in range(len(parts)))

    # корпус для проверки «на файл кто-нибудь ссылается»
    corpus = {}
    for p in files:
        if p.suffix.lower() in CODE_EXT and p.stat().st_size <= 1_000_000:
            try:
                corpus[rel_of(p)] = p.read_text(encoding="utf-8", errors="ignore").lower()
            except OSError:
                pass

    def referenced(rel):
        name = Path(rel).name.lower()
        stem = Path(rel).stem.lower()
        for other, text in corpus.items():
            if other != rel and not ONESHOT_RE.match(Path(other).name) and (name in text or stem in text):
                return other
        return ""

    build_dirs = set()
    for p in files:
        if p.suffix.lower() in (".rlib", ".rmeta", ".pdb") and not is_protected(rel_of(p)):
            parts = rel_of(p).split("/")
            if "deps" in parts[:-1]:
                build_dirs.add("/".join(parts[:parts.index("deps")]))
    for bd in sorted(build_dirs):
        if bd:
            out.append(F(bd, "артефакты сборки Rust", "копия папки target\\release (deps, .rlib, .exe), к исходникам не относится",
                         "medium", "quarantine"))
    now = datetime.datetime.now().timestamp()
    sizes = {}
    for p in files:
        rel = rel_of(p)
        name = p.name
        if any(rel.startswith(bd + "/") for bd in build_dirs if bd):
            continue
        try:
            st = p.stat()
        except OSError:
            continue
        sizes[rel] = st.st_size
        low = name.lower()
        prot = is_protected(rel)
        ign = under_ignored(rel)
        age = int((now - st.st_mtime) / 86400)
        if low in JUNK_NAMES:
            out.append(F(rel, "мусор ОС", "служебный файл системы", "high", "quarantine"))
            continue
        if BACKUP_RE.search(name):
            out.append(F(rel, "резервная копия", f"копия рядом с кодом ({age} дн.), живёт в git-статусе и сбивает проверки",
                         "high", "quarantine"))
            continue
        if prot:
            continue
        if ONESHOT_RE.match(name):
            ref = referenced(rel)
            if ref:
                out.append(F(rel, "скрипт", f"похож на одноразовый, но упомянут в {ref}", "info", "review"))
            else:
                out.append(F(rel, "одноразовый скрипт", f"нигде не упомянут, изменён {age} дн. назад", "medium", "quarantine"))
            continue
        if p.suffix.lower() in ARCHIVE_EXT and not ign:
            out.append(F(rel, "архив/установщик", "бинарный файл вне release\\, в репозиторий не относится", "medium", "quarantine"))
            continue
        if p.suffix.lower() in OFFICE_EXT and not ign:
            out.append(F(rel, "документ вне docs", "офисный файл или PDF не в docs\\ — проверить", "info", "review"))
            continue
        if name in GENERATED and not ign:
            out.append(F(rel, "генерируемый отчёт", "создаётся скриптами заново, место в .gitignore", "info", "gitignore"))
            continue
        if COPYNAME_RE.search(name) and not ign:
            out.append(F(rel, "похоже на копию", "в имени признак копии или версии (копия, old, new, final)", "medium", "review"))
            continue
        if "/" not in rel and p.suffix.lower() in {".py", ".ps1", ".bat"} and not ign and not referenced(rel):
            out.append(F(rel, "скрипт в корне", f"нигде не упомянут, изменён {age} дн. назад — нужен ли он проекту?", "info", "review"))
    # кэши, которые git не игнорирует
    gi_file = ROOT / ".gitignore"
    gi_names = set()
    if gi_file.exists():
        for l in gi_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            l = l.strip().rstrip("/").lstrip("/")
            if l and not l.startswith("#") and not l.startswith("!"):
                gi_names.add(l)
    for d in dirs:
        rel = rel_of(d)
        if d.name in CACHE_DIRS and not under_ignored(rel) and d.name not in gi_names:
            out.append(F(rel, "кэш", "кэш не в .gitignore", "high", "gitignore"))
    # пустые деревья каталогов (папка без единого файла внутри, учитывается самая верхняя)
    def tree_empty(d):
        for _, _, fn in os.walk(d):
            if fn:
                return False
        return True

    empties = set()
    for d in dirs:
        if d.name in CACHE_DIRS or is_protected(rel_of(d)):
            continue
        try:
            if tree_empty(d):
                empties.add(rel_of(d))
        except OSError:
            pass
    for rel in sorted(empties):
        if "/" in rel and "/".join(rel.split("/")[:-1]) in empties:
            continue
        out.append(F(rel, "пустая папка", "внутри нет ни одного файла, к проекту не относится", "medium", "quarantine"))
    # логи резервных копий скриптов
    logs = ROOT / "logs"
    if logs.is_dir():
        bk = sorted([d for d in logs.iterdir() if d.is_dir() and re.search(r"_backup_\d", d.name)],
                    key=lambda d: d.stat().st_mtime, reverse=True)
        for d in bk[MAX_KEEP_BACKUPS:]:
            out.append(F(rel_of(d), "старая копия скрипта", f"в logs\\ больше {MAX_KEEP_BACKUPS} копий, это старая", "high", "quarantine"))
    # отслеживается, хотя игнорируется
    if have_git:
        _, ci = git("ls-files", "-ci", "--exclude-standard", "-z")
        for rel in [x for x in ci.split("\0") if x]:
            out.append(F(rel, "в git, но в .gitignore", "файл отслеживается, хотя игнорируется",
                         "medium", "untrack", f"git rm --cached \"{rel}\""))
    # дубликаты по содержимому
    by_hash = {}
    for p in files:
        rel = rel_of(p)
        if under_ignored(rel) or p.name in ("__init__.py", ".gitkeep") or "icons/" in rel or p.name.endswith(".lock"):
            continue
        if 200 <= sizes.get(rel, 0) <= 20_000_000:
            try:
                h = hashlib.sha256(p.read_bytes()).hexdigest()
            except OSError:
                continue
            by_hash.setdefault(h, []).append(rel)
    for group in by_hash.values():
        if len(group) > 1:
            out.append(F(group[0], "дубликат", "одинаковое содержимое: " + ", ".join(group[1:]), "info", "review"))
    # крупные файлы
    for rel, sz in sizes.items():
        if sz >= 5_000_000 and not under_ignored(rel) and not rel.startswith("frontend/src-tauri/icons"):
            out.append(F(rel, "крупный файл", human(sz) + ", не в .gitignore", "info", "review"))
    # секреты
    for p in files:
        rel = rel_of(p)
        if under_ignored(rel) or p.suffix.lower() not in SECRET_EXT or sizes.get(rel, 0) > 1_000_000:
            continue
        if rel.startswith("tests/") or "redact" in p.name.lower() or p.name == "repo_hygiene.py":
            continue
        try:
            lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        for i, line in enumerate(lines, 1):
            if "re.compile" in line or "regex" in line.lower():
                continue
            if any(rx.search(line) for rx in SECRET_RES):
                out.append(F(rel, "секрет?", f"строка {i} похожа на ключ или пароль (значение не показывается)", "high", "review"))
                break
    out = [f for f in out if f.kind == "артефакты сборки Rust" or not any(f.rel.startswith(bd + "/") for bd in build_dirs if bd)]
    # пробелы в .gitignore
    gi = ROOT / ".gitignore"
    present = set(l.strip() for l in gi.read_text(encoding="utf-8", errors="ignore").splitlines()) if gi.exists() else set()
    missing = [w for w in WANT_IGNORE if w not in present]
    if missing:
        out.append(F(".gitignore", "пробелы в .gitignore", "не хватает строк: " + ", ".join(missing), "medium", "gitignore",
                     "\n".join(missing)))
    keep_file = ROOT / "hygiene_keep.txt"
    if keep_file.exists():
        pats = [l.strip() for l in keep_file.read_text(encoding="utf-8", errors="ignore").splitlines()
                if l.strip() and not l.strip().startswith("#")]
        out = [f for f in out if not any(fnmatch.fnmatch(f.rel, pt) or f.rel == pt.rstrip("/") for pt in pats)]
    return out, {"files": len(files), "dirs": len(dirs), "git": have_git}


def write_report(items, meta, brief=False):
    order = {"high": 0, "medium": 1, "info": 2}
    items = sorted(items, key=lambda f: (order[f.conf], f.kind, f.rel))
    counts = {}
    for f in items:
        counts[f.kind] = counts.get(f.kind, 0) + 1
    lines = ["# Отчёт чистоты репозитория", "",
             f"Время: {datetime.datetime.now():%Y-%m-%d %H:%M}. Проверено файлов: {meta['files']}, папок: {meta['dirs']}. "
             + ("git найден." if meta["git"] else "git не найден: проверки git пропущены."), ""]
    if not items:
        lines.append("Замечаний нет. Репозиторий в порядке.")
    else:
        lines.append("Итого по видам: " + "; ".join(f"{k} — {v}" for k, v in sorted(counts.items())) + ".")
        lines.append("")
        lines.append("| уверенность | вид | путь | причина | действие |")
        lines.append("|---|---|---|---|---|")
        for f in items:
            lines.append(f"| {f.conf} | {f.kind} | `{f.rel}` | {f.reason} | {f.action} |")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    auto = sum(1 for f in items if f.action == "quarantine" and f.conf == "high")
    med = sum(1 for f in items if f.action == "quarantine" and f.conf == "medium")
    print(f"Чистота репозитория: замечаний {len(items)}. В карантин: уверенно {auto}, с оговорками {med}.")
    shown = 2 if brief else 4
    groups = {}
    for f in items:
        groups.setdefault((f.conf, f.kind), []).append(f)
    for (conf, kind), g in sorted(groups.items(), key=lambda kv: (order[kv[0][0]], kv[0][1])):
        print(f"  [{conf}] {kind}: {len(g)}")
        for f in g[:shown]:
            print(f"      {f.rel} — {f.reason}")
        if len(g) > shown:
            print(f"      … ещё {len(g) - shown}")
    gone = [f.rel for f in items if f.action == "untrack" and (ROOT / f.rel).exists()]
    if gone:
        cmd = "git rm --cached -- " + " ".join('"' + r + '"' for r in gone)
        print("Снять с учёта git (файлы останутся на диске): " + cmd)
        with REPORT.open("a", encoding="utf-8") as fh:
            fh.write("\nКоманда для «в git, но в .gitignore»:\n\n    " + cmd + "\n")
    print("Отчёт со всеми пунктами: " + str(REPORT))
    if auto or med:
        print("Убрать: python repo_hygiene.py apply --yes (уверенные) или apply --medium --yes (с оговорками).")
    return items


def fix_gitignore(items):
    gi = ROOT / ".gitignore"
    for f in items:
        if f.kind == "пробелы в .gitignore":
            text = gi.read_text(encoding="utf-8", errors="ignore") if gi.exists() else ""
            add = [l for l in f.extra.splitlines() if l and l not in text]
            if add:
                gi.write_text(text.rstrip("\n") + "\n\n# repo-hygiene\n" + "\n".join(add) + "\n", encoding="utf-8", newline="\n")
                print(".gitignore: добавлено строк " + str(len(add)))


def apply(items, medium, yes, only=""):
    pick = [f for f in items if f.action == "quarantine" and (f.conf == "high" or (medium and f.conf == "medium"))]
    pick = [f for f in pick if f.kind in ("резервная копия", "мусор ОС") or not is_protected(f.rel)]
    if only:
        pick = [f for f in pick if only.lower() in f.kind.lower()]
    if not pick:
        print("В карантин переносить нечего.")
    else:
        print("План переноса в карантин (" + str(QROOT) + "):")
        for f in pick:
            print(f"  {f.rel}  ({f.kind})")
    if not yes:
        print("Это только план. Выполнить: добавьте --yes.")
        return
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    moved = []
    for f in pick:
        src = ROOT / f.rel
        dst = QROOT / ts / f.rel
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            moved.append({"rel": f.rel, "kind": f.kind, "reason": f.reason})
        except OSError as e:
            print(f"  не перенесён {f.rel}: {e}")
    if moved:
        (QROOT / ts / "manifest.json").write_text(json.dumps({"ts": ts, "root": str(ROOT), "items": moved},
                                                             ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Перенесено: {len(moved)}. Вернуть: python repo_hygiene.py restore {ts}")
    fix_gitignore(items)
    if moved:
        print("В git эти удаления появятся в статусе: проверьте git status и закоммитьте.")


def restore(arg):
    if not QROOT.is_dir():
        print("Карантина нет.")
        return
    stamps = sorted(d.name for d in QROOT.iterdir() if (d / "manifest.json").exists())
    if not arg:
        print("Карантин: " + (", ".join(stamps) if stamps else "пусто") + ". Вернуть: python repo_hygiene.py restore ВРЕМЯ")
        return
    mf = QROOT / arg / "manifest.json"
    if not mf.exists():
        print("Нет такого карантина: " + arg)
        return
    data = json.loads(mf.read_text(encoding="utf-8"))
    for it in data["items"]:
        src, dst = QROOT / arg / it["rel"], ROOT / it["rel"]
        if dst.exists():
            print("  пропущено, на месте уже есть: " + it["rel"])
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        print("  возвращено: " + it["rel"])


def main(argv):
    cmd = argv[0] if argv and not argv[0].startswith("--") else "audit"
    flags = set(a for a in argv if a.startswith("--"))
    if cmd == "restore":
        restore(argv[1] if len(argv) > 1 else "")
        return 0
    items, meta = audit()
    items = write_report(items, meta, brief="--brief" in flags)
    if cmd == "apply":
        only = next((a.split("=", 1)[1] for a in argv if a.startswith("--only=")), "")
        apply(items, "--medium" in flags or bool(only), "--yes" in flags, only)
    if "--check" in flags:
        return 1 if any(f.conf == "high" for f in items) else 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
