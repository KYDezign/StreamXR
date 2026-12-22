"""Снимок знаний СТРИМа для выпуска и переноса между компьютерами."""
import argparse
import base64
import hashlib
import json
import os
import re
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXCHANGE = ROOT / "core-exchange" / "latest.json"
BUNDLE = ROOT / "frontend" / "src-tauri" / "src" / "knowledge_seed.tool.json"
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


# New files in these directories need review before distribution.
FACTORY_MANIFEST = "agents/factory.json"
REVIEW_ROOTS = ("agents", "skills", "knowledge/figma_ref")
PRIVATE_LOCATION = re.compile(
    r"(?:[a-z]:[\\/]+(?:users|xr)[\\/]|_rewrite_backup_|figma\.com/(?:file|design)/)", re.I
)


def factory_path(key):
    path = ROOT / key
    if (not path.is_relative_to(ROOT) or path.relative_to(ROOT).as_posix() != key
            or ".." in path.parts or path.suffix not in (".md", ".json") or path.resolve(strict=True) != path):
        raise ValueError(f"Недопустимый источник заводских знаний: {key}")
    return path


def reviewed_files():
    for folder in REVIEW_ROOTS:
        for path in (ROOT / folder).rglob("*"):
            if path.is_symlink() or path.resolve(strict=True) != path:
                raise ValueError(f"В каталоге поставки обнаружена ссылка: {path.name}")
            if path.is_file():
                key = path.relative_to(ROOT).as_posix()
                if key != FACTORY_MANIFEST:
                    yield key


def factory_sources():
    manifest = read_json(factory_path(FACTORY_MANIFEST), {})
    reviewed = manifest["reviewed"]
    changes = set(reviewed).symmetric_difference(reviewed_files())
    if changes:
        raise ValueError("Состав поставки требует проверки: " + ", ".join(sorted(changes)))
    sources = dict(reviewed)
    for key in manifest["documents"]:
        if key in sources or key == FACTORY_MANIFEST:
            raise ValueError(f"Повтор источника {key}")
        sources[key] = None
    return sources


def source_digest(body):
    return hashlib.sha256(body.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def factory_document(key, expected):
    path = factory_path(key)
    body = path.read_text(encoding="utf-8-sig")
    if key.startswith(tuple(folder + "/" for folder in REVIEW_ROOTS)):
        if not expected or source_digest(body) != expected:
            raise ValueError(f"Проверьте изменённый материал перед поставкой: {key}")
    if key == "docs/STREAMXR_EDITOR_LEARNING_RU.md":
        body = re.sub(r" на пути `[A-Za-z]:[/\\][^`]+`", "", body)
        body = re.sub(r" \[Учебный объект\]\(https://www\.figma\.com/design/[^)]+\)", "", body)
        body = re.sub(r"\?fuid=\d+", "", body)
    return {"content": clean(body), "encoding": "text", "updated": 0}


def check_scope(data, project_names=()):
    # Product documentation may point to the product's own design library.
    library = json.loads(data["files"]["docs/design-system/stream-ds.json"]["content"])["source"]
    if not re.fullmatch(r"[A-Za-z0-9]{22}", library):
        raise ValueError("Некорректный идентификатор дизайн-системы")
    names = {name.strip().casefold() for name in project_names if name.strip()}

    def validate(text, where):
        neutral = text.replace("figma.com/design/" + library, "")
        if PRIVATE_LOCATION.search(neutral) or any(name in text.casefold() for name in names):
            raise ValueError(f"Обнаружена привязка к проекту в {where}. Заводской набор не записан.")

    for key, item in data["files"].items():
        validate(key + "\n" + item["content"], key)
    validate(json.dumps(data, ensure_ascii=False), "метаданных")


def verify_scope_archive(directory):
    """Read each original back from a quarantined ZIP without extracting or activating it."""
    manifest = read_json(directory / "manifest.json", {})
    root = manifest["candidate_root"].replace("\\", "/").rstrip("/").lower()
    if (not root or manifest["project_key"] != hashlib.sha256(root.encode("utf-8")).hexdigest()
            or manifest.get("status") != "pending_review" or manifest.get("active") is not False):
        raise ValueError("Неверный ключ проекта или состояние архива")
    checksum = (directory / "sources.sha256").read_text(encoding="ascii").split()[0]
    records = manifest["files"]
    with (directory / "sources.zip").open("rb") as raw:
        if hashlib.sha256(raw.read()).hexdigest() != checksum:
            raise ValueError("Контрольная сумма архива не совпала")
        raw.seek(0)
        with zipfile.ZipFile(raw) as archive:
            if not records or sorted(records) != sorted(archive.namelist()):
                raise ValueError("Состав архива не совпал с описью")
            for name, record in records.items():
                if (not name.startswith(tuple(folder + "/" for folder in REVIEW_ROOTS))
                        or any(part in ("", "..", ".") for part in name.split("/"))
                        or "\\" in name or ":" in name):
                    raise ValueError("Некорректный путь в архиве")
                with archive.open(name) as source:
                    digest = hashlib.sha256()
                    size = 0
                    while chunk := source.read(65536):
                        size += len(chunk)
                        digest.update(chunk)
                if size != record["size"] or digest.hexdigest() != record["sha256"]:
                    raise ValueError("Проверка оригинала не пройдена")
    return len(records)


def scope_report(project_names=()):
    """Read only. Never export a profile or alter tracked files."""
    data = factory_data(project_names)
    print(f"Проверено материалов: {len(data['files'])}. Непроверенных файлов в каталогах поставки нет.")


def factory_data(project_names=()):
    """Build all channels from the same reviewed source, never from a profile."""
    files, aliases, skills, bodies, agents = {}, {}, [], {}, []
    for key, expected in sorted(factory_sources().items()):
        path = ROOT / key
        entry = factory_document(key, expected)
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
    version = (ROOT / "VERSION").read_text(encoding="utf-8-sig").strip()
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
    check_scope(data, project_names)
    return data


def build(check_only=False, project_names=()):
    data = factory_data(project_names)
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
    print(f"Материалов {len(data['files'])}, агентов {len(data['snapshot']['agents'])}, навыков {len(data['snapshot']['skills'])}.")
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["build", "verify", "export", "scope"])
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--project-name", action="append", default=[], help="Дополнительное имя проекта для исключения")
    parser.add_argument("--archive", type=Path, help="Папка с описью и ZIP для проверки в режиме scope")
    args = parser.parse_args()
    if args.archive and args.command != "scope":
        parser.error("--archive поддерживается только для scope")
    if args.command == "scope":
        scope_report(args.project_name)
        if args.archive:
            print(f"Проверено оригиналов в архиве: {verify_scope_archive(args.archive)}.")
    elif args.command in ("build", "verify"):
        build(check_only=args.command == "verify", project_names=args.project_name)
    else:
        data = export(args.profile or profile_root())
        print(f"Снимок сохранён: {len(data['agents'])} агентов, {len(data['skills'])} навыков")


if __name__ == "__main__":
    main()
