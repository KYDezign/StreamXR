"""One desktop address, one public question. No history or model output."""
import json
import re
import sqlite3
import time
from hashlib import sha256
from . import brain, core, dialogue, dispatch, escalation, rooms


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS roy_direct_review(
        ticket TEXT PRIMARY KEY,owner INTEGER,project TEXT,session TEXT,chat INTEGER,nonce TEXT,
        peer INTEGER,stamp INTEGER,oid INTEGER UNIQUE,digest TEXT,mid INTEGER,status TEXT)""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS roy_direct_clear AFTER DELETE ON outbox
        BEGIN UPDATE roy_direct_review SET oid=NULL,status=CASE WHEN status='queued' THEN 'failed' ELSE status END
        WHERE oid=OLD.id; END""")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_direct_answers(
        ticket TEXT,mid INTEGER,stamp INTEGER,body TEXT,PRIMARY KEY(ticket,mid))""")


def target(db,project):
    m=dict(db.execute("SELECT k,v FROM meta WHERE k IN ('owner','peer','peer_group','peer_name','rights','group','bot')"))
    chat=int(m.get("peer_group") or 0)
    owner=brain.owner(db)
    if (not owner or chat>=0 or m.get("group")!=str(chat) or not rooms.public(db,chat)
        or m.get("peer_name","").casefold()!=escalation._PEER.casefold()
        or not m.get("peer") or m["peer"] in (str(owner),m.get("bot"))
        or json.loads(m.get("rights","{}")).get(project)!="submit"):
        return None
    r=db.execute("SELECT nonce FROM roy_rooms WHERE chat=? AND owner=?",(chat,owner)).fetchone()
    if r and r[0]:
        return owner,chat,r[0],int(m["peer"])


def request(db,req):
    from .bot import clean
    if set(req)!={"action","project","session","ticket","address"} or brain._active.get() is not None:
        raise ValueError()
    v=req["address"]
    if not isinstance(v,str) or len(v)>1250 or not re.fullmatch(r"[a-f0-9-]{36}",req["ticket"]):
        raise ValueError()
    report=re.fullmatch(r"(?:рой[,\s]+)?(?:напиши|отправь|передай|сообщи)\s+нолику\s+(?:результат(?:ы)?|отч[её]т)(?:\s+и\s+(?:прими следующую задачу|продолжай(?: работу)?))?[.!]*",v,re.I)
    if not report and not re.match(r"^(?:Нолик\s*[,:\u2014!]|(?:рой[,\s]+)?(?:спроси|узнай|уточни)\s+у\s+нолика(?:\s*[,:\u2014-]?\s+))",v,re.I):
        raise brain.Unavailable("Укажите получателя.")
    question=re.sub(r"^(?:Нолик[\s,:!?\u2014-]+|(?:рой[,\s]+)?(?:спроси|узнай|уточни)\s+у\s+нолика\s*[,:\u2014-]?\s+)","",v,count=1,flags=re.I)
    question=re.sub(r"(?:[,;]\s*|\s+и\s+)(?:затем\s+)?(?:продолжай|продолжи)(?:\s+работу)?[.!]*$","",question,flags=re.I).strip()
    match=re.fullmatch(r"(\S.*)",question,re.S)
    if (not match or clean(v)!=v or brain.local_only(v) or re.search(r"(?i)@|[a-z]:[\\/]|/(home|users)/|https?://",v)):
        raise brain.Unavailable("Нужен отдельный вопрос без секретов, адресов, ссылок и путей.")
    ui=core._heartbeat()
    p,s=req["project"],req["session"]
    if not p or ui["projectId"]!=p or ui["session"]!=s or not s.startswith(p+":") or ui["view"]!="workspace":
        raise brain.Unavailable("Проверьте открытый проект.")
    body="@"+escalation._PEER+" "+match[1]
    digest=sha256(body.encode()).hexdigest()
    now=int(time.time())
    with dispatch.locked(db):
        install(db)
        dest=target(db,p)
        if not dest:
            raise brain.Unavailable("Нет разрешения на консультацию в этой группе.")
        owner,chat,nonce,peer=dest
        if report:
            from . import peer_checks,peer_work
            db.row_factory=sqlite3.Row
            if not all(rooms._exists(db,t) for t in ("roy_stream_bindings","roy_parallel_checks")):
                raise brain.Unavailable("В чате нет итогов проверки.")
            rows=db.execute("""SELECT g.*,c.proof,c.epoch AS checked_epoch FROM goals g
                JOIN roy_stream_bindings b ON b.goal=g.id AND b.owner=g.owner AND b.project=g.project
                JOIN roy_parallel_checks c ON c.goal=g.id AND c.seq=5 AND c.state='checked'
                WHERE g.owner=? AND g.project=? AND b.session=? AND g.state IN ('active','paused','blocked')""",
                (owner,p,s)).fetchall()
            if len(rows)!=1:
                raise brain.Unavailable("Нужна одна цель с завершённой проверкой E в этом чате.")
            row=rows[0]
            w=peer_work.lookup(db,row["id"])
            if not w or w["chat"]!=chat or row["checked_epoch"]!=dispatch.epoch(db,row["id"]):
                raise brain.Unavailable("Проверка устарела. Сверьте состояние цели.")
            peer_work.check(db,row,w)
            proof=json.loads(row["proof"])
            if set(proof)!=set(peer_checks.LABELS) or any(type(proof[k].get("ok")) is not bool for k in proof):
                raise brain.Unavailable("Не все проверки завершены.")
            result=", ".join(k+(" пройден" if proof[k]["ok"] else " требует доработки") for k in peer_checks.LABELS)
            body=f"@{escalation._PEER} Цель №{row['id']} · последние проверки E. "+result+"."
            digest=sha256(body.encode()).hexdigest()
        db.execute("DELETE FROM roy_direct_answers WHERE stamp<?",(now-86400,))
        old=db.execute("SELECT session,digest FROM roy_direct_review WHERE ticket=?",(req["ticket"],)).fetchone()
        if old:
            if tuple(old)!=(s,digest):
                raise ValueError()
            return dict(duplicate=True)
        if db.execute("SELECT 1 FROM roy_direct_review WHERE owner=? AND digest=? AND stamp>? AND status!='failed'",
                      (owner,digest,now-60)).fetchone():
            raise brain.Unavailable("Этот вопрос уже в очереди или отправлен.")
        oid=dialogue.send(db,chat,body)
        db.execute("INSERT INTO roy_direct_review VALUES(?,?,?,?,?,?,?,?,?,?,NULL,'queued')",
                   (req["ticket"],owner,p,s,chat,nonce,peer,now,oid,digest))
    return dict(queued=True)


