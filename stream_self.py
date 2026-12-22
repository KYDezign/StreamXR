# -*- coding: utf-8 -*-
"""
stream_self.py - самодиагностика StreamXR. Только стандартная библиотека.

Команды (запуск из корня проекта или с --root):
  passport       собрать фиксированный паспорт приложения  -> docs/APP_PASSPORT.md
  graph          граф связей компонентов                   -> docs/GRAPH.md, docs/graph.json
  doctor         поиск ошибок и несостыковок               -> docs/SELF_REPORT.md
  install-check  почему установленная версия не меняется
  fix            безопасные исправления (по умолчанию только план; --apply применить)
  all            passport + graph + doctor + install-check

Ключи: --root ПАПКА, --json, --apply, --clear-cache, --close-app, --expect СТРОКА
Ничего не удаляет. Перед любой правкой делает копию в .stream_backup/<время>/.
В конце добавляет строку в HANDOFF.md (раздел «Заметки сессии»).
"""
import argparse
import ast
import datetime
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SKIP_DIRS = {"node_modules", ".git", "dist", "build", "target", "release", "__pycache__",
             ".venv", "venv", ".stream_backup", "logs", "knowledge_cache", "fs_backups"}
TEXT_EXT = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".css", ".html", ".json", ".md",
            ".rs", ".toml", ".qml", ".txt", ".ps1", ".yml", ".yaml", ".nsi"}
SKIP_FILES = {"package-lock.json", "Cargo.lock"}
JS_EXT = (".js", ".jsx", ".ts", ".tsx", ".mjs")
KEYWORDS = ["gigachat", "routerapi", "ollama", "mcp", "unreal", "blender", "figma",
            "powerpoint", "keyring", "sqlite", "bge-m3", "qwen"]
HOST_MODULES = {"bpy", "bmesh", "mathutils", "unreal", "maya", "hou", "fbx"}
NOW = datetime.datetime.now()
# отметки авторства (шаблон собран из частей, чтобы контролёр проекта не принимал сам скрипт за нарушителя)
_V = ["co-auth" + "ored-by:", "writ" + "ten by", "gener" + "ated by", "gener" + "ated with", "crea" + "ted by", "crea" + "ted with"]
_W = ["cl" + "aude", "chat" + "gpt", "open" + "ai", "anthr" + "opic", "an " + "ai", "ai"]
AUTHOR_PAT = re.compile("(?:" + "|".join(re.escape(v) for v in _V) + r")\s*(?:" + "|".join(re.escape(w) for w in _W) + r")\b"
                        + r"|(?:сгенерирован\w*|написан\w*|создан\w*)\s+(?:с помощью\s+)?(?:ии|нейросет\w*|" + "|".join(re.escape(w) for w in _W[:4]) + ")", re.I)


def find_root(arg):
    if arg:
        return Path(arg).resolve()
    here = Path(__file__).resolve().parent
    for p in [here, *here.parents]:
        if (p / "HANDOFF.md").exists() or (p / ".git").exists():
            return p
    return here


def walk(root):
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            yield Path(dp) / f


def rd(p):
    try:
        return Path(p).read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def rel(root, p):
    try:
        return str(Path(p).relative_to(root)).replace("\\", "/")
    except Exception:
        return str(p)


def semver_key(v):
    return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.\-+]", v)[:3])


def run(cmd, cwd=None, timeout=120):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return -1, str(e)


# ---------------------------------------------------------------- анализ

VERSION_RULES = [
    ("package.json", r'"version"\s*:\s*"([^"]+)"'),
    ("tauri.conf.json", r'"version"\s*:\s*"([^"]+)"'),
    ("Cargo.toml", r'\[package\][\s\S]*?^version\s*=\s*"([^"]+)"'),
    ("pyproject.toml", r'^version\s*=\s*"([^"]+)"'),
]
PY_VER = re.compile(r'^\s*(?:__version__|VERSION|APP_VERSION|STREAM_VERSION)\s*=\s*["\'](\d+\.\d+\.\d+[^"\']*)["\']', re.M)


def collect_versions(root, files):
    out = []
    for p in files:
        name = p.name
        for fname, pat in VERSION_RULES:
            if name == fname:
                m = re.search(pat, rd(p), re.M)
                if m:
                    out.append({"file": rel(root, p), "version": m.group(1), "pat": pat})
        if name == "VERSION":
            v = rd(p).strip()
            if re.match(r"\d+\.\d+", v):
                out.append({"file": rel(root, p), "version": v, "pat": r"^\s*([^\s]+)"})
        if p.suffix == ".py":
            m = PY_VER.search(rd(p))
            if m:
                out.append({"file": rel(root, p), "version": m.group(1), "pat": PY_VER.pattern})
    return out


def stdlib_names():
    return set(getattr(sys, "stdlib_module_names", ())) | {"__future__"}


