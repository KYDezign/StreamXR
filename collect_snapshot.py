# -*- coding: utf-8 -*-
r"""
collect_snapshot.py - снимок проектов STREAM / StreamXR / StreamWeb для анализа.

Запуск (PowerShell):
    python collect_snapshot.py
    python collect_snapshot.py --roots D:\XR\StreamXR D:\XR\STREAM D:\XR\ImpulsDigitalXR\ImpulseAgents\desk
    python collect_snapshot.py --budget-kb 900

Что делает:
  * ничего не меняет в проектах, только читает;
  * не читает .env, ключи, сертификаты (только перечисляет имена);
  * маскирует токены/пароли/api-ключи в тексте;
  * складывает результат в <StreamXR>\_snapshot\ :
        SNAPSHOT.md          - обзор: деревья, git, структура кода, карта ключевых слов, хранилища данных
        SOURCES_01.md ...    - исходники самых важных файлов (порциями)
  * в конце обновляет раздел в HANDOFF.md и добавляет _snapshot/ в .gitignore.

Только стандартная библиотека Python, интернет не нужен.
"""
import argparse
import ast
import datetime
import importlib.metadata as md
import os
import platform
import re
import sqlite3
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

DEFAULT_ROOTS = [
    r"D:\XR\StreamXR",
    r"D:\XR\STREAM",
    r"D:\XR\StreamWeb",
    r"D:\XR\ImpulsDigitalXR\ImpulseAgents\desk",
]

EXCLUDE_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "env", ".idea", ".vscode",
    "dist", "build", "target", ".next", ".cache", ".pytest_cache", ".mypy_cache",
    "_snapshot", "site-packages", "release", "releases", "out", "coverage", ".tauri",
    "gen",
}
TEXT_EXT = {
    ".py", ".pyw", ".qml", ".js", ".jsx", ".ts", ".tsx", ".json", ".jsonl", ".md", ".txt",
    ".toml", ".yaml", ".yml", ".ini", ".cfg", ".html", ".css", ".rs", ".bat", ".ps1",
    ".sh", ".iss", ".spec", ".xml", ".csv", ".sql", ".gitignore", ".mjs", ".cjs",
}
TEXT_NAMES = {"dockerfile", "makefile", ".gitignore", ".gitattributes", "requirements.txt"}
SKIP_SOURCE_NAMES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "cargo.lock", "poetry.lock",
}
SECRET_NAME_RE = re.compile(
    r"(^\.env($|\.)|\.pem$|\.key$|\.pfx$|\.p12$|\.crt$|^id_rsa|^id_ed25519|"
    r"credential|secret|token|\.kdbx$|\.keystore$)", re.I)
DATA_DIR_NAMES = {"data", "memory", "model", "models", "learn", "learning", "knowledge",
                  "kb", "history", "logs", "db", "storage", "cache", "profiles", "state"}
KEY_FILE_NAMES = {
    "readme.md", "handoff.md", "pyproject.toml", "requirements.txt", "package.json",
    "tauri.conf.json", "cargo.toml", ".gitignore", "setup.py", "version.txt", "version.json",
}

TOPICS = {
    "МОДЕЛЬ СТРИМ / обучение": r"stream[_ ]?model|модель стрим|стрим[_ ]?модел|local[_ ]?model|learn|train|обуч|"
                               r"memory|memor|knowledge|embedding|vector|lesson|feedback",
    "Облачные ИИ / API": r"gigachat|giga\.chat|routerapi|openai|anthropic|completion|api[_-]?key|scope|"
                         r"provider|провайдер",
    "Коннекторы / MCP": r"\bmcp\b|connector|коннектор|unreal|blender|figma|powerpoint|pptx|"
                        r"remote[_ ]?control|bridge",
    "Файловый доступ / разрешения": r"read_file|write_file|list_dir|apply_|permission|разрешени|allow|"
                                    r"sandbox|workspace|file[_ ]?connector",
    "Агенты / навыки": r"agent|skill|\bkb\b|orchestr|оркестр|planner|task[_ ]?queue|handoff",
    "Ollama / локальный движок": r"ollama|llama[_.]?cpp|gguf|onnx|torch|transformers|llamafile",
    "Запросы пользователя (цикл)": r"approve|выполнить|доработать|переделать|не то|redo|retry|confirm|"
                                   r"history|prompt",
}
TOPIC_RE = {k: re.compile(v, re.I) for k, v in TOPICS.items()}
BONUS_NAMES = ("main", "app", "model", "learn", "connector", "agent", "router", "orchestr",
               "config", "settings", "provider", "stream", "core", "bridge", "backend")

