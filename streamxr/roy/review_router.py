"""Classify a review once. Never expose tools or private chat records to a peer."""
import json
import re
import time
from . import planning, prompts, peer_work, peer_review, peer_lessons, rooms, brain, dispatch

KINDS=("вопрос","отчёт","задача","команда","шум","небезопасно")
TOOLS=("none","submit_goal","goal_status","report","ask_owner","skill")
SCHEMA=planning._object(dict(kind=planning._enum(KINDS),tool=planning._enum(TOOLS),
    topics={"type":"array","maxItems":5,"items":planning._string(80)},
    answer=planning._string(2900,0),question=planning._string(420,0)))


def bound(db,r):
    if not rooms._exists(db,"roy_peer_work"):
        return
    matches=[]
    refs=re.findall(r"\bWORK-[A-Z0-9-]+",r["body"].upper())
    numbered=bool(re.search(r"(?m)^[ \t*-]*N-\d{2}[.: (]",r["body"]))
    for w in db.execute("""SELECT w.* FROM roy_peer_work w JOIN goals g ON g.id=w.goal
            JOIN meta m ON m.k='peer_reports:'||w.goal AND m.v=w.plan
            WHERE w.chat=? AND w.owner=? AND w.peer=? AND w.mid<?
            AND g.state IN ('active','paused','blocked')""",
            (r["chat"],r["owner"],r["actor"],r["mid"])):
        same=w["topic"]==r["topic"]
        linked=not same and r["topic"]>0 and rooms._exists(db,"roy_evidence_files") and db.execute(
            """SELECT 1 FROM roy_evidence_files WHERE goal=? AND plan=? AND mid IS NOT NULL
               AND mid<? AND (mid=? OR parent=?)""",(w["goal"],w["plan"],r["mid"],r["topic"],r["topic"])).fetchone()
        if not (same or linked or (r["topic"]==0 and (refs or numbered))):
            continue
        if peer_work.valid(db,w) and all(x==w["ref"] or x.startswith(w["ref"]+"-") or
                (numbered and re.fullmatch(r"WORK-\d{4}",x) and w["ref"].startswith(x+"-")) for x in refs):
            matches.append(w)
    if len(matches)==1:
        return matches[0]


def classify(db,r,model):
    from .bot import SECRET
    text=r["body"]
    if SECRET.search(text) or len(text)>4400 or brain.remote():
        raise ValueError("unavailable")
    history=db.execute("""SELECT body FROM dialogue WHERE chat=? AND topic=? AND owner=?
        AND actor=? AND peer=1 AND mid<? AND state='done' AND stamp>=? ORDER BY mid DESC LIMIT 3""",
        (r["chat"],r["topic"],r["owner"],r["actor"],r["mid"],r["stamp"]-1800)).fetchall()
    packet=dict(question=text,history=[i[0][:480] for i in reversed(history) if not SECRET.search(i[0])])
    data=peer_review.analyse(model,packet,SCHEMA)
    if (not isinstance(data,dict) or data.get("kind") not in KINDS or data.get("tool") not in TOOLS
        or not isinstance(data.get("topics"),list) or not all(isinstance(t,str) and len(t)<=80 for t in data["topics"])
        or len(data["topics"])>5):
        raise ValueError("invalid intent")
    # Structured actions use only trusted state. Never publish the model's draft.
    if data["tool"] in ("submit_goal","goal_status","report","skill") or data["kind"] in ("задача","команда","шум","небезопасно"):
        data=dict(data,answer="",question="")
    for key,limit in (("answer",2900),("question",420)):
        s=data.get(key)
        if (not isinstance(s,str) or len(s)>limit or SECRET.search(s)
            or re.search(r"(?i)@|https?://|[a-z]:[\\/]|^/|(?:принят|возврат)\s+[0-9a-f]{12}",s)):
            raise ValueError("invalid public response")
    return data


