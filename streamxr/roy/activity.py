"""One read-only owner snapshot; no prompts, destinations or model output."""
from contextlib import contextmanager
import json
import sqlite3
import threading
import time

from . import brain

_guard = threading.Lock()
_inflight = {}
_last = None


@contextmanager
def track(provider,model,effort):
    """Instrument the actual call only. Never count a configured or loaded model."""
    global _last
    token = object()
    request = dict(provider=provider,model=model,effort=effort,started=int(time.time()))
    with _guard:
        _inflight[token] = request
    success = False
    try:
        yield
        success = True
    finally:
        with _guard:
            _inflight.pop(token,None)
            _last = dict(request,ended=int(time.time()),ok=success)


def snapshot(db):
    from . import delivery_receipts, project_progress, scene_plan, scene_order
    saved, start = db.row_factory, not db.in_transaction
    counts = dict(active=0,paused=0,blocked=0,done=0)
    latest, unavailable, lessons = None, 0, set()
    work=None
    try:
        db.row_factory = sqlite3.Row
        if start:
            db.execute("BEGIN")
        owner = brain.owner(db)
        if not owner:
            raise ValueError()
        rights = db.execute("SELECT v FROM meta WHERE k='rights'").fetchone()
        allowed = {k for k,v in (json.loads(rights[0]) if rights else {}).items() if v in ("read","submit")}
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if {"goals","goal_log"} <= tables:
            rows = db.execute("""SELECT g.id,g.owner,g.project,g.title,g.body,g.state,g.created,
                l.rowid,l.stamp,l.seq,l.event,l.job,l.detail
                FROM goals g LEFT JOIN goal_log l ON l.rowid=(
                  SELECT max(t.rowid) FROM goal_log t WHERE t.goal=g.id)
                WHERE g.owner=? ORDER BY coalesce(l.stamp,g.created) DESC,l.rowid DESC""",(owner,))
            for r in rows:
                if r["project"] not in allowed:
                    continue
                signal=None
                if "roy_peer_work" in tables:
                    from . import peer_checks
                    signal=peer_checks.status(db,r["id"])
                    if signal or work is None:
                        work=signal or peer_checks.waiting(db,r)
                state="active" if signal and signal["state"]=="running" else r["state"]
                if state in counts:
                    counts[state]+=1
                try:
                    profile = {}
                    job = db.execute("SELECT binding,config,state_json FROM roy_scene_jobs WHERE goal=?",
                                     (r["id"],)).fetchone() if "roy_scene_jobs" in tables else None
                    if job:
                        cfg = json.loads(job["config"])
                        if cfg["project"]!=r["project"] or job["binding"]!=scene_order.binding(r,job["config"]):
                            raise ValueError()
                        project_progress._profile(profile,scene_plan.selection(cfg))
                        if cfg.get("workshop"):
                            data = json.loads(job["state_json"])
                            lessons.update(project_progress.verified_lessons(data["workshop"]))
                    if latest is None:
                        ev = project_progress._event(r) if r["event"] else {}
                        latest = dict(id=r["id"],stamp=r["stamp"] or r["created"],
                                      label=ev.get("label","Цель создана"),status=ev.get("status","start"),
                                      state=r["state"],model=profile.get("model",""),effort=profile.get("effort",""))
                except (ValueError,TypeError,KeyError,AttributeError,IndexError,RecursionError):
                    unavailable += 1
        delivery = delivery_receipts.latest(db)
        from . import techniques
        methods = techniques.audit_summary(db,owner)
        from . import project_advice
        reviews = project_advice.summary(db,owner,allowed)
    finally:
        db.row_factory = saved
        if start and db.in_transaction:
            db.rollback()
    with _guard:
        active, last = list(_inflight.values()), _last
    return dict(now=int(time.time()),active=active,last=last,goals=counts,latest=latest,work=work,
                lessons=len(lessons),methods=methods,reviews=reviews,delivery=delivery,unavailable=unavailable)
