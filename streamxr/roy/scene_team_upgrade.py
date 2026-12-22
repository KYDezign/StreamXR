"""Owner request for a one-time atlas upgrade. Only the normal worker commits job state."""
import json
from pathlib import Path
import re
import time

from . import dispatch, goals, scene_atlas as atlas, scene_audit, scene_order as order
from . import scene_plan as plan, scene_visual


from .scene_team import VERSION


def _install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS roy_scene_team_requests(
        goal INTEGER NOT NULL, binding TEXT NOT NULL, epoch INTEGER NOT NULL, version TEXT NOT NULL,
        project TEXT NOT NULL, audit INTEGER, parent_binding TEXT NOT NULL, audit_binding TEXT NOT NULL,
        stamp INTEGER NOT NULL, PRIMARY KEY(goal,binding,epoch,version))""")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_scene_team_history(
        goal INTEGER NOT NULL, binding TEXT NOT NULL, epoch INTEGER NOT NULL, version TEXT NOT NULL,
        state_json TEXT NOT NULL, stamp INTEGER NOT NULL, PRIMARY KEY(goal,binding,epoch,version))""")


def _job(db, n, project, state):
    row = db.execute("SELECT * FROM goals WHERE id=? AND project=?", (n, project)).fetchone()
    job = db.execute("SELECT * FROM roy_scene_jobs WHERE goal=?", (n,)).fetchone()
    if (not row or not job or not row["owner"] or row["owner"] != order.brain.owner(db)
            or row["state"] != state or not goals.allowed(db, row)
            or order.binding(row, job["config"]) != job["binding"]
            or (state == "done" and job["stage"] != "done")):
        raise PermissionError("order")
    cfg = json.loads(job["config"])
    if cfg["project"] != project or cfg["title"] != row["title"]:
        raise PermissionError("project")
    return job, cfg


def _scope(db, n, project, epoch, audit):
    job, cfg = _job(db, n, project, "active")
    if (dispatch.epoch(db, n) != epoch or not scene_visual.enabled(cfg)
            or cfg.get("audit") or cfg.get("base")
            or (cfg.get("model_profile") and order.brain.snapshot(db) != cfg["model_profile"])):
        raise PermissionError("order profile or epoch")
    parent, old = _job(db, cfg["atlas"], project, "done")
    review, other = _job(db, audit, project, "done") if audit is not None else (None, None)
    if other is not None and (not other.get("audit") or other.get("atlas")):
        raise PermissionError("not a completed audit")
    for source in (old, other):
        if source is not None and (source["root"] != cfg["root"] or source["title"] != cfg["title"]
                                   or plan.selection(source) != plan.selection(cfg)):
            raise PermissionError("unrelated inputs")
    key = (n, job["binding"], epoch, VERSION, project, audit,
           parent["binding"], review["binding"] if review is not None else "")
    return key, job, cfg, old, other


def _inputs(db, cfg, old, audit):
    # File I/O stays outside the writer transaction. Verify again at activation.
    atlas.prior(db, cfg)
    source = order.base(old)
    if source and not atlas.label_ok(cfg.get("base_label", "")):
        raise ValueError("invalid base label")
    if audit is None:
        return bool(source), []
    if (not source or old["sha256"] != audit.get("sha256") or order.base(audit) != source):
        raise ValueError("different source model")
    pairs = audit.get("pairs", [])
    if scene_audit.images(order.safe(Path(cfg["root"])), [p["name"] for p in pairs]) != pairs:
        raise ValueError("changed audit images")
    return True, pairs


def request(db, n, project, epoch, audit=None):
    """Queue an owner upgrade without changing a running worker's token, config or state."""
    with dispatch.locked(db):
        key, job, cfg, old, other = _scope(db, n, project, epoch, audit)
        if json.loads(job["state_json"]).get("team"):
            return False
    _inputs(db, cfg, old, other)
    with dispatch.locked(db):
        current, job, *_ = _scope(db, n, project, epoch, audit)
        if current != key:
            raise PermissionError("changed order")
        if json.loads(job["state_json"]).get("team"):
            return False
        _install(db)
        added = db.execute("INSERT OR IGNORE INTO roy_scene_team_requests VALUES(?,?,?,?,?,?,?,?,?)",
                           (*key, int(time.time()))).rowcount
        if added:
            goals.log(db, n, "scene.team.request", detail=VERSION)
        elif _request_key(db, key[:4]) != key:
            raise ValueError("conflicting upgrade")
        return bool(added)


def _request_key(db, ident):
    row = db.execute("""SELECT goal,binding,epoch,version,project,audit,parent_binding,audit_binding
                        FROM roy_scene_team_requests WHERE goal=? AND binding=? AND epoch=? AND version=?""",
                     ident).fetchone()
    return tuple(row) if row else None