def apply(db,r,w,data):
    from . import peer_checks
    kind,tool=data["kind"],data["tool"]
    if kind in ("шум","небезопасно") or re.match(r"(?i)^(уже отвечал|спасибо|получил подтверждение|жду\b)",r["body"]):
        return ""
    # A reviewer may refer to a registered order without creating a duplicate.
    if (w["ref"] in r["body"] and (kind in ("задача","команда") or tool=="submit_goal")
            and any(k in r["body"] for k in peer_checks.LABELS)
            and not re.search(r"(?i)\b(?:повтори|перепроверь|проверь|перезапусти)\b",r["body"])):
        kind,tool="отчёт","goal_status"
    if tool=="ask_owner" and data["question"].strip():
        from . import dialogue
        dialogue.send(db,r["owner"],f"Уточнение по цели №{w['goal']} · сообщение №{r['mid']}. "+data["question"])
        return "Передал вопрос владельцу."
    if tool=="submit_goal" or kind in ("задача","команда"):
        # Reuse an existing signed scope only for its previously approved, read-only checks.
        if (rooms._exists(db,"roy_parallel_checks") and w["ref"] in r["body"]
                and any(k in r["body"] for k in peer_checks.LABELS)
                and re.search(r"(?i)\b(?:повтори|перепроверь|проверь|перезапусти)\b",r["body"])):
            task=db.execute("SELECT * FROM roy_parallel_checks WHERE goal=? AND seq=5",(w["goal"],)).fetchone()
            row=db.execute("SELECT * FROM goals WHERE id=?",(w["goal"],)).fetchone()
            if (task and task["state"]=="checked" and peer_checks.eligible(db,row,w,task)
                    and any(not x.get("ok") for x in json.loads(task["proof"]).values())):
                db.execute("UPDATE roy_parallel_checks SET state='queued',heartbeat=? WHERE goal=?",
                           (int(time.time()),w["goal"]))
                return f"Цель №{w['goal']} · поставил в очередь повторную проверку E."
        # A proposal is not an executable goal. Only the owner can approve a new one.
        db.execute("""CREATE TABLE IF NOT EXISTS roy_review_proposals(
          goal INTEGER,plan TEXT,mid INTEGER,topics TEXT,state TEXT,PRIMARY KEY(goal,plan,mid))""")
        db.execute("INSERT OR IGNORE INTO roy_review_proposals VALUES(?,?,?,?,'pending')",
            (w["goal"],w["plan"],r["mid"],json.dumps(data["topics"])))
        from . import dialogue
        dialogue.send(db,r["owner"],f"Рецензент предложил задачу №{r['mid']} для цели №{w['goal']}. Проверьте её в чате проекта перед запуском.")
        return f"Зарегистрировал предложение №{r['mid']} для цели №{w['goal']}. Для запуска требуется подтверждение владельца."
    if tool in ("report","goal_status"):
        row=db.execute("SELECT * FROM goals WHERE id=?",(w["goal"],)).fetchone()
        peer_work.check(db,row,w)
        status=peer_checks.status(db,w["goal"]) or peer_checks.waiting(db,row)
        if status:
            return f"Цель №{w['goal']} · "+status["label"]+" "+status.get("detail","")
        return ""
    if tool=="skill":
        return prompts.guidance()
    answer=" ".join(x.strip() for x in (data["answer"],data["question"]) if x.strip())
    if not answer or answer.casefold() in r["body"].casefold() or re.search(
            r"(?i)\b(?:принял|проверил|выполнил|отправил|запустил|исправил|готово|сделано|закрыл)\b",answer):
        return ""
    return answer[:2900]


def respond(db,r,core):
    from . import dialogue
    from .core import CoreError
    w=bound(db,r)
    if not w:
        return False
    if not db.execute("SELECT 1 FROM dialogue WHERE chat=? AND mid=? AND state='queued'",(r["chat"],r["mid"])).fetchone():
        return True
    start=time.monotonic()
    try:
        with brain.turn(db,r["actor"],private=False):
            data=classify(db,r,brain.preferred(core))
        source="model"
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,CoreError,brain.Unavailable):
        data=peer_review.fallback(r["body"])
        source="fallback"
    with dispatch.locked(db):
        current=bound(db,r)
        if not current or current["plan"]!=w["plan"] or not dialogue._current(db,r):
            return True
        if not db.execute("UPDATE dialogue SET state='done' WHERE chat=? AND mid=? AND state='queued'",
                          (r["chat"],r["mid"])).rowcount:
            return True
        if data["kind"] not in ("шум","небезопасно"):
            peer_lessons.capture(db,w,r["mid"],w["ref"]+" "+r["body"])
        tracked=register_items(db,w,r["mid"],r["body"])
        answer=apply(db,r,w,data) if not tracked else ""

        db.execute("""CREATE TABLE IF NOT EXISTS roy_review_turns(
            goal INTEGER,plan TEXT,mid INTEGER,kind TEXT,tool TEXT,source TEXT,ms INTEGER,topics TEXT,
            PRIMARY KEY(goal,plan,mid))""")
        db.execute("INSERT OR IGNORE INTO roy_review_turns VALUES(?,?,?,?,?,?,?,?)",
            (w["goal"],w["plan"],r["mid"],data["kind"],data["tool"],source,
             int((time.monotonic()-start)*1000),json.dumps(data["topics"],ensure_ascii=False)))
        db.execute("UPDATE dialogue SET answer=? WHERE chat=? AND mid=?",(answer,r["chat"],r["mid"]))
        if answer and rooms.public(db,r["chat"]):
            duplicate=db.execute("""SELECT 1 FROM dialogue WHERE chat=? AND topic=? AND actor=? AND peer=1
                AND mid<>? AND stamp>=? AND answer=? LIMIT 1""",(r["chat"],r["topic"],r["actor"],r["mid"],r["stamp"]-900,answer)).fetchone()
            if not duplicate:
                dialogue.send(db,r["chat"],answer,thread=r["topic"],mid=r["mid"],limit=2900)
    return True

def register_items(db,w,mid,body):
    """Only queue scoped review items. Never execute strings from attachments."""
    from . import goals
    import hashlib
    items=re.findall(r"(?m)^[ \t*-]*(N-[0-9]{2})[.:][ \t]+([^\r\n]+)",body)
    if not items or not peer_work.valid(db,w) or mid<=w["mid"]:
        return []
    db.execute("""CREATE TABLE IF NOT EXISTS roy_review_items(
        goal INTEGER,plan TEXT,code TEXT,digest TEXT,mid INTEGER,summary TEXT,state TEXT,
        PRIMARY KEY(goal,plan,code,digest))""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS clear_peer_items AFTER INSERT ON meta
        WHEN NEW.k IN ('owner','peer','peer_group','rights','group')
        BEGIN DELETE FROM roy_review_items; END""")
    from .bot import SECRET,clean
    added=[]
    for code,line in items[:50]:
        if SECRET.search(line):
            continue
        key=hashlib.sha256(" ".join(line.split()).encode()).hexdigest()
        if db.execute("INSERT OR IGNORE INTO roy_review_items VALUES(?,?,?,?,?,?,?)",
                (w["goal"],w["plan"],code,key,mid,clean(line,1000),"pending")).rowcount:
            added.append(code)
    if added:
        goals.log(db,w["goal"],"peer.items",detail=json.dumps(dict(mid=mid,codes=added)))
    return added
