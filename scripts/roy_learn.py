"""Локальная сверка. Никакой записи в редакторы, общий профиль или реестр навыков."""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from streamxr.roy import lessons


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def project_rows(folder, project_name):
    rows = read(folder / "lessons.json")
    previous = "0" * 64
    verified = {}
    for number, row in enumerate(rows, 1):
        content = {k: v for k, v in row.items() if k != "digest"}
        sha = digest(json.dumps(content, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode())
        if (row["project"] != project_name or row["number"] != number
                or row["previous"] != previous or sha != row["digest"]):
            raise ValueError("Разрыв цепочки уроков.")
        previous = sha
        if row["state"] != "verified" or not row["evidence"]:
            continue
        proofs = [sha]
        for item in row["evidence"]:
            code = item["sha256"]
            path = folder / "evidence" / (code + ".md")
            if (not re.fullmatch("[a-f0-9]{64}", code) or item["file"] != f"evidence/{code}.md"
                    or path.resolve() != path or not path.is_file() or digest(path.read_bytes()) != code):
                break
            proofs.append(code)
        else:
            verified[number] = proofs
    return len(rows), verified


def journal(path, projects, add):
    # Из заголовков запросов нужны только идентификаторы. Поля текста и ответы не разбираются.
    counters = {"events": 0, "errors": 0, "unbound": 0}
    groups = defaultdict(lambda: {"ok": {}, "error": {}})
    turns = {}
    tools = {("backlog", "set_status"): "backlog", ("figma_bridge", "figma_create"): "canvas",
             ("files", "fs_read"): "read", ("connectors", "connect_connector"): "connect"}
    fields = ("type", "taskId", "projectId", "connector", "tool", "status")
    with path.open("rb") as stream:
        for line in stream:
            request = b'"type":"request"' in line
            if not request and b'"type":"exec"' not in line:
                continue
            try:
                # Только поля верхнего уровня. Вложенные данные инструмента не определяют область.
                event = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(event, dict) or event.get("type") not in ("request", "exec"):
                continue
            data = {key: str(event[key]) for key in fields if type(event.get(key)) in (str, int)}
            del event
            request = data.get("type") == "request"
            turn = data.get("taskId")
            if not turn:
                continue
            if request:
                turns[turn] = data.get("projectId")
                continue
            project = data.get("projectId", turns.get(turn))
            if project not in projects or turns.get(turn, project) != project:
                counters["unbound"] += 1
                continue
            status = data.get("status")
            counters["events"] += 1
            counters["errors"] += int(status == "error")
            key = tools.get((data.get("connector"), data.get("tool")))
            if key and status in ("ok", "error"):
                groups[project, key][status][turn] = digest(line.rstrip(b"\r\n"))
    for (project, key), group in groups.items():
        # Наличие разных исходов обосновывает дополнительную проверку, не причинную связь.
        if len(group["error"]) >= 2 and len(group["ok"]) >= 2:
            add(key, project, [proof for bucket in group.values() for proof in list(bucket.values())[:2]])
    return counters


def collect(profile, other):
    ui = read(profile / "stream-core/mcp/desktop.json")["interface"]
    def resolve(folder):
        project, = [str(row["id"]) for row in ui["projects"] if row["name"] == folder.name]
        return project
    main, secondary = resolve(ROOT), resolve(other)
    if main == secondary:
        raise ValueError("Нужны два разных проекта.")
    entries = []
    def add(key, project, proof):
        reason = lessons.METHODS[key][3]
        if bool(reason) != (project is None):
            raise ValueError("Не определена область метода.")
        entries.append({"key": key, "scope": "*" if reason else lessons.scope(project),
                        "proof": proof, "basis": reason})
    count, valid = project_rows(other / "Docs" / ROOT.name, other.name)
    counts = {"lessons": count, "verified": len(valid)}
    # Проверенные вручную пары разных наблюдений. Привязка к конкретной версии журнала.
    if valid.get(102, [""])[0].startswith("345bfd3d500f33f9"):
        for key, a, b in (("widget", 5, 33), ("camera", 4, 55), ("materials", 8, 102),
                          ("gesture", 9, 61), ("contrast", 12, 79), ("handoff", 31, 85),
                          ("units", 67, 99), ("session", 10, 43)):
            if a in valid and b in valid:
                add(key, secondary, valid[a] + valid[b])
    acceptance = ROOT / "docs/acceptance"
    decisions = (acceptance / "20261221/decisions.jsonl").read_bytes().splitlines()
    checked = {"local": "ddebf56c67a85051", "separate": "fb49db745ecd5775", "bind": "612a984f060ead0d",
               "repeat": "d34bf7efcd2b9113", "restore": "64b24c23b47b77ba"}
    counts["decisions"] = 0
    for line in decisions:
        for key, prefix in checked.items():
            if digest(line).startswith(prefix):
                add(key, None, [digest(line)])
                counts["decisions"] += 1
    counts["acceptance_events"] = 0
    for path in (acceptance / "20261214").rglob("result.jsonl"):
        lines = path.read_bytes().splitlines()
        counts["acceptance_events"] += len(lines)
        refs = {digest(line)[:16]: digest(line) for line in lines}
        for key, a, b in (("grant", "0f1a85e1a6dee4aa", "ed33a1ee6cc27ea4"),
                          ("artifact", "f5a9ce6012323865", "f47ba9030c48f813")):
            if a in refs and b in refs:
                add(key, main, [refs[a], refs[b]])
    learning = profile / "stream-core/learning"
    rounds = read(learning / "control-rounds.json")
    study = read(learning / "editor-study.json")
    counts["rounds"] = sum(row["state"] == "passed" for row in rounds["items"] if str(rounds["projectId"]) == main)
    counts["study"] = sum(row["status"] == "checked" for row in study["items"] if str(study["projectId"]) == main)
    catalog = learning / "figma-community/catalog.sqlite3"
    wal = catalog.with_name(catalog.name + "-wal")
    if wal.exists() and wal.stat().st_size:
        raise ValueError("Каталог ещё обновляется.")
    connection = sqlite3.connect(catalog.as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        counts["course"] = connection.execute("SELECT COUNT(*) FROM course_verifications WHERE status='verified'").fetchone()[0]
        rows = connection.execute("""SELECT DISTINCT v.technique,v.attempt_id,v.source,v.artifact,v.fingerprint
            FROM course_verifications v JOIN course_mentor_reviews r ON v.attempt_id=r.attempt_id
            WHERE v.status='verified' AND r.status='passed'""").fetchall()
    finally:
        connection.close()
    counts["course_reviewed"] = len(rows)
    # Отдельные счётчики архивной выборки. Не складываются с рабочим каталогом.
    history = ROOT / "core/submodels/learning"
    for table in ("practice_events", "practice_revisions", "practice_capability_requests", "course_mentor_reviews"):
        contents = read(history / (table + ".json"))["rows"]
        counts[table] = len(contents)
        if table == "course_mentor_reviews":
            counts["revise"] = sum(row["status"] == "revise" for row in contents)
    role_log = ROOT / "logs/agent_log.jsonl"
    if role_log.is_file():
        with role_log.open("rb") as stream:
            counts["role_events"] = sum(1 for line in stream if line.strip())

    for key in ("figma.auto-layout.padding", "figma.auto-layout.grid-resize", "figma.text.reflow"):
        matches = [r for r in rows if r[0] == key]
        if all(len({r[i] for r in matches if r[i]}) >= 2 for i in (1, 2, 3)):
            add(key, None, [digest(json.dumps(r).encode()) for r in matches])
    counts.update(journal(profile / "journal.jsonl", {main, secondary}, add))
    return {"version": 1, "counts": counts, "entries": entries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", required=True, type=Path)
    args = parser.parse_args()
    profile = Path(os.environ["LOCALAPPDATA"]) / "Programs/StreamXR/data/profile"
    doc = collect(profile, args.project_root.resolve(strict=True))
    target = lessons.location()
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=target.parent, encoding="utf-8", delete=False) as tmp:
        json.dump(doc, tmp, ensure_ascii=False, indent=2)
    os.replace(tmp.name, target)
    print(doc["counts"], [row["key"] for row in doc["entries"]])
    print(lessons.summary())


if __name__ == "__main__":
    main()