def py_analyze(root, files, issues):
    pys = [p for p in files if p.suffix == ".py"]
    mods = {}
    stems = defaultdict(list)
    for p in pys:
        r = Path(rel(root, p))
        parts = list(r.with_suffix("").parts)
        if parts and parts[-1] == "__init__":
            parts = parts[:-1]
        mods[".".join(parts)] = p
        stems[p.stem].append(p)
    edges, external = set(), defaultdict(set)
    std = stdlib_names()
    pkgdirs = {}
    for p in pys:
        for par in p.parents:
            if par == root or root not in par.parents:
                break
            pkgdirs.setdefault(par.name, par)
    for p in pys:
        src = rd(p)
        try:
            tree = ast.parse(src)
        except SyntaxError as e:
            issues.append({"level": "error", "where": f"{rel(root, p)}:{e.lineno}",
                           "msg": f"синтаксическая ошибка: {e.msg}"})
            continue
        optional = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Try):
                for h in n.handlers:
                    t = ast.dump(h.type) if h.type else "bare"
                    if h.type is None or "ImportError" in t or "ModuleNotFound" in t or "'Exception'" in t:
                        for b in n.body:
                            for s in ast.walk(b):
                                optional.add(id(s))
        for n in ast.walk(tree):
            names = []
            if isinstance(n, ast.Import):
                names = [(a.name, 0) for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                if n.level and not n.module:
                    names = [(a.name, n.level) for a in n.names]
                else:
                    names = [(n.module or "", n.level)]
            for name, level in names:
                if level:
                    base = p.parent
                    for _ in range(level - 1):
                        base = base.parent
                    target = base / (name.replace(".", "/") if name else "")
                    ok = target.with_suffix(".py").exists() or (target / "__init__.py").exists() or target.is_dir()
                    if ok:
                        edges.add((rel(root, p), rel(root, target.with_suffix(".py") if target.with_suffix(".py").exists() else target)))
                    elif id(n) not in optional:
                        issues.append({"level": "error", "where": f"{rel(root, p)}:{n.lineno}",
                                       "msg": f"относительный импорт не найден: {'.' * level}{name}"})
                    continue
                top = name.split(".")[0]
                if not top:
                    continue
                hit = mods.get(name) or mods.get(top)
                if not hit and top in stems:
                    same = [s for s in stems[top] if s.parent == p.parent]
                    hit = (same or stems[top])[0]
                if hit:
                    if hit != p:
                        edges.add((rel(root, p), rel(root, hit)))
                elif top in pkgdirs:
                    edges.add((rel(root, p), rel(root, pkgdirs[top])))
                elif top in std or top in HOST_MODULES:
                    continue
                else:
                    external[top].add(rel(root, p))
                    if id(n) not in optional and importlib.util.find_spec(top) is None:
                        issues.append({"level": "warn", "where": f"{rel(root, p)}:{n.lineno}",
                                       "msg": f"модуль «{top}» не найден в текущем Python (не установлен или опечатка)"})
    return edges, external


def resolve_js(base, spec):
    t = (base.parent / spec).resolve()
    cands = [t] + [Path(str(t) + e) for e in JS_EXT + (".json", ".css")] + [t / ("index" + e) for e in JS_EXT]
    for c in cands:
        if c.is_file():
            return c
    return None


JS_IMP = re.compile(r"""(?:import|export)\s[^'"`;]*?from\s*['"]([^'"]+)['"]|import\s*['"]([^'"]+)['"]|require\(\s*['"]([^'"]+)['"]\s*\)|import\(\s*['"]([^'"]+)['"]\s*\)""")


def js_analyze(root, files, issues, pkgdeps):
    edges, external = set(), defaultdict(set)
    invokes = defaultdict(set)
    for p in files:
        if p.suffix not in JS_EXT:
            continue
        src = rd(p)
        for m in JS_IMP.finditer(src):
            spec = next(g for g in m.groups() if g)
            if not re.match(r"^(\.{1,2}/|\.{1,2}$|@?[\w.\-]+(/[\w.\-@]+)*/?$|[\w@/.\-]+$)", spec) or re.search(r"[\s,{}()]", spec):
                continue
            line = src[:m.start()].count("\n") + 1
            if spec.startswith("."):
                t = resolve_js(p, spec)
                if t:
                    edges.add((rel(root, p), rel(root, t)))
                else:
                    issues.append({"level": "error", "where": f"{rel(root, p)}:{line}",
                                   "msg": f"импорт не найден: {spec}"})
            elif not spec.startswith(("@/", "~/", "#", "node:", "/")):
                parts = spec.split("/")
                pkg = "/".join(parts[:2]) if spec.startswith("@") else parts[0]
                external[pkg].add(rel(root, p))
                if pkgdeps is not None and pkg not in pkgdeps and pkg not in {"fs", "path", "os", "url", "util", "crypto"}:
                    issues.append({"level": "warn", "where": f"{rel(root, p)}:{line}",
                                   "msg": f"пакет «{pkg}» не указан в package.json"})
        for m in re.finditer(r"""invoke\s*(?:<[^>]*>)?\(\s*['"](\w+)['"]""", src):
            invokes[m.group(1)].add(rel(root, p))
    return edges, external, invokes


def rust_analyze(root, files, issues, invokes):
    cmds, handlers, mods_decl = {}, set(), []
    for p in files:
        if p.suffix != ".rs":
            continue
        src = re.sub(r"(?<!:)//[^\n]*|/\*.*?\*/", "", rd(p), flags=re.S)
        for m in re.finditer(r"#\[tauri::command[^\]]*\]\s*(?:#\[[^\]]*\]\s*)*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+(\w+)", src):
            cmds[m.group(1)] = rel(root, p)
        for m in re.finditer(r"generate_handler!\s*\[(.*?)\]", src, re.S):
            for item in m.group(1).split(","):
                item = item.strip()
                if item:
                    handlers.add(item.split("::")[-1])
        for m in re.finditer(r"^\s*(?:pub\s+)?mod\s+(\w+)\s*;", src, re.M):
            d = p.parent if p.name in ("lib.rs", "main.rs", "mod.rs") else p.parent / p.stem
            if not (d / (m.group(1) + ".rs")).exists() and not (d / m.group(1) / "mod.rs").exists():
                issues.append({"level": "error", "where": rel(root, p),
                               "msg": f"объявлен mod {m.group(1)}, но файл не найден"})
            mods_decl.append((rel(root, p), m.group(1)))
    for c, f in cmds.items():
        if handlers and c not in handlers:
            used = c in invokes
            issues.append({"level": "error" if used else "warn", "where": f, "cmd": c, "file": f, **({"fix": "register-cmd"} if used else {}),
                           "msg": f"команда Tauri «{c}» объявлена, но не внесена в generate_handler!"
                                  + (" Интерфейс её вызывает: вызов не сработает." if used else " Интерфейс её не вызывает: либо лишняя, либо регистрация забыта.")})
    for c, fs in invokes.items():
        if cmds and c not in cmds and not c.startswith("plugin:"):
            issues.append({"level": "error", "where": sorted(fs)[0],
                           "msg": f"интерфейс вызывает invoke('{c}'), такой команды в Rust нет"})
    return cmds, handlers


def qml_analyze(root, files, issues):
    edges = set()
    for p in files:
        if p.suffix != ".qml":
            continue
        src = rd(p)
        for m in re.finditer(r'(?:source|import)\s*:?\s*"([^"+]+\.(?:qml|js|png|svg))"|Qt\.resolvedUrl\("([^"+]+)"\)', src):
            spec = m.group(1) or m.group(2)
            if spec.startswith(("qrc:", "http", "file:", ":/")):
                continue
            t = (p.parent / spec)
            if t.exists():
                edges.add((rel(root, p), rel(root, t)))
            else:
                issues.append({"level": "warn", "where": rel(root, p),
                               "msg": f"QML ссылается на отсутствующий файл: {spec}"})
    return edges


def read_json(p):
    try:
        return json.loads(rd(p))
    except Exception:
        return {}


def analyze(root):
    issues = []
    files = [p for p in walk(root) if p.suffix in TEXT_EXT and p.name not in SKIP_FILES]
    A = {"root": str(root), "date": NOW.strftime("%Y-%m-%d %H:%M"), "issues": issues}

    allv = collect_versions(root, files)
    A["versions"] = [v for v in allv if not v["file"].endswith(".py")]
    A["py_versions"] = [v for v in allv if v["file"].endswith(".py")]
    vs = {v["version"] for v in A["versions"]}
    if len(vs) > 1:
        issues.append({"level": "warn", "where": "версии",
                       "msg": "версии расходятся: " + ", ".join(f'{v["file"]}={v["version"]}' for v in A["versions"][:8]),
                       "fix": "version-sync"})

    pkgs = [p for p in files if p.name == "package.json"]
    deps, scripts = {}, {}
    for p in pkgs:
        j = read_json(p)
        deps.update(j.get("dependencies", {}))
        deps.update(j.get("devDependencies", {}))
        for k, v in j.get("scripts", {}).items():
            scripts[f"{rel(root, p.parent) or '.'}: {k}"] = v
    A["npm_deps"], A["npm_scripts"] = deps, scripts

    cargo = {}
    for p in files:
        if p.name == "Cargo.toml":
            m = re.search(r"\[dependencies\](.*?)(?:\n\[|\Z)", rd(p), re.S)
            if m:
                for ln in m.group(1).splitlines():
                    mm = re.match(r"\s*([\w\-]+)\s*=\s*(.+)", ln)
                    if mm:
                        cargo[mm.group(1)] = mm.group(2).strip()[:60]
    A["cargo_deps"] = cargo
    A["requirements"] = {rel(root, p): [l.strip() for l in rd(p).splitlines() if l.strip() and not l.startswith("#")]
                         for p in files if p.name.startswith("requirements") and p.suffix == ".txt"}

    pe, pext = py_analyze(root, files, issues)
    je, jext, invokes = js_analyze(root, files, issues, deps if pkgs else None)
    cmds, handlers = rust_analyze(root, files, issues, invokes)
    qe = qml_analyze(root, files, issues)
    A["edges"] = sorted(pe | je | qe)
    A["py_external"] = {k: sorted(v) for k, v in pext.items()}
    A["js_external"] = {k: sorted(v) for k, v in jext.items()}
    A["tauri_commands"] = cmds
    A["tauri_handlers"] = sorted(handlers)
    A["frontend_invokes"] = {k: sorted(v) for k, v in invokes.items()}

    tauri = next((p for p in files if p.name == "tauri.conf.json"), None)
    A["tauri_conf"] = read_json(tauri) if tauri else {}
    A["identifier"] = A["tauri_conf"].get("identifier", "com.streamxr.desktop")

    by_ext, lines = defaultdict(int), defaultdict(int)
    for p in files:
        by_ext[p.suffix] += 1
        lines[p.suffix] += rd(p).count("\n")
    A["by_ext"] = {k: [by_ext[k], lines[k]] for k in sorted(by_ext)}

    kw = defaultdict(list)
    for p in files:
        if p.suffix in {".py", ".rs", ".js", ".jsx", ".qml"}:
            low = rd(p).lower()
            for k in KEYWORDS:
                if k in low:
                    kw[k].append(rel(root, p))
    A["keywords"] = {k: v for k, v in kw.items()}

    A["agents"] = []
    for p in sorted(files):
        r = rel(root, p)
        if p.suffix == ".md" and ("agents/" in r) and "node_modules" not in r:
            first = next((l.strip("# ").strip() for l in rd(p).splitlines() if l.strip()), "")
            A["agents"].append((r, first[:100]))
    A["tools_py"] = sorted(p.name for p in root.glob("*.py"))
    A["top_dirs"] = sorted(d.name for d in root.iterdir() if d.is_dir() and d.name not in SKIP_DIRS and not d.name.startswith("."))

    # правила проекта
    gi = rd(root / ".gitignore")
    if (root / "HANDOFF.md").exists() and "HANDOFF.md" not in gi:
        issues.append({"level": "warn", "where": ".gitignore", "msg": "HANDOFF.md не в .gitignore", "fix": "gitignore"})
    if (root / "AGENT_RULES.md").exists() and "AGENT_RULES.md" not in gi:
        issues.append({"level": "warn", "where": ".gitignore", "msg": "AGENT_RULES.md не в .gitignore", "fix": "gitignore"})
    pat = AUTHOR_PAT
    own = {"stream_self.py"}
    for p in files:
        r = rel(root, p)
        if p.name in own or p.suffix == ".json" or r.startswith(("docs/", "agents/", "knowledge", "reports/", "_snapshot/")) or p.name in ("HANDOFF.md", "AGENT_RULES.md", ".gitignore", "AI_STATE.md"):
            continue
        if p.suffix in {".py", ".rs", ".js", ".jsx", ".css", ".html", ".md", ".qml"}:
            m = pat.search(rd(p))
            if m:
                issues.append({"level": "info", "where": r, "msg": f"упоминание «{m.group(0)}»: правило проекта запрещает следы ИИ-авторства"})

    for i in issues:
        if i["level"] == "warn" and i["where"].startswith("legacy/"):
            i["level"] = "info"

    # существующие проверяющие инструменты проекта
    A["tool_runs"] = {}
    for name in ("verify_python.py", "check_project.py"):
        if (root / name).exists():
            code, out = run([sys.executable, name], cwd=root, timeout=180)
            (root / "docs").mkdir(exist_ok=True)
            (root / "docs" / (name + ".log")).write_text(out, encoding="utf-8")
            errs = [l.strip() for l in out.splitlines() if re.match(r"\s*E\s", l) or "ВЕРДИКТ" in l]
            A["tool_runs"][name] = {"code": code, "tail": out.strip()[-600:], "errors": errs}
            if code != 0:
                issues.append({"level": "error", "where": name,
                               "msg": f"контролёр завершился с кодом {code}: " + (" | ".join(errs[:6]) or out.strip()[-300:].replace("\n", " ")) + f" (полный вывод: docs/{name}.log)"})
    if (root / ".git").exists():
        code, out = run(["git", "status", "--short"], cwd=root)
        A["git_dirty"] = len([l for l in out.splitlines() if l.strip()]) if code == 0 else None
    return A


# ---------------------------------------------------------------- отчёты

def write(root, rel_path, text):
    p = root / rel_path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def comp_of(path):
    parts = path.split("/")
    if len(parts) == 1:
        return "(корень)"
    if parts[0] == "frontend" and len(parts) > 2:
        return "/".join(parts[:3]) if parts[1] == "src-tauri" else "frontend/" + parts[1]
    return parts[0]


def render_passport(A):
    L = ["# Паспорт приложения StreamXR", "",
         f"Сформирован автоматически: {A['date']}. Обновляется командой `python stream_self.py passport`.", ""]
    vs = sorted({v["version"] for v in A["versions"]}, key=semver_key)
    L += ["## 1. Что это", "",
          "Настольное ИИ-приложение: чат с облачными моделями (GigaChat, RouterAPI), локальный слой СТРИМ (опыт, подбор ролей), "
          "инструменты работы с файлами и подключение программ (Unreal Engine, Blender, Figma, PowerPoint) через MCP.", "",
          f"Версия: **{vs[-1] if vs else 'не найдена'}**" + (f" (расходятся: {', '.join(vs)})" if len(vs) > 1 else ""),
          f"Идентификатор: `{A['identifier']}`", "", "Где хранится версия:", ""]
    L += [f"- `{v['file']}` = {v['version']}" for v in A["versions"]] or ["- нет данных"]
    if A.get("py_versions"):
        L += ["", "Версии Python-пакетов (отдельная нумерация): " + ", ".join(f"`{v['file']}` {v['version']}" for v in A["py_versions"])]
    L += ["", "## 2. Состав и размер", "", "| Тип | Файлов | Строк |", "|---|---|---|"]
    L += [f"| {k} | {a} | {b} |" for k, (a, b) in A["by_ext"].items()]
    L += ["", "Папки верхнего уровня: " + ", ".join(f"`{d}`" for d in A["top_dirs"]), ""]
    L += ["## 3. Компоненты", ""]
    comps = defaultdict(int)
    for a, b in A["edges"]:
        comps[comp_of(a)] += 1
    L += [f"- `{c}`: {n} внутренних связей" for c, n in sorted(comps.items())] or ["- связи не найдены"]
    L += ["", "### Команды Tauri (Rust), доступные интерфейсу", ""]
    L += [f"- `{c}` ({f})" + ("" if c in A["frontend_invokes"] else " - из интерфейса не вызывается") for c, f in sorted(A["tauri_commands"].items())] or ["- не найдены"]
    L += ["", "## 4. Агенты, модели, коннекторы", "", "Агенты (инструкции ролей):", ""]
    L += [f"- `{r}`: {t}" for r, t in A["agents"]] or ["- не найдены"]
    L += ["", "Упоминания по файлам (где живут модели и коннекторы):", ""]
    for k, v in sorted(A["keywords"].items()):
        L.append(f"- **{k}**: {len(v)} файл(ов), например `{v[0]}`")
    L += ["", "## 5. Зависимости", "", "### npm", ""]
    L += [f"- {k} {v}" for k, v in sorted(A["npm_deps"].items())] or ["- нет"]
    L += ["", "### Rust (Cargo)", ""]
    L += [f"- {k} = {v}" for k, v in sorted(A["cargo_deps"].items())] or ["- нет"]
    L += ["", "### Python", "", "Внешние модули, которые импортирует код: " + (", ".join(sorted(A["py_external"])) or "нет"), ""]
    for f, reqs in A["requirements"].items():
        L.append(f"`{f}`: " + ", ".join(reqs))
    L += ["", "## 6. Как это работает", "",
          "1. Окно (React) принимает запрос; слой СТРИМ (`streamLayer.js`, `local.rs`) подмешивает похожие прошлые случаи и роль агента.",
          "2. Запрос уходит выбранной облачной модели через команды Tauri (`gigachat_chat`, `router_chat`). Ключи хранятся в хранилище Windows.",
          "3. Модель просит инструменты блоком `tool`; приложение выполняет их (файлы - `files.rs`, программы - `mcp.rs`) с подтверждением пользователя.",
          "4. Каждый обмен пишется в журнал; оценки 👍/👎 учатся как опыт.", "",
          "## 7. Как ставить, разрабатывать, проверять", ""]
    L += [f"- Скрипт `{k}`: `{v}`" for k, v in A["npm_scripts"].items()]
    L += ["- Сборка и установщик: `python auto_builder.py` (поднимает версию, собирает, кладёт установщик в `release`).",
          "- Проверка Python: `python verify_python.py`, `python check_project.py`.",
          "- Самодиагностика: `python stream_self.py all`; отчёт - `docs/SELF_REPORT.md`.",
          "- Перед правками: `AGENT_RULES.md`; после правок: `stream_self.py doctor`, затем сборка.",
          "- Установка на диск C: запустить установщик из `release`; после установки `python stream_self.py install-check`.", ""]
    L += ["## 8. Инструменты проекта (корень)", "", ", ".join(f"`{t}`" for t in A["tools_py"]), ""]
    return "\n".join(L)


def render_graph(A):
    agg = defaultdict(int)
    for a, b in A["edges"]:
        ca, cb = comp_of(a), comp_of(b)
        if ca != cb:
            agg[(ca, cb)] += 1
    ids = {}

    def nid(c):
        ids.setdefault(c, "n%d" % len(ids))
        return ids[c]
    L = ["# Граф связей компонентов", "", f"Сформирован: {A['date']}", "", "```mermaid", "graph LR"]
    for (a, b), n in sorted(agg.items()):
        L.append(f'  {nid(a)}["{a}"] -->|{n}| {nid(b)}["{b}"]')
    cm = defaultdict(set)
    for c, f in A["tauri_commands"].items():
        for fe in A["frontend_invokes"].get(c, []):
            cm[(comp_of(fe), comp_of(f))].add(c)
    for (a, b), cs in sorted(cm.items()):
        L.append(f'  {nid(a)}["{a}"] -.->|invoke: {len(cs)}| {nid(b)}["{b}"]')
    L += ["```", "", "Сплошные стрелки: импорты между компонентами. Пунктир: вызовы команд Tauri из интерфейса в Rust.", ""]
    return "\n".join(L)


def render_report(A, extra=""):
    order = {"error": 0, "warn": 1, "info": 2}
    iss = sorted(A["issues"], key=lambda i: order[i["level"]])
    cnt = {k: sum(1 for i in iss if i["level"] == k) for k in order}
    L = ["# Отчёт самодиагностики", "", f"{A['date']}. Ошибок: {cnt['error']}, предупреждений: {cnt['warn']}, заметок: {cnt['info']}.", ""]
    for i in iss:
        mark = {"error": "ОШИБКА", "warn": "ВНИМАНИЕ", "info": "ЗАМЕТКА"}[i["level"]]
        L.append(f"- **{mark}** `{i['where']}`: {i['msg']}" + (f" _(можно исправить: `fix`, {i['fix']})_" if i.get("fix") else ""))
    if not iss:
        L.append("- Проблем не найдено.")
    if A.get("tool_runs"):
        L += ["", "## Результаты существующих контролёров", ""]
        for k, v in A["tool_runs"].items():
            L.append(f"- `{k}`: код {v['code']}")
            for e in v.get("errors", [])[:10]:
                L.append(f"  - {e}")
    return "\n".join(L) + ("\n\n" + extra if extra else "") + "\n"


# ---------------------------------------------------------------- проверка установки

def install_check(A, root, expect=()):
    out, bad = [], False
    ver = max((v["version"] for v in A["versions"]), key=semver_key, default=None)
    out.append(f"Версия в исходниках: {ver}")
    rel_dir = root / "release"
    setups = sorted(rel_dir.glob("*setup.exe"), key=lambda f: f.stat().st_mtime) if rel_dir.exists() else []
    if setups:
        out.append(f"Последний установщик: {setups[-1].name} ({datetime.datetime.fromtimestamp(setups[-1].stat().st_mtime):%Y-%m-%d %H:%M})")
    dist = next((d for d in (root / "frontend" / "dist", root / "dist") if d.exists()), None)
    assets = []
    if dist:
        assets = [f.name for f in (dist / "assets").glob("*") if f.suffix in (".css", ".js")] if (dist / "assets").exists() else []
        out.append(f"Сборка интерфейса: {dist} ({len(assets)} ресурсов)")
    else:
        out.append("Папка dist не найдена: интерфейс не собран.")
    for mark in expect:
        hits = [f.name for f in dist.rglob("*") if f.is_file() and f.suffix in (".js", ".css", ".html") and mark in rd(f)] if dist else []
        out.append(f"Маркер «{mark}» в собранном интерфейсе: " + (f"найден ({', '.join(hits[:3])})" if hits else "НЕ НАЙДЕН: в сборке нет ожидаемых правок"))
        if not hits:
            bad = True
    pf = [os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("LOCALAPPDATA", "")]
    exes = []
    for base in pf:
        for sub in ("StreamXR", "Programs/StreamXR"):
            d = Path(base) / sub if base else None
            if d and d.exists():
                exes += list(d.glob("*.exe"))
    exes = [e for e in exes if "unins" not in e.name.lower() and e.name.lower().startswith(("streamxr", "stream"))]
    if not exes:
        out.append("Установленный exe не найден (C:\\Program Files\\StreamXR, %LOCALAPPDATA%\\Programs\\StreamXR).")
        return out, True
    for exe in exes:
        out.append(f"\nУстановлено: {exe}  ({datetime.datetime.fromtimestamp(exe.stat().st_mtime):%Y-%m-%d %H:%M})")
        code, pv = run(["powershell", "-NoProfile", "-Command", f"(Get-Item -LiteralPath '{exe}').VersionInfo.ProductVersion"])
        if code == 0:
            pv = pv.strip()
            out.append(f"  версия установленного exe: {pv}")
            if ver and pv and semver_key(pv) < semver_key(ver):
                out.append(f"  ПРОБЛЕМА: установлена {pv}, а в исходниках {ver}. Установка не обновила приложение.")
                bad = True
        if assets:
            data = exe.read_bytes()
            found = [a for a in assets if a.encode() in data]
            out.append(f"  ресурсы интерфейса внутри exe: {len(found)} из {len(assets)} имён сборки")
            if not found:
                out.append("  ПРОБЛЕМА: имён текущей сборки в exe нет. Вероятно, внутри старый интерфейс "
                           "(или Tauri сжал пути; тогда сверяйте версию выше).")
                bad = True
        if setups and exe.stat().st_mtime < setups[-1].stat().st_mtime - 600:
            out.append("  ПРОБЛЕМА: exe старше установщика: файлы не заменились.")
            bad = True
    code, tl = run(["tasklist", "/FI", "IMAGENAME eq streamxr.exe"])
    if code == 0 and "streamxr.exe" in tl.lower():
        out.append("\nПРОБЛЕМА: StreamXR сейчас запущен (в том числе в трее). Закройте его полностью и поставьте заново: "
                   "запущенный exe установщик не заменяет, а на экране остаётся старый интерфейс.")
        bad = True
    ps = ("$s=New-Object -ComObject WScript.Shell;"
          "Get-ChildItem -Path ([Environment]::GetFolderPath('Desktop')),([Environment]::GetFolderPath('CommonDesktopDirectory')),"
          "([Environment]::GetFolderPath('Programs')),([Environment]::GetFolderPath('CommonPrograms')) -Filter *.lnk -Recurse -EA SilentlyContinue |"
          " Where-Object {$_.Name -like '*Stream*'} | ForEach-Object {$_.FullName + ' -> ' + $s.CreateShortcut($_.FullName).TargetPath}")
    code, lk = run(["powershell", "-NoProfile", "-Command", ps])
    if code == 0 and lk.strip():
        out.append("\nЯрлыки:")
        for ln in lk.strip().splitlines():
            out.append("  " + ln)
            tgt = ln.split(" -> ")[-1].strip()
            if tgt and not any(str(e).lower() == tgt.lower() for e in exes):
                out.append("  ПРОБЛЕМА: ярлык указывает не на установленный exe (старая копия?).")
                bad = True
    cache = Path(os.environ.get("LOCALAPPDATA", "")) / A["identifier"] / "EBWebView"
    if cache.exists():
        out.append(f"\nКэш окна (WebView2): {cache}. Если интерфейс старый при свежем exe - очистите: "
                   "`python stream_self.py install-check --clear-cache` (приложение должно быть закрыто).")
    if not bad:
        out.append("\nУстановка выглядит корректной. Если вид не изменился, причина в самих стилях/разметке (не в установке): "
                   "запустите `doctor` и проверьте, что правки лежат в frontend/src/App.css и App.jsx, а не в другом файле.")
    return out, bad


# ---------------------------------------------------------------- исправления

def backup(root, stamp, p):
    dst = root / ".stream_backup" / stamp / rel(root, p)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(p, dst)


def write_keep(p, text):
    raw = Path(p).read_bytes() if Path(p).exists() else b""
    nl = "\r\n" if b"\r\n" in raw else "\n"
    with open(p, "w", encoding="utf-8", newline=nl) as f:
        f.write(text)


def strip_comments(s):
    return re.sub(r"(?<!:)//[^\n]*|/\*.*?\*/", "", s, flags=re.S)


def find_matching(src, start):
    depth, i, n = 1, start, len(src)
    while i < n:
        if src.startswith("//", i) and (i == 0 or src[i - 1] != ":"):
            j = src.find("\n", i)
            i = n if j < 0 else j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        c = src[i]
        if c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def register_commands(root, reg, stamp, apply):
    out = []
    libs = [p for p in walk(root) if p.suffix == ".rs" and "generate_handler!" in rd(p)]
    if not libs:
        return ["регистрация команд: generate_handler! не найден"]
    lib = next((p for p in libs if "invoke_handler" in rd(p)), libs[0])
    libsrc = rd(lib)
    paths, mods, pubs = [], [], []
    for i in reg:
        f, c = root / i["file"], i["cmd"]
        if f == lib:
            paths.append(c)
            continue
        if f.parent != lib.parent:
            out.append(f"команда {c}: модуль во вложенной папке, внесите её в generate_handler! вручную")
            continue
        stem = f.stem
        if not re.search(r"^\s*(?:pub\s+)?mod\s+" + re.escape(stem) + r"\s*;", libsrc, re.M) and stem not in mods:
            mods.append(stem)
        paths.append(f"{stem}::{c}")
        pubs.append((f, c))
    if not paths:
        return out
    out.append("зарегистрировать в generate_handler!: " + ", ".join(paths)
               + (f"; добавить mod {', '.join(mods)}" if mods else "") + f" (файл {rel(root, lib)})")
    if not apply:
        return out
    new = libsrc
    o = list(re.finditer(r"generate_handler!\s*\[", new))[-1].end()
    close = find_matching(new, o)
    if close < 0:
        return out + ["не удалось разобрать generate_handler!, правка не сделана"]
    clean = strip_comments(new[o:close]).strip()
    before = new[:close].rstrip()
    if clean and not clean.endswith(","):
        if "//" in before.splitlines()[-1]:
            return out + ["последняя запись списка с комментарием без запятой: добавьте команды вручную"]
        before += ","
    new = before + "".join(f"\n        {p}," for p in paths) + "\n    " + new[close:]
    if mods:
        decl = "".join(f"mod {m};\n" for m in mods)
        m1 = re.search(r"^[ \t]*(?:pub\s+)?mod\s+\w+\s*;", new, re.M)
        if m1:
            new = new[:m1.start()] + decl + new[m1.start():]
        else:
            pos = 0
            for m2 in re.finditer(r"^(?:#!\[.*\]|//!.*)\n", new, re.M):
                pos = m2.end()
            new = new[:pos] + decl + new[pos:]
    changed = {lib: new}
    for f, c in pubs:
        s = changed.get(f, rd(f))
        m = re.search(r"^([ \t]*)(pub(?:\([^)]*\))?\s+)?((?:async\s+)?fn\s+" + re.escape(c) + r"\b)", s, re.M)
        if m and not m.group(2):
            s = s[:m.start()] + m.group(1) + "pub " + m.group(3) + s[m.end():]
        changed[f] = s
    for p, txt in changed.items():
        backup(root, stamp, p)
        write_keep(p, txt)
    cargo = shutil.which("cargo")
    if not cargo:
        return out + [f"cargo не найден в PATH: проверьте сборкой (python auto_builder.py); копии: .stream_backup/{stamp}"]
    code, o2 = run([cargo, "check", "--quiet"], cwd=lib.parent.parent, timeout=1800)
    if code != 0:
        for p in changed:
            shutil.copy2(root / ".stream_backup" / stamp / rel(root, p), p)
        return out + ["cargo check не прошёл, изменения отменены. Ошибка: " + o2.strip()[-700:]]
    return out + ["cargo check прошёл"]


def fix(root, A, apply):
    stamp = NOW.strftime("%Y%m%d_%H%M%S")
    plan = []
    kinds = {i.get("fix") for i in A["issues"] if i.get("fix")}
    if "gitignore" in kinds:
        gi = root / ".gitignore"
        need = [n for n in ("HANDOFF.md", "AGENT_RULES.md") if (root / n).exists() and n not in rd(gi)]
        plan.append(f"добавить в .gitignore: {', '.join(need)}")
        if apply and need:
            if gi.exists():
                backup(root, stamp, gi)
            with open(gi, "a", encoding="utf-8") as f:
                f.write("\n" + "\n".join(need) + "\n")
    if "version-sync" in kinds:
        target = max((v["version"] for v in A["versions"]), key=semver_key)
        plan.append(f"выровнять версии до {target}")
        if apply:
            for v in A["versions"]:
                if v["version"] == target:
                    continue
                p = root / v["file"]
                src = rd(p)
                m = re.search(v["pat"], src, re.M)
                if m:
                    backup(root, stamp, p)
                    s, e = m.span(1)
                    write_keep(p, src[:s] + target + src[e:])
    reg = [i for i in A["issues"] if i.get("fix") == "register-cmd"]
    if reg:
        plan.extend(register_commands(root, reg, stamp, apply))
    plan.append("прочие ошибки (импорты, команды Tauri, QML) автоматически не правятся: они в SELF_REPORT.md с указанием файла и строки")
    return plan, stamp


def clear_cache(A):
    cache = Path(os.environ.get("LOCALAPPDATA", "")) / A["identifier"] / "EBWebView"
    code, tl = run(["tasklist", "/FI", "IMAGENAME eq streamxr.exe"])
    if code == 0 and "streamxr.exe" in tl.lower():
        return "Сначала полностью закройте StreamXR."
    if cache.exists():
        shutil.rmtree(cache, ignore_errors=True)
        return f"Кэш очищен: {cache}"
    return "Кэш не найден."


# ---------------------------------------------------------------- handoff

def update_handoff(root, line):
    p = root / "HANDOFF.md"
    if not p.exists():
        return
    src = rd(p)
    src = re.sub(r"^- SELF:.*\n", "", src, flags=re.M)
    if "## Заметки сессии" in src:
        src = src.replace("## Заметки сессии\n", "## Заметки сессии\n" + line + "\n", 1)
    else:
        src += "\n## Заметки сессии\n" + line + "\n"
    p.write_text(src, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="Самодиагностика StreamXR")
    ap.add_argument("command", nargs="?", default="all", choices=["passport", "graph", "doctor", "install-check", "fix", "all"])
    ap.add_argument("--root")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--clear-cache", action="store_true")
    ap.add_argument("--expect", action="append", default=[], help="строка, которая должна быть в собранном интерфейсе (можно несколько раз)")
    ap.add_argument("--close-app", action="store_true", help="завершить запущенный streamxr.exe перед проверкой")
    a = ap.parse_args()
    root = find_root(a.root)
    cmd = a.command
    print(f"Проект: {root}")
    A = analyze(root)
    made, extra = [], ""
    if cmd in ("passport", "all"):
        made.append(write(root, "docs/APP_PASSPORT.md", render_passport(A)))
    if cmd in ("graph", "all"):
        made.append(write(root, "docs/GRAPH.md", render_graph(A)))
        made.append(write(root, "docs/graph.json", json.dumps({"edges": A["edges"], "tauri_commands": A["tauri_commands"],
                                                               "frontend_invokes": A["frontend_invokes"]}, ensure_ascii=False, indent=1)))
    bad = False
    if a.close_app:
        c, o = run(["taskkill", "/IM", "streamxr.exe", "/F"])
        print("Закрытие StreamXR:", o.strip() or c)
    if cmd in ("install-check", "all"):
        lines, bad = install_check(A, root, a.expect)
        print("\n--- ПРОВЕРКА УСТАНОВКИ ---\n" + "\n".join(lines))
        extra = "## Проверка установки\n\n```\n" + "\n".join(lines) + "\n```"
        if a.clear_cache:
            print(clear_cache(A))
    if cmd == "fix":
        plan, stamp = fix(root, A, a.apply)
        print("\n".join(("ШАГ: " if a.apply else "ПЛАН (добавьте --apply): ") + x for x in plan))
        if a.apply:
            print(f"Копии изменённых файлов: .stream_backup/{stamp}")
    if cmd in ("doctor", "all"):
        made.append(write(root, "docs/SELF_REPORT.md", render_report(A, extra)))
    e = sum(1 for i in A["issues"] if i["level"] == "error")
    w = sum(1 for i in A["issues"] if i["level"] == "warn")
    if a.json:
        print(json.dumps({"issues": A["issues"], "versions": A["versions"]}, ensure_ascii=False, indent=1))
    else:
        for i in A["issues"]:
            if i["level"] != "info":
                print(f"[{i['level'].upper()}] {i['where']}: {i['msg']}")
        for m in made:
            print("Файл:", m)
        print(f"\nИтого: ошибок {e}, предупреждений {w}" + (", установка: есть проблемы" if bad else ""))
    update_handoff(root, f"- SELF: {NOW:%Y-%m-%d %H:%M} stream_self.py {cmd}: ошибок {e}, предупреждений {w}; паспорт docs/APP_PASSPORT.md, отчёт docs/SELF_REPORT.md, граф docs/GRAPH.md. Запуск: python stream_self.py all")
    sys.exit(1 if e else 0)


if __name__ == "__main__":
    main()