def _base_id(data, label):
    catalog = data["catalog"]
    names = [(z, z["id"]) for z in catalog]
    names.extend((s["duplicate"], s["target"]) for s in data.get("synonyms", []))
    key = atlas.key(label)
    found = {target for z, target in names if key in (atlas.key(z["label"]), atlas.key(z.get("alias", "")))}
    if found:
        if len(found) != 1 or not found <= {z["id"] for z in catalog}:
            raise ValueError("ambiguous base object")
        return found.pop()
    highest = max((int(z["id"].split("_")[1]) for z, _ in names), default=0)
    ident = f"part_{highest+1:03}"
    catalog.append(dict(id=ident, family="unit", label=label, alias=label,
                        design="Пересобрать исходный объект по свидетельствам и сверить с прежним видом."))
    return ident


def _prepare(cfg, data, has_base, pairs):
    if data.get("part"):
        raise ValueError("unfinished part")
    catalog = data["catalog"]
    ids = [z["id"] for z in catalog]
    cursor = data["cursor"]
    revision = data.get("revision") or {}
    resume = revision.get("resume", cursor)
    if (len(set(ids)) != len(ids) or not all(re.fullmatch(r"part_\d{3,5}", k) for k in ids)
            or not 0 <= cursor <= len(ids) or not 0 <= resume <= len(ids)):
        raise ValueError("catalog checkpoint")
    baseline = {}
    for rec in data["finished"]:
        k = rec["id"]
        if k not in ids or k in baseline or not re.fullmatch("[a-f0-9]{64}", rec["sha256"]):
            raise ValueError("finished checkpoint")
        baseline[k] = rec["sha256"]
        rec["rejected"] = rec.get("rejected") or "shape"
    if revision and (cursor == len(ids) or ids[cursor] != revision["id"] or revision["id"] not in baseline):
        raise ValueError("revision checkpoint")
    base_id = _base_id(data, cfg["base_label"]) if has_base else ""
    data["team"] = dict(version=VERSION, baseline=baseline, base_id=base_id, pairs=pairs,
                        profile=plan.selection(cfg))
    if base_id and base_id not in ids and "retry_positions" not in data:
        # Put the former base at the first unvisited slot, preserving all earlier cursor positions.
        catalog.insert(resume,catalog.pop())
    waiting = data.setdefault("rework", {})
    if not waiting.keys() <= baseline.keys():
        raise ValueError("revision without prior model")
    for rec in data["finished"]:
        waiting.setdefault(rec["id"], rec["rejected"])
    waiting.pop(revision.get("id"), None)
    # Previously failed revisions are included above. First attempts without
    # a saved model must use the normal path (no previous render to reopen).
    if "retry_positions" in data:
        if revision or cursor >= len(ids) or ids[cursor] in baseline:
            raise ValueError("retry checkpoint")
        data["retry_positions"] = [i for i, z in enumerate(catalog) if i != cursor and z["id"] not in baseline]
        data["held"] = []
    else:
        if not baseline.keys() <= set(ids[:resume]):
            raise ValueError("finished model ahead of cursor")
        held = {h["id"]: h for h in data["held"]}
        data["held"] = [held.get(k, dict(id=k, stage="gather", issue="missing"))
                        for k in ids[:resume] if k not in baseline]
        data.pop("repeat_held", None)
    # Keep every old diagnosis and superseded version in the immutable checkpoint.
    for k in ("review_reasons", "review_returns", "unresolved", "correction", "specific_queries",
              "assembly", "assembly_plan", "assembly_inputs", "rescan"):
        data.pop(k, None)
    for version in data.get("versions", []):
        version["superseded"] = True
    data["attempt"] = 0


def activate_if_requested(db, n, binding, epoch, cfg, data, check):
    """Called after claiming gather. Only mutate data, never commit the worker's job here."""
    if data.get("team"):
        return False
    if cfg.get("team_version"):
        if cfg["team_version"]!=VERSION:
            raise PermissionError("unsupported method")
        check()
        request(db,n,cfg["project"],epoch)
    if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='roy_scene_team_requests'").fetchone():
        return False
    key = _request_key(db, (n, binding, epoch, VERSION))
    if not key:
        return False
    check()
    current, job, actual, old, other = _scope(db, n, key[4], epoch, key[5])
    if current != key or cfg != actual or job["stage"] != "gather" or not job["token"]:
        raise PermissionError("changed order")
    pending = json.loads(job["state_json"])
    if pending != data:
        raise ValueError("changed checkpoint")
    _prepare(cfg, pending, *_inputs(db, cfg, old, other))
    with dispatch.locked(db):
        check()
        current, latest, *_ = _scope(db, n, key[4], epoch, key[5])
        if (current != key or _request_key(db, key[:4]) != key or latest["stage"] != "gather"
                or latest["token"] != job["token"] or latest["state_json"] != job["state_json"]):
            raise PermissionError("changed checkpoint")
        if db.execute("INSERT OR IGNORE INTO roy_scene_team_history VALUES(?,?,?,?,?,?)",
                      (*key[:4], job["state_json"], int(time.time()))).rowcount:
            goals.log(db, n, "scene.team.checkpoint", detail=VERSION)
        check()
    data.clear()
    data.update(pending)
    return True
