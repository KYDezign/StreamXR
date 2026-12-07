"""Снимок знаний СТРИМа для выпуска и переноса между компьютерами."""
import argparse
import base64
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXCHANGE = ROOT / "core-exchange" / "latest.json"
BUNDLE = ROOT / "frontend" / "src-tauri" / "src" / "knowledge_seed.factory.json"
TEXT = {".md", ".json", ".jsonl", ".txt", ".py", ".js", ".jsx", ".rs", ".css", ".toml", ".html", ".svg"}
ASSETS = {".png", ".jpg", ".jpeg", ".webp"}
SKIP = {"node_modules", "target", "dist", ".git", "__pycache__", ".venv", "logs", "release", "work"}
SECRETS = [
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9_]{30,}"),
    re.compile(r"glpat-[A-Za-z0-9_-]{20,}"),
    re.compile(r"(?i)((?:password|passwd|api[_-]?key|access[_-]?token|secret)\s*[:=]\s*)[^\s,}\]]+"),
]


def clean(value):
    if isinstance(value, str):
        for pattern in SECRETS:
            value = pattern.sub(lambda match: (match.group(1) if match.lastindex else "") + "***", value)
        return value
    if isinstance(value, list):
        return [clean(item) for item in value]
    if isinstance(value, dict):
        return {key: clean(item) for key, item in value.items()}
    return value


