"""Only local owner actions. Keep original receipts immutable and re-check them on every toggle."""
import hashlib
import json
import sqlite3
import time

from . import brain, dispatch, goals, scene_order, workshop_feedback as feedback


def _proofs(w):
    seen = set()
    for rec in w.get("verified_lessons", []):
        signal = rec.get("signal")
        if (signal in feedback._LESSONS and signal not in seen
                and rec.get("before") != rec.get("after")
                and all(feedback._hash(rec.get(k)) for k in ("before","after","inputs","blend","scope","mesh"))):
            seen.add(signal)
            identity = [rec[k] for k in ("scope","signal","before","after","blend")]
            yield dict(rec,scope=hashlib.sha256(json.dumps(identity).encode()).hexdigest())


def _log(db, goal, binding):
    if not goal or not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='roy_lesson_log'").fetchone():
        return {}
    log = {}
    for number, scope, enabled, stamp in db.execute(
            "SELECT id,scope,enabled,stamp FROM roy_lesson_log WHERE goal=? AND binding=? ORDER BY id DESC",
            (goal,binding)):
        rows = log.setdefault(scope, [])
        if len(rows)<6:
            rows.append(dict(version=number,enabled=bool(enabled),stamp=stamp))
    return log


def advice(db, w, goal, binding):
    # A running step keeps its initial context. Only subsequent requests see a toggle.
    settings = _log(db, goal, binding)
    off = {feedback._LESSONS[p["signal"]] for p in _proofs(w)
           if settings.get(p["scope"]) and not settings[p["scope"]][0]["enabled"]}
    return [text for text in w["lessons"] if text not in off]


def details(db, view, job, can_write):
    w = json.loads(job["state_json"])["workshop"]
    log = _log(db,view["id"],job["binding"])
    entries = []
    for p in _proofs(w):
        changes = log.get(p["scope"],[])
        entries.append(dict(text=feedback._LESSONS[p["signal"]],scope=p["scope"],
            before=p["before"],after=p["after"],blend=p["blend"],
            unit="сцена" if p["signal"]=="readback" else "модуль",
            stamp=p.get("stamp",0) if type(p.get("stamp")) is int else 0,
            enabled=not changes or changes[0]["enabled"],version=changes[0]["version"] if changes else 0,
            changes=changes,writable=bool(can_write)))
    return entries


def request(db, req):
    if (set(req)!={"action","project","goal","scope","version","enabled","confirm"}
            or req.get("action")!="workshop_lesson" or req.get("confirm") is not True
            or type(req["goal"]) is not int or type(req["project"]) is not str
            or type(req["version"]) is not int or type(req["enabled"]) is not bool
            or not feedback._hash(req["scope"]) or db.in_transaction or brain._active.get() is not None):
        raise brain.Unavailable("Проверьте параметры урока.")
    prev = db.row_factory
    try:
        db.row_factory = sqlite3.Row
        with dispatch.locked(db):
            row = db.execute("SELECT * FROM goals WHERE id=?", (req["goal"],)).fetchone()
            job = db.execute("SELECT * FROM roy_scene_jobs WHERE goal=?", (req["goal"],)).fetchone()
            if (not row or not job or row["project"]!=req["project"] or row["owner"]!=brain.owner(db)
                    or not goals.allowed(db,row) or scene_order.binding(row,job["config"])!=job["binding"]
                    or not json.loads(job["config"]).get("workshop")):
                raise brain.Unavailable("Изменения уроков в этом проекте недоступны.")
            entries = details(db,row,job,True)
            if not any(rec["scope"]==req["scope"] and rec["version"]==req["version"]
                       and rec["enabled"]!=req["enabled"] for rec in entries):
                raise brain.Unavailable("Состояние урока изменилось. Обновите журнал.")
            db.execute("""CREATE TABLE IF NOT EXISTS roy_lesson_log(
                id INTEGER PRIMARY KEY,goal INTEGER NOT NULL,binding TEXT NOT NULL,scope TEXT NOT NULL,
                enabled INTEGER NOT NULL,stamp INTEGER NOT NULL)""")
            db.execute("INSERT INTO roy_lesson_log(goal,binding,scope,enabled,stamp) VALUES(?,?,?,?,?)",
                       (row["id"],job["binding"],req["scope"],req["enabled"],int(time.time())))
            return dict(ok=True,goal=row["id"],enabled=req["enabled"])
    finally:
        db.row_factory = prev