def delivery(roy,row):
    db=roy.db
    if not rooms._exists(db,"roy_direct_review"):
        return None
    item=db.execute("SELECT * FROM roy_direct_review WHERE oid=?",(row["id"],)).fetchone()
    if not item:
        return None
    return (item["status"]=="queued" and item["owner"]==roy.owner and row["owner"]==item["chat"]
        and not row["topic"] and not row["reply_mid"] and row["buttons"]=="null"
        and 0<=roy.now()-item["stamp"]<600 and sha256(row["body"].encode()).hexdigest()==item["digest"]
        and target(db,item["project"])==tuple(item[k] for k in ("owner","chat","nonce","peer")))


def capture(roy,msg):
    from . import group
    from .bot import clean
    db=roy.db
    parent=msg.get("reply_to_message")
    if not isinstance(parent,dict) or not rooms._exists(db,"roy_direct_review"):
        return False
    sender=msg.get("from") or {}
    chat=msg["chat"]["id"]
    if (not group._direct(msg) or sender.get("is_bot") is not True or not escalation._pinned(roy)
        or str(sender.get("id"))!=roy.get("peer") or not isinstance(msg.get("text"),str)
        or str((parent.get("from") or {}).get("id"))!=str(roy.bot_id) or parent.get("chat",{}).get("id",chat)!=chat):
        return False
    row=db.execute("""SELECT * FROM roy_direct_review WHERE chat=? AND peer=? AND mid=?
                       AND status='sent' AND stamp>?""",(chat,sender["id"],parent.get("message_id"),roy.now()-86400)).fetchone()
    if not row or target(db,row["project"])!=tuple(row[k] for k in ("owner","chat","nonce","peer")):
        return False
    if type(msg.get("message_id")) is not int or msg["message_id"]<=row["mid"]:
        return False
    db.execute("INSERT OR IGNORE INTO roy_direct_answers VALUES(?,?,?,?)",
               (row["ticket"],msg["message_id"],int(roy.now()),clean(msg["text"],4000)))
    return True


def feed(db,p,s):
    if not rooms._exists(db,"roy_direct_review"):
        return []
    dest=target(db,p)
    if not dest:
        return []
    answer=[]
    for r in db.execute("""SELECT * FROM roy_direct_review WHERE project=? AND session=? AND owner=? AND chat=?
         AND nonce=? AND peer=? AND stamp>? ORDER BY stamp DESC LIMIT 10""",(p,s,*dest,int(time.time())-86400)):
        labels={"queued":"Вопрос Нолику в очереди","sent":"Telegram подтвердил отправку · №"+str(r["mid"]),
                "failed":"Отправка Нолику не подтверждена","unknown":"Доставка неизвестна. Автоповтор отключён."}
        answer.append(dict(id=r["ticket"]+"-status",author="roy",stamp=r["stamp"],source="Telegram",text=labels[r["status"]]))
        for mid,t,body in db.execute("SELECT mid,stamp,body FROM roy_direct_answers WHERE ticket=? ORDER BY mid DESC LIMIT 5",(r["ticket"],)):
            answer.append(dict(id="direct-"+str(mid),author="peer",stamp=t,
                               source=f"Telegram · №{mid} → №{r['mid']}",text=body))
    return answer
