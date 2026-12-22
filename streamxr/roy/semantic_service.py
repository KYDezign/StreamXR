"""Owner-only desktop projection. A decision validates a field correspondence, never a grant."""
import json
import re
import sqlite3
import time

from . import brain, scene_order, scene_worker, semantic_core


def _deny():
    raise brain.Unavailable("У Роя нет доступа к этому проекту или поручению.")


def _records(db,owner,project,goal):
    row=db.execute("""SELECT id,owner,project,title,body FROM goals
                      WHERE id=? AND project=? AND owner=?""",(goal,project,owner)).fetchone()
    if not row:
        _deny()
    steps=db.execute("""SELECT seq,role,state FROM steps WHERE goal=? ORDER BY seq LIMIT 1025""",
                     (goal,)).fetchall()
    if len(steps)>1024:
        raise ValueError()
    job=scene_worker.entry(db,goal)
    data=None
    if job:
        if (scene_order.binding(row,job["config"])!=job["binding"]
                or json.loads(job["config"]).get("project")!=project):
            _deny()
        data=json.loads(job["state_json"])
    return semantic_core.compile_view(project,goal,data,steps)


def _review(db,args,view,key):
    card=next((r for r in view["cards"] if r["reviewable"] and r["id"]==args["id"]),None)
    if not card or card["revision"]!=args["revision"]:
        raise brain.Unavailable("Состав данных изменился. Откройте связь для повторной сверки.")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_field_reviews(
         owner INTEGER NOT NULL, project TEXT NOT NULL, goal INTEGER NOT NULL,
         link TEXT NOT NULL, revision TEXT NOT NULL, decision TEXT NOT NULL, stamp INTEGER NOT NULL,
         CHECK(decision IN ('confirmed','rejected','draft')))""")
    db.execute("""CREATE INDEX IF NOT EXISTS roy_field_scope
                  ON roy_field_reviews(owner,project,goal,link,revision)""")
    prior=db.execute("""SELECT decision FROM roy_field_reviews WHERE owner=? AND project=? AND goal=?
                        AND link=? AND revision=? ORDER BY rowid DESC LIMIT 1""",
                     (*key,card["id"],card["revision"])).fetchone()
    if args["decision"]!=(prior[0] if prior else "draft"):
        db.execute("INSERT INTO roy_field_reviews VALUES (?,?,?,?,?,?,?)",
                   (*key,card["id"],card["revision"],args["decision"],int(time.time())))


def owner_facts(db, row):
    """Provide numeric evidence for the existing private project analyst. No project text."""
    if row["chat"] != row["owner"] or row["owner"] != brain.owner(db):
        return ""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='roy_scene_jobs'").fetchone():
        return ""
    jobs = db.execute("""SELECT g.id FROM goals g JOIN roy_scene_jobs j ON j.goal=g.id
                         WHERE g.owner=? AND g.project=? AND g.state='active' LIMIT 2""",
                      (row["owner"], row["project"])).fetchall()
    if len(jobs) != 1:
        return ""
    n = jobs[0][0]
    view = request(db,dict(action="semantic",project=row["project"],goal=n,query=""))
    metrics = [r["title"] for r in view["cards"] if r["id"].startswith("metric:") or r["id"]=="final"]
    if not metrics:
        return ""
    return f"Журнал проверки, цель №{n}. " + ". ".join(metrics)


def request(db,req):
    write=req.get("action")=="semantic_review"
    allowed={"action","project","goal","query"}
    if write:
        allowed.update(("confirm","revision","id","decision"))
        if (req.get("confirm") is not True or req.get("decision") not in ("confirmed","rejected","draft")
                or type(req.get("id")) is not str or type(req.get("revision")) is not str):
            raise ValueError()
    if (set(req)!=allowed or req["action"] not in ("semantic","semantic_review")
            or type(req["project"]) is not str or not re.fullmatch(r"[\w.-]{1,128}",req["project"])
            or type(req["goal"]) is not int or not 1<=req["goal"]<2**63
            or type(req["query"]) is not str or len(req["query"])>160):
        raise ValueError()
    project,goal=req["project"],req["goal"]
    factory,own=db.row_factory,not db.in_transaction
    if write and not own:
        raise ValueError()
    try:
        db.row_factory=sqlite3.Row
        if own:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        owner=brain.owner(db)
        row=db.execute("SELECT v FROM meta WHERE k='rights'").fetchone()
        rights=json.loads(row[0]) if row else {}
        mode=rights.get(project) if isinstance(rights,dict) else None
        if not owner or mode not in ("read","submit") or write and mode!="submit":
            _deny()
        view=_records(db,owner,project,goal)
        scope=(owner,project,goal)
        if write:
            _review(db,req,view,scope)
        votes={}
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='roy_field_reviews'").fetchone():
            for card in view["cards"]:
                if not card["reviewable"]:
                    continue
                pair=(card["id"],card["revision"])
                row=db.execute("""SELECT decision FROM roy_field_reviews WHERE owner=? AND project=? AND goal=?
                               AND link=? AND revision=? ORDER BY rowid DESC LIMIT 1""",(*scope,*pair)).fetchone()
                if row:
                    votes[pair]=row[0]
        result=semantic_core.search(view,req["query"],votes)
        result["canReview"]=mode=="submit"
        if write:
            db.commit()
        return result
    finally:
        if own and db.in_transaction:
            db.rollback()
        db.row_factory=factory
