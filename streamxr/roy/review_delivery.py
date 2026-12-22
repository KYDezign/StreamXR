"""One delivery per approved evidence file. Unknown delivery requires reconciliation."""
import hashlib
import json
import time
from . import dispatch, escalation, goals, peer_work

def deliver(db,api,n,parent,data,expected,summary,*,plan_file=False):
    digest=hashlib.sha256(data).hexdigest()
    if digest!=expected or db.in_transaction:
        raise ValueError("unapproved payload or transaction")
    with dispatch.locked(db):
        w=peer_work.lookup(db,n)
        row=db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
        peer_work.check(db,row,w)
        if row["state"] not in ("paused","running","queued") or not db.execute(
            "SELECT 1 FROM meta WHERE k=? AND v=?",("peer_reports:"+str(n),w["plan"])).fetchone():
            raise PermissionError()
        if not db.execute("SELECT 1 FROM dialogue WHERE chat=? AND mid=? AND topic IN (0,?) AND actor=? AND peer=1",
                          (w["chat"],parent,w["topic"],w["peer"])).fetchone():
            raise PermissionError("reply target")
        db.execute("""CREATE TABLE IF NOT EXISTS roy_evidence_files(
            goal INTEGER,plan TEXT,digest TEXT,parent INTEGER,stamp INTEGER,mid INTEGER,
            PRIMARY KEY(goal,plan,digest))""")
        key=(n,w["plan"],digest)
        old=db.execute("SELECT mid FROM roy_evidence_files WHERE goal=? AND plan=? AND digest=?",key).fetchone()
        if old:
            if old[0] is None:
                raise RuntimeError("delivery unknown")
            return old[0]
        db.execute("INSERT INTO roy_evidence_files VALUES(?,?,?,?,?,NULL)",(*key,parent,int(time.time())))
    name="plan.md" if plan_file else "Roy-0.57.0-"+digest[:12]+".zip"
    mid=api.send_review_document(w["chat"],name,data,"@"+escalation._PEER+" "+w["ref"]+" · "+summary+"\nSHA-256 "+digest,reply_to=parent)
    with dispatch.locked(db):
        db.execute("UPDATE roy_evidence_files SET mid=? WHERE goal=? AND plan=? AND digest=?",(mid,*key))
        goals.log(db,n,"peer.evidence",detail=json.dumps(dict(mid=mid,sha=digest,parent=parent)))
    return mid