REDACT_PATTERNS = [
    (re.compile(r"(?i)((?:api[_-]?key|secret|token|password|passwd|authorization|auth[_-]?key|"
                r"client[_-]?secret|credentials?|access[_-]?key)[\"']?\s*[:=]\s*[\"']?)([^\s\"',;)]{6,})"),
     r"\1<redacted>"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{16,}"), r"\1<redacted>"),
]
LONG_TOKEN_RE = re.compile(r"\b[A-Za-z0-9+=_\-]{40,}\b")


def redact(text):
    for rx, rep in REDACT_PATTERNS:
        text = rx.sub(rep, text)

    def _tok(m):
        s = m.group(0)
        if re.search(r"[A-Za-z]", s) and re.search(r"\d", s) and not s.startswith("sha"):
            return "<redacted-token>"
        return s
    return LONG_TOKEN_RE.sub(_tok, text)


def read_text(path, limit=400_000):
    try:
        with open(path, "rb") as f:
            raw = f.read(limit)
    except Exception:
        return None
    if b"\x00" in raw[:4096]:
        return None
    for enc in ("utf-8", "utf-8-sig", "cp1251"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors="replace")


def is_text_file(p):
    return p.suffix.lower() in TEXT_EXT or p.name.lower() in TEXT_NAMES


def fmt_size(n):
    for u in ("Б", "КБ", "МБ", "ГБ"):
        if n < 1024 or u == "ГБ":
            return f"{n:.0f} {u}" if u == "Б" else f"{n:.1f} {u}"
        n /= 1024


def run(cmd, cwd=None, timeout=20):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return (r.stdout or "").strip() + (("\n" + r.stderr.strip()) if r.returncode and r.stderr else "")
    except Exception as e:
        return f"(не удалось: {e})"


def scan_root(root):
    files, secret_files, data_files = [], [], []
    for dirpath, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d.lower() not in EXCLUDE_DIRS and not d.endswith(".egg-info")]
        for n in names:
            p = Path(dirpath) / n
            try:
                st = p.stat()
            except OSError:
                continue
            rel = p.relative_to(root)
            info = {"path": p, "rel": rel, "size": st.st_size, "mtime": st.st_mtime,
                    "ext": p.suffix.lower() or n.lower()}
            if SECRET_NAME_RE.search(n):
                secret_files.append(info)
                continue
            files.append(info)
            parts = {x.lower() for x in rel.parts[:-1]}
            if parts & DATA_DIR_NAMES and p.suffix.lower() in (
                    ".json", ".jsonl", ".db", ".sqlite", ".sqlite3", ".csv", ".txt", ".md", ".gguf", ".bin"):
                data_files.append(info)
            elif p.suffix.lower() in (".db", ".sqlite", ".sqlite3", ".jsonl", ".gguf"):
                data_files.append(info)
    return files, secret_files, data_files


def render_tree(files, max_depth=4, per_dir=30):
    tree = {}
    for f in files:
        node = tree
        parts = f["rel"].parts
        for part in parts[:-1]:
            node = node.setdefault(part + "/", {})
        node[parts[-1]] = f["size"]
    lines = []

    def walk(node, prefix, depth):
        dirs = sorted(k for k in node if k.endswith("/"))
        fls = sorted(k for k in node if not k.endswith("/"))
        entries = dirs + fls
        for i, k in enumerate(entries):
            if i >= per_dir:
                lines.append(f"{prefix}... (+{len(entries) - per_dir})")
                break
            if k.endswith("/"):
                cnt = count_files(node[k])
                lines.append(f"{prefix}{k} ({cnt} файлов)")
                if depth < max_depth:
                    walk(node[k], prefix + "  ", depth + 1)
            else:
                lines.append(f"{prefix}{k} [{fmt_size(node[k])}]")

    def count_files(n):
        return sum(count_files(v) if isinstance(v, dict) else 1 for v in n.values())

    walk(tree, "", 1)
    return "\n".join(lines)


