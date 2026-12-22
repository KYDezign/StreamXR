"""Private project consultations. No prompts, paths or model replies are forwarded."""
import hashlib
import json
import re
import sqlite3
import time
from . import brain, dialogue, dispatch, escalation, rooms

RULES = {
    "release_revision": ("Перед поставкой сверь версию, локальную ревизию и удалённую ветку. Решение о публикации остаётся у владельца.",
                         r"(?:git ls-remote|ревизи|коммит|тег)"),
    "project_mcp": ("Проверяй регистрацию сервера и отдельное успешное чтение VERSION в этой сессии.",
                    r"(?:tools/list|sx_read|mcp.config|version)"),
    "review": ("Сохрани исходное наблюдение и проверь исправление повторным независимым замером.",
               r"(?:повтор|наблюден|сравн|воспроизв)"),
}


def request(db, req):
    from . import core
    from .bot import Roy
    if (set(req)!={"action","project","session","issue","ticket"} or req["issue"] not in RULES
            or not re.fullmatch(r"[a-z0-9-]{8,64}",req["ticket"]) or brain._active.get() is not None):
        raise brain.Unavailable("Неверная привязка консультации.")
    state=core._snapshot()
    if (state["projectId"]!=req["project"] or state["session"]!=req["session"] or not state["ready"]
            or not req["session"].startswith(req["project"]+":")):
        raise brain.Unavailable("Сменился чат проекта.")
    class Session:
        get, put, event = Roy.get, Roy.put, Roy.event
        now=staticmethod(time.time)
    roy=Session()
    roy.db=db
    with dispatch.locked(db):
        if (not escalation._pinned(roy) or not rooms.allowed(db,int(roy.get("group")))
                or json.loads(roy.get("rights") or "{}").get(req["project"])!="submit"):
            raise brain.Unavailable("Проверьте назначение рецензента и права проекта.")
        db.execute("""CREATE TABLE IF NOT EXISTS roy_project_review(
         ticket TEXT PRIMARY KEY, owner INTEGER, project TEXT, issue TEXT, stamp INTEGER,
         chat INTEGER, peer INTEGER, mid INTEGER, digest TEXT, matched INTEGER, proof TEXT)""")
        if db.execute("SELECT 1 FROM roy_project_review WHERE ticket=?",(req["ticket"],)).fetchone():
            return dict(queued=False,duplicate=True)
        if db.execute("SELECT count(*) FROM roy_project_review WHERE stamp>?",(time.time()-3600,)).fetchone()[0]>=3:
            return dict(queued=False)
        if not dialogue.ask_peer(roy,req["issue"]):
            return dict(queued=False)
        db.execute("""INSERT INTO roy_project_review(ticket,owner,project,issue,stamp,chat,peer)
                      VALUES(?,?,?,?,?,?,?)""",(req["ticket"],brain.owner(db),req["project"],req["issue"],
                      roy.get("peer_start"),roy.get("peer_group"),roy.get("peer")))
        return dict(queued=True)


def capture(roy,chat,mid,msg):
    db=roy.db
    if not msg or not rooms._exists(db,"roy_project_review") or not escalation._pinned(roy):
        return
    row=db.execute("""SELECT * FROM roy_project_review WHERE owner=? AND stamp=? AND chat=? AND peer=?
                      AND mid IS NULL""",(roy.owner,roy.get("peer_start"),chat,roy.get("peer"))).fetchone()
    sent=int(roy.get("peer_sent_mid") or 0)
    if (not row or not sent or not 0<=roy.now()-row["stamp"]<1800 or not rooms.allowed(db,chat)
            or json.loads(roy.get("rights") or "{}").get(row["project"])!="submit"
            or (msg.get("reply_to_message") or {}).get("message_id")!=sent
            or not escalation._matches(roy,dict(sent_mid=sent,outbox=None,chat=chat),mid,msg)):
        return
    answer=db.execute("""SELECT body FROM dialogue WHERE chat=? AND mid=? AND actor=? AND owner=?
                        AND peer=1 AND publish=1""",(chat,mid,row["peer"],roy.owner)).fetchone()
    if not answer or row["issue"] not in RULES:
        return
    matched=int(bool(re.search(RULES[row["issue"]][1],answer[0],re.I)))
    db.execute("UPDATE roy_project_review SET mid=?,digest=?,matched=? WHERE ticket=? AND mid IS NULL",
               (mid,hashlib.sha256(answer[0].encode()).hexdigest(),matched,row["ticket"]))
    roy.event("project.review.candidate" if matched else "project.review.received")


def summary(db,owner,allowed):
    if not rooms._exists(db,"roy_project_review"):
        return []
    return [dict(issue=issue,stamp=stamp,mid=mid,matched=bool(matched),verified=bool(proof))
            for project,issue,stamp,mid,matched,proof in db.execute(
             "SELECT project,issue,stamp,mid,matched,proof FROM roy_project_review WHERE owner=? ORDER BY stamp DESC LIMIT 8",
             (owner,)) if project in allowed]


def checked(db, req):
    """Only deterministic local checks can promote an advisory, never the text of the answer."""
    from pathlib import Path
    from . import core
    import subprocess
    if set(req)!={"action","session","project"} or brain._active.get() is not None:
        raise ValueError()
    snapshot=core._snapshot()
    project=req["project"]
    if (snapshot["projectId"]!=project or snapshot["session"]!=req["session"]
            or snapshot["project"]!="StreamXR" or not rooms._exists(db,"roy_project_review")):
        return {"rules":[]}
    owner=brain.owner(db)
    def permitted():
        rights=db.execute("SELECT v FROM meta WHERE k='rights'").fetchone()
        return rights and brain.owner(db)==owner and json.loads(rights[0]).get(project)=="submit"
    if not permitted():
        return {"rules":[]}
    root=Path(__file__).resolve().parents[2]
    items=db.execute("""SELECT ticket,issue,digest,proof FROM roy_project_review WHERE owner=? AND project=?
        AND mid IS NOT NULL AND matched=1 ORDER BY stamp DESC LIMIT 8""",(owner,project)).fetchall()
    rules=[]
    for ticket,issue,digest,proof in items:
        if issue not in RULES or issue=="review":
            continue
        if not proof:
            try:
                version=(root/"VERSION").read_text().strip()
                if not re.fullmatch(r"\d+\.\d+\.\d+",version):
                    continue
                if issue=="project_mcp":
                    observed=core._call("sx_read",{"path":"VERSION"}).strip()
                    if observed!=version:
                        continue
                else:
                    if json.loads((root/"frontend/package.json").read_bytes())["version"]!=version:
                        continue
                    refs=subprocess.check_output(["git","rev-parse","HEAD","@{upstream}"],cwd=root,timeout=4,
                        stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)).decode().splitlines()
                    if len(refs)!=2 or not all(re.fullmatch("[a-f0-9]{40,64}",s) for s in refs):
                        continue
                    observed="local-tracking-only:"+"/".join(refs)
                proof=hashlib.sha256(json.dumps([digest,version,observed]).encode()).hexdigest()
            except (OSError,ValueError,KeyError,subprocess.SubprocessError,core.CoreError):
                continue
            with dispatch.locked(db):
                if not permitted():
                    return {"rules":[]}
                db.execute("UPDATE roy_project_review SET proof=? WHERE ticket=? AND digest=? AND proof IS NULL",
                           (proof,ticket,digest))
        if RULES[issue][0] not in rules:
            rules.append(RULES[issue][0])
    return {"rules":rules if permitted() else []}