def read_json(path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def profile_root():
    override = os.environ.get("STREAMXR_DATA_DIR", "").strip()
    if override:
        return Path(override)
    user_data = Path(os.environ.get("USERPROFILE") or Path.home()) / "AppData"
    local = Path(os.environ.get("LOCALAPPDATA") or user_data / "Local")
    roaming = Path(os.environ.get("APPDATA") or user_data / "Roaming")
    candidates = [
        local / "Programs" / "StreamXR" / "data" / "profile",
        user_data / "Local" / "Programs" / "StreamXR" / "data" / "profile",
        roaming / "com.streamxr.desktop",
    ]
    return next((path for path in candidates if (path / "stream-core").is_dir()), candidates[0])


def document(path):
    data = path.read_bytes()
    if path.suffix.lower() in ASSETS:
        content, encoding = base64.b64encode(data).decode("ascii"), "base64"
    else:
        content, encoding = clean(data.decode("utf-8-sig")), "text"
    return {"content": content, "encoding": encoding, "updated": int(path.stat().st_mtime)}


def walk(directory):
    if not directory.exists():
        return
    for path in sorted(directory.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        if any(part in SKIP for part in path.relative_to(directory).parts):
            continue
        if path.suffix.lower() in TEXT | ASSETS:
            yield path


def memory(path):
    if not path.exists():
        return []
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(clean(json.loads(line)))
        except ValueError:
            raise ValueError(f"Повреждена строка {number} в {path}")
    return rows


def portable_workspace(path):
    workspace = read_json(path, None)
    if not isinstance(workspace, dict) or not isinstance(workspace.get("widgets"), list):
        raise ValueError(f"Некорректная схема конструктора: {path}")
    widgets = workspace["widgets"]
    if any(not isinstance(w, dict) or not isinstance(w.get("id"), str) for w in widgets):
        raise ValueError(f"Некорректные ID виджетов: {path}")
    # Keep references valid when the normal snapshot redactor masks a token-like ID.
    used = {w["id"] for w in widgets}
    aliases = {}
    number = 0
    for widget in widgets:
        original = widget["id"]
        if clean(original) == original:
            continue
        while True:
            number += 1
            alias = f"redacted-widget-{number}"
            if alias not in used:
                break
        used.add(alias)
        aliases[original] = widget["id"] = alias
    for widget in widgets:
        if widget.get("tableId") in aliases:
            widget["tableId"] = aliases[widget["tableId"]]
    return workspace


def snapshot(profile):
    core = profile / "stream-core"
    if not core.is_dir():
        raise ValueError(f"Профиль СТРИМа не найден: {core}")
    skills = read_json(core / "skills.json", [])
    bodies = {}
    for skill in skills:
        path = core / "skills" / (skill["id"] + ".md")
        if not path.is_file():
            raise ValueError(f"Нет текста навыка {skill['id']}")
        bodies[skill["id"]] = clean(path.read_text(encoding="utf-8-sig"))
    documents = {path.relative_to(core / "knowledge").as_posix(): document(path)
                 for path in walk(core / "knowledge")}
    projects = {}
    for folder in sorted((core / "projects").glob("*")):
        if not folder.is_dir() or folder.is_symlink():
            continue
        entry = {}
        backlog, log, workspace = (folder / name for name in ("backlog.json", "backlog_log.json", "workspace.json"))
        if any(p.is_symlink() for p in (backlog, log, workspace)):
            raise ValueError(f"Файлы проекта должны находиться в профиле: {folder}")
        if backlog.exists() or log.exists():
            entry.update(backlog=read_json(backlog, {"tasks": []}), log=read_json(log, []))
        if workspace.exists():
            entry["workspace"] = portable_workspace(workspace)
        if entry:
            projects[folder.name] = entry
    if not projects:
        projects["streamxr"] = {"backlog": read_json(ROOT / "backlog.json", {"tasks": []}),
                                "log": read_json(ROOT / "backlog_log.json", [])}
    return clean({
        "schemaVersion": 1,
        "exportedAt": datetime.now(timezone.utc).isoformat(),
        "agents": read_json(core / "agents.json", []),
        "skills": skills,
        "skillBodies": bodies,
        "models": read_json(core / "models.json", []),
        "documents": documents,
        "projects": projects,
        "journal": memory(profile / "journal.jsonl"),
        "decisions": memory(core / "decisions.jsonl"),
    })


def export(profile):
    data = snapshot(profile)
    EXCHANGE.parent.mkdir(parents=True, exist_ok=True)
    temporary = EXCHANGE.with_suffix(".pending")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(EXCHANGE)
    return data


def current_release_note(changelog, version):
    """Keep the installed release card small regardless of the archive size."""
    header = re.search(r"^## \[" + re.escape(version) + r"\](?:[^\n]*)$", changelog, re.M)
    entries = []
    if header:
        section = re.split(r"^## ", changelog[header.end():], maxsplit=1, flags=re.M)[0]
        for line in section.splitlines():
            if line.startswith("- "):
                summary = line[2:].strip()
                if len(summary) > 180:
                    summary = summary[:177].rsplit(" ", 1)[0] + "…"
                if summary:
                    entries.append("- " + summary)
            if len(entries) == 3:
                break
    changes = "\n".join(entries) or "Описание изменений для этой версии пока не опубликовано."
    return (f"# СТРИМ {version}\n\n## Что нового\n\n{changes}\n\n"
            "## Текущие умения\n\nОткройте «Ядро и обучение» → «Навыки». "
            "Роли и доступность исполнителей показаны в разделе «Агенты».\n")


def build(check_only=False):
    """Package or verify versioned product materials independently of the user profile."""
    files, aliases, skills, bodies, agents = {}, {}, [], {}, []
    sources = []
    for folder in ("agents", "skills", "knowledge/figma_ref", "knowledge/self"):
        sources.extend(walk(ROOT / folder))
    sources.extend(ROOT / name for name in (
        "STREAM_SELF.md", "STREAM_UI.md", "RELEASE_PIPELINE_SKILL.md", "CHANGELOG.md",
        "docs/design-system/README.md", "docs/design-system/LEARNING.md",
        "docs/design-system/stream-ds.json", "docs/STREAMXR_EDITOR_LEARNING_RU.md",
    ))
    for path in sorted(sources):
        key = path.relative_to(ROOT).as_posix()
        entry = document(path)
        entry["updated"] = 0
        files[key] = entry
        aliases[key] = key
        body = entry["content"]
        title = next((line[2:].strip() for line in body.splitlines() if line.startswith("# ")), path.stem)
        if path.name == "SKILL.md":
            skill_id = path.parent.name
            triggers = re.search(r"^триггер:\s*(.+)$", body, re.I | re.M)
            skills.append({"id": skill_id, "name": title, "enabled": True, "source": "repository",
                           "updated": 0, "triggers": [s.strip() for s in triggers[1].split(",")] if triggers else []})
            bodies[skill_id] = body
        if key.startswith("agents/") and path.suffix == ".md" and path.stem not in ("README", "PRINCIPLES", "agents"):
            agent = {"id": path.stem, "name": title, "instruction": body, "enabled": True,
                     "builtin": True, "updated": 0}
            if path.stem == "devops":
                agent.update(zone="сборка и поставка", prefer="local", connectors=["shell", "ui"],
                             mission="Сверяет эталон Stream DS, фронтенд, нативные ресурсы и установленное окно.",
                             rules=["Привязывай вывод к версии, пути и свидетельству каждой проверки.",
                                    "Получай отдельное поручение на установку и публикацию."])
            agents.append(agent)
    version = read_json(ROOT / "frontend/src-tauri/tauri.conf.json", {})["version"]
    files["CHANGELOG.md"]["content"] = current_release_note(files["CHANGELOG.md"]["content"], version)
    references, unresolved = {}, []
    pattern = re.compile(r"(?:knowledge|skills|agents|docs)/[\w./-]+\.(?:md|json|txt|png)")
    for key, entry in files.items():
        if entry["encoding"] == "text":
            references[key] = sorted(set(pattern.findall(entry["content"])))
            unresolved.extend({"from": key, "target": name} for name in references[key] if name not in files)
    data = {"schemaVersion": 1, "files": files, "aliases": aliases, "references": references, "unresolved": unresolved,
            "snapshot": {"schemaVersion": 1, "agents": agents, "skills": skills, "skillBodies": bodies,
                         "models": [], "documents": {}, "projects": {}, "journal": [], "decisions": []}}
    if check_only:
        if not BUNDLE.is_file() or json.loads(BUNDLE.read_bytes()) != data:
            raise SystemExit("Встроенное ядро устарело. Выполните python core_knowledge.py build")
        return
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=BUNDLE.parent, suffix=".tmp", delete=False) as pending:
        output = Path(pending.name)
        try:
            json.dump(data, pending, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        except BaseException:
            pending.close()
            output.unlink(missing_ok=True)
            raise
    try:
        output.replace(BUNDLE)
    finally:
        output.unlink(missing_ok=True)
    print(f"Материалов {len(files)}, агентов из репозитория {len(agents)}, навыков {len(skills)}.")
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["build", "verify", "export"])
    parser.add_argument("--profile", type=Path)
    args = parser.parse_args()
    if args.command in ("build", "verify"):
        build(check_only=args.command == "verify")
    else:
        data = export(args.profile or profile_root())
        print(f"Снимок сохранён: {len(data['agents'])} агентов, {len(data['skills'])} навыков")


if __name__ == "__main__":
    main()