def py_outline(text):
    try:
        tree = ast.parse(text)
    except SyntaxError as e:
        return [f"(синтаксическая ошибка: {e})"]
    out = []
    doc = ast.get_docstring(tree)
    if doc:
        out.append("doc: " + doc.strip().splitlines()[0][:140])
    imports = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            imports.update(a.name.split(".")[0] for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            imports.add(n.module.split(".")[0])
    if imports:
        out.append("imports: " + ", ".join(sorted(imports)))
    for n in tree.body:
        if isinstance(n, ast.ClassDef):
            meths = [m.name for m in n.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
            bases = ", ".join(ast.unparse(b) for b in n.bases) if hasattr(ast, "unparse") else ""
            out.append(f"class {n.name}({bases}): " + ", ".join(meths[:25]) + (" ..." if len(meths) > 25 else ""))
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = ", ".join(a.arg for a in n.args.args)
            out.append(f"def {n.name}({args})")
    return out


def js_outline(text):
    out = []
    for m in re.finditer(r"export\s+(?:default\s+)?(?:async\s+)?(?:function|class|const)\s+(\w+)", text):
        out.append("export " + m.group(1))
    for m in re.finditer(r"^\s*(?:async\s+)?function\s+(\w+)", text, re.M):
        out.append("function " + m.group(1))
    return out[:40]


def rs_outline(text):
    out = []
    for m in re.finditer(r"(#\[tauri::command\]\s*)?^\s*(?:pub\s+)?(?:async\s+)?fn\s+(\w+)", text, re.M):
        out.append(("command " if m.group(1) else "fn ") + m.group(2))
    return out[:40]


def qml_outline(text):
    out = []
    m = re.search(r"^\s*([A-Z]\w*)\s*\{", text, re.M)
    if m:
        out.append("root: " + m.group(1))
    n_id = len(re.findall(r"\bid\s*:", text))
    n_sig = len(re.findall(r"\bsignal\s+\w+", text))
    n_prop = len(re.findall(r"\bproperty\s+", text))
    out.append(f"ids: {n_id}, signals: {n_sig}, properties: {n_prop}")
    return out


def outline_for(p, text):
    e = p.suffix.lower()
    if e in (".py", ".pyw"):
        return py_outline(text)
    if e in (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"):
        return js_outline(text)
    if e == ".rs":
        return rs_outline(text)
    if e == ".qml":
        return qml_outline(text)
    return []


def sqlite_summary(path):
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)
        cur = con.cursor()
        tabs = [r[0] for r in cur.execute("select name from sqlite_master where type='table'")]
        res = []
        for t in tabs[:20]:
            try:
                n = cur.execute(f'select count(*) from "{t}"').fetchone()[0]
                cols = [r[1] for r in cur.execute(f'pragma table_info("{t}")')]
                res.append(f"{t}: {n} строк; колонки: {', '.join(cols[:12])}")
            except Exception as e:
                res.append(f"{t}: ({e})")
        con.close()
        return res
    except Exception as e:
        return [f"(не открывается как SQLite: {e})"]


def git_info(root):
    if not (root / ".git").exists():
        return "(не git-репозиторий)"
    parts = [
        "ветка: " + run(["git", "branch", "--show-current"], root),
        "remote:\n" + run(["git", "remote", "-v"], root),
        "статус:\n" + (run(["git", "status", "--short"], root) or "(чисто)"),
        "последние коммиты:\n" + run(["git", "log", "--oneline", "-n", "15"], root),
    ]
    return "\n".join(parts)


def env_info():
    lines = [f"ОС: {platform.platform()}", f"Python: {sys.version.split()[0]} ({sys.executable})"]
    for tool, cmd in (("git", ["git", "--version"]), ("node", ["node", "--version"]),
                      ("npm", ["npm.cmd" if os.name == "nt" else "npm", "--version"]),
                      ("cargo", ["cargo", "--version"]), ("ollama", ["ollama", "--version"])):
        out = run(cmd, timeout=10).splitlines()
        lines.append(f"{tool}: {out[0] if out else '-'}")
    wanted = ["PySide6", "requests", "httpx", "gigachat", "openai", "anthropic", "mcp", "ollama",
              "llama_cpp_python", "torch", "transformers", "sentence-transformers", "chromadb",
              "faiss-cpu", "numpy", "pydantic", "python-pptx", "python-docx", "openpyxl"]
    found = []
    for w in wanted:
        try:
            found.append(f"{w}=={md.version(w)}")
        except Exception:
            pass
    lines.append("пакеты Python: " + (", ".join(found) if found else "(ключевые не найдены)"))
    return "\n".join(lines)


def update_handoff(stream_root, summary):
    hp = stream_root / "HANDOFF.md"
    begin, end = "<!-- SNAPSHOT:BEGIN -->", "<!-- SNAPSHOT:END -->"
    block = f"{begin}\n## Снимок проекта\n{summary}\n{end}"
    if hp.exists():
        text = hp.read_text(encoding="utf-8", errors="replace")
        if begin in text and end in text:
            text = re.sub(re.escape(begin) + r".*?" + re.escape(end), lambda m: block, text, flags=re.S)
        else:
            text = text.rstrip() + "\n\n" + block + "\n"
    else:
        text = "# HANDOFF\n\n" + block + "\n"
    hp.write_text(text, encoding="utf-8")
    gi = stream_root / ".gitignore"
    cur = gi.read_text(encoding="utf-8", errors="replace") if gi.exists() else ""
    add = [x for x in ("_snapshot/", "HANDOFF.md") if x not in cur.splitlines()]
    if add:
        gi.write_text(cur.rstrip() + ("\n" if cur else "") + "\n".join(add) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--roots", nargs="+", default=DEFAULT_ROOTS)
    ap.add_argument("--out", default=None, help="папка вывода (по умолчанию <первый корень>\\_snapshot)")
    ap.add_argument("--budget-kb", type=int, default=700, help="сколько КБ исходников выгрузить")
    ap.add_argument("--part-kb", type=int, default=180, help="размер одного файла SOURCES_NN.md")
    args = ap.parse_args()

    roots = [Path(r) for r in args.roots if Path(r).is_dir()]
    missing = [r for r in args.roots if not Path(r).is_dir()]
    if not roots:
        print("Ни одна из папок не найдена:", args.roots)
        sys.exit(1)
    out_dir = Path(args.out) if args.out else roots[0] / "_snapshot"
    out_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    md_out = [f"# Снимок проектов - {now}\n", "## Окружение\n```\n" + env_info() + "\n```\n",
              "## Корни\n" + "\n".join(f"- найден: {r}" for r in roots) +
              ("\n" + "\n".join(f"- НЕ найден: {m}" for m in missing) if missing else "") + "\n"]

    all_scored = []          # (score, root, info, text)
    topic_hits = {t: [] for t in TOPICS}
    all_secret, all_data = [], []
    totals = Counter()

    for root in roots:
        print(f"Сканирую {root} ...")
        files, secret_files, data_files = scan_root(root)
        totals["files"] += len(files)
        all_secret += [(root, s) for s in secret_files]
        all_data += [(root, d) for d in data_files]

        ext_cnt, ext_size = Counter(), Counter()
        for f in files:
            ext_cnt[f["ext"]] += 1
            ext_size[f["ext"]] += f["size"]
        newest = sorted(files, key=lambda f: f["mtime"], reverse=True)[:12]

        md_out.append(f"\n---\n# {root}\n")
        md_out.append("## Git\n```\n" + git_info(root) + "\n```\n")
        md_out.append("## Типы файлов\n" + "\n".join(
            f"- {e}: {c} шт., {fmt_size(ext_size[e])}" for e, c in ext_cnt.most_common(15)) + "\n")
        md_out.append("## Недавно менявшиеся\n" + "\n".join(
            f"- {f['rel']} ({datetime.datetime.fromtimestamp(f['mtime']):%Y-%m-%d %H:%M})" for f in newest) + "\n")
        md_out.append("## Дерево\n```\n" + render_tree(files) + "\n```\n")

        # ключевые файлы целиком
        keys = [f for f in files if f["rel"].name.lower() in KEY_FILE_NAMES and len(f["rel"].parts) <= 3]
        if keys:
            md_out.append("## Ключевые файлы\n")
            for f in keys[:15]:
                t = read_text(f["path"], 20_000)
                if t is not None:
                    md_out.append(f"### {f['rel']}\n```\n{redact(t)}\n```\n")

        # структура кода + карта слов
        outline_lines = []
        for f in files:
            p = f["path"]
            if not is_text_file(p) or p.name.lower() in SKIP_SOURCE_NAMES or f["size"] > 1_500_000:
                continue
            if ".min." in p.name:
                continue
            text = read_text(p)
            if text is None:
                continue
            ol = outline_for(p, text)
            if ol:
                outline_lines.append(f"### {f['rel']} ({text.count(chr(10)) + 1} строк)\n" +
                                     "\n".join("- " + x for x in ol[:30]))
            score = 0
            for topic, rx in TOPIC_RE.items():
                c = len(rx.findall(text))
                if c:
                    topic_hits[topic].append((c, root.name + "/" + str(f["rel"]).replace("\\", "/")))
                    score += min(c, 30)
            name_l = p.name.lower()
            if any(b in name_l for b in BONUS_NAMES):
                score += 15
            if p.suffix.lower() in (".py", ".qml", ".ts", ".tsx", ".js", ".rs"):
                score += 10
            elif p.suffix.lower() in (".md", ".json", ".toml", ".yml", ".yaml"):
                score += 3
            else:
                score -= 5
            all_scored.append((score, root, f, text))
        if outline_lines:
            md_out.append("## Структура кода\n" + "\n".join(outline_lines[:220]) + "\n")
            if len(outline_lines) > 220:
                md_out.append(f"(показано 220 из {len(outline_lines)} файлов)\n")

    # карта тем
    md_out.append("\n---\n# Карта тем (где что искать)\n")
    for topic, hits in topic_hits.items():
        hits.sort(reverse=True)
        md_out.append(f"## {topic}\n" + ("\n".join(f"- {n}: {c}" for c, n in hits[:15]) or "- (не найдено)") + "\n")

    # хранилища данных
    md_out.append("\n---\n# Хранилища данных (память/обучение)\n")
    if not all_data:
        md_out.append("(не найдены)\n")
    for root, d in all_data[:60]:
        md_out.append(f"### {root.name}/{d['rel']} [{fmt_size(d['size'])}]")
        ext = d["path"].suffix.lower()
        if ext in (".db", ".sqlite", ".sqlite3"):
            md_out.append("```\n" + "\n".join(sqlite_summary(d["path"])) + "\n```")
        elif ext in (".json", ".jsonl", ".csv", ".txt", ".md"):
            t = read_text(d["path"], 4000)
            if t:
                sample = "\n".join(redact(l)[:300] for l in t.splitlines()[:3])
                md_out.append("```\n" + sample + "\n```")
        md_out.append("")

    # секретные файлы
    md_out.append("\n---\n# Файлы с секретами (содержимое НЕ читалось)\n")
    md_out.append("\n".join(f"- {r.name}/{s['rel']}" for r, s in all_secret[:50]) or "(нет)")

    # выгрузка исходников
    budget = args.budget_kb * 1024
    part_limit = args.part_kb * 1024
    all_scored.sort(key=lambda x: x[0], reverse=True)
    parts, cur, cur_size, used = [], [], 0, 0
    index = []
    for score, root, f, text in all_scored:
        if score <= 0:
            continue
        body = redact(text)
        if len(body) > 60_000:
            body = body[:60_000] + "\n... (обрезано)"
        chunk = f"\n\n===== FILE: {root.name}/{str(f['rel']).replace(chr(92), '/')} =====\n{body}\n"
        if used + len(chunk) > budget:
            continue
        if cur and cur_size + len(chunk) > part_limit:
            parts.append(cur)
            cur, cur_size = [], 0
        cur.append((f"{root.name}/{f['rel']}", chunk))
        cur_size += len(chunk)
        used += len(chunk)
    if cur:
        parts.append(cur)

    for old in out_dir.glob("SOURCES_*.md"):
        old.unlink()
    md_out.append("\n\n---\n# Индекс выгруженных исходников\n")
    for i, part in enumerate(parts, 1):
        name = f"SOURCES_{i:02d}.md"
        (out_dir / name).write_text(
            f"# Исходники, часть {i}/{len(parts)}\n" + "".join(c for _, c in part), encoding="utf-8")
        md_out.append(f"## {name}\n" + "\n".join(f"- {n}" for n, _ in part))
    (out_dir / "SNAPSHOT.md").write_text("\n".join(md_out), encoding="utf-8")

    summary = (f"- дата: {now}\n- папка: {out_dir}\n- проектов: {len(roots)}, файлов: {totals['files']}\n"
               f"- файлов с исходниками: {sum(len(p) for p in parts)} в {len(parts)} частях\n"
               f"- приложить к чату: SNAPSHOT.md + SOURCES_*.md")
    try:
        update_handoff(roots[0], summary)
        print("HANDOFF.md обновлён.")
    except Exception as e:
        print("HANDOFF.md не обновлён:", e)

    print(f"\nГотово. Папка: {out_dir}")
    print("Приложи к чату:  SNAPSHOT.md  и все SOURCES_*.md")


if __name__ == "__main__":
    main()
