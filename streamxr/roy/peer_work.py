"""Owner-imported, content-bound work orders from the pinned reviewer."""
import hashlib
import json
import re
import time

from . import assignment, brain, dialogue, dispatch, escalation, governance, rooms


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS roy_work_outbox(
       id INTEGER PRIMARY KEY,goal INTEGER,body_hash TEXT,mid INTEGER,stamp INTEGER)""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS roy_work_outbox_clean AFTER DELETE ON outbox
       BEGIN DELETE FROM roy_work_outbox WHERE id=OLD.id; END""")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_peer_work(
       goal INTEGER PRIMARY KEY, ref TEXT NOT NULL, digest TEXT NOT NULL,
       owner INTEGER NOT NULL, project TEXT NOT NULL, peer INTEGER NOT NULL,
       chat INTEGER NOT NULL, topic INTEGER NOT NULL, mid INTEGER NOT NULL,
       report_mid INTEGER NOT NULL, nonce TEXT NOT NULL, plan TEXT NOT NULL,
       source TEXT NOT NULL, UNIQUE(owner,project,ref))""")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_peer_reports(
       goal INTEGER,seq INTEGER,job TEXT,stamp INTEGER,verdict TEXT,mid INTEGER,
       PRIMARY KEY(goal,seq,job))""")


def normalize(data):
    if (data["schema"] not in ("urn:streamxr:roy:execution:1","urn:streamxr:roy:execution:2")
            or not re.fullmatch(r"WORK-[0-9A-Z-]{4,48}",data["goal_key"])
            or data["ordered"] is not True or data["reviewer"]!="verifier"
            or data["coordinator"]!="roy" or not 1<=len(data["steps"])<=8):
        raise ValueError("Неверная структура поручения")
    items=[]
    for i,r in enumerate(data["steps"],1):
        deps=[i-1] if i>1 else []
        if (type(r["seq"]) is not int or r["seq"]!=i or r["block"]!=chr(64+i)
                or r["depends_on"]!=deps or r["reviewed_by"]!="verifier"
                or not 0<len(r["title"].strip())<=300 or not 0<len(r["criterion"].strip())<=1500
                or sha(r["criterion"].encode())!=r["criterion_sha256"]):
            raise ValueError(f"Неверный шаг {i}")
        # External kind is never trusted as an execution instruction.
        logical=r["work_type"]
        work={"planning":"architecture","test":"code","code":"code"}[logical]
        role=r["assigned_to"]
        if not assignment.valid_reviewer(work,role,"verifier"):
            raise ValueError(f"Недоступное назначение {i}")
        items.append(dict(seq=i,role=role,reviewer="verifier",work_type=work,
                          task=r["block"]+" · "+logical+" · "+r["title"],
                          criterion=r["criterion"],kind="answer" if logical=="planning" else "action",
                          depends_on=deps))
    return items


def valid(db,w):
    meta=dict(db.execute("SELECT k,v FROM meta WHERE k IN ('owner','peer','peer_group','peer_name','rights')"))
    return (meta.get("owner")==str(w["owner"]) and meta.get("peer")==str(w["peer"])
            and meta.get("peer_group")==str(w["chat"]) and w["chat"]<0
            and meta.get("peer_name","").casefold()==escalation._PEER.casefold()
            and json.loads(meta["rights"]).get(w["project"])=="submit"
            and rooms.public(db,w["chat"]) and bool(db.execute(
                "SELECT 1 FROM roy_rooms WHERE chat=? AND owner=? AND nonce=?",
                (w["chat"],w["owner"],w["nonce"])).fetchone()))


def lookup(db,n):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='roy_peer_work'").fetchone():
        return None
    return db.execute("SELECT * FROM roy_peer_work WHERE goal=?",(n,)).fetchone()


def reply(db,w,body,*,intro=False):
    if (db.execute("SELECT 1 FROM meta WHERE k='desktop_manual_review' AND v='1'").fetchone()
            and not db.execute("SELECT 1 FROM meta WHERE k=? AND v=?",("peer_reports:"+str(w["goal"]),w["plan"])).fetchone()):
        return None
    if not valid(db,w):
        raise governance.InvalidBinding()
    install(db)
    mid=w["mid"] if intro else w["report_mid"]
    oid=dialogue.send(db,w["chat"],"@"+escalation._PEER+" "+body,
                      thread=w["topic"],mid=mid)
    message=db.execute("SELECT body FROM outbox WHERE id=?",(oid,)).fetchone()[0]
    db.execute("INSERT INTO roy_work_outbox VALUES(?,?,?,?,?)",
               (oid,w["goal"],sha(message.encode()),mid,int(time.time())))
    return oid


def delivery(roy,row):
    db=roy.db
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='roy_work_outbox'").fetchone():
        return None
    item=db.execute("SELECT goal,body_hash,mid,stamp FROM roy_work_outbox WHERE id=?",(row["id"],)).fetchone()
    if not item:
        return None
    w=lookup(db,item[0])
    return bool(w and valid(db,w) and roy.owner==w["owner"] and escalation._pinned(roy)
                and 0<=roy.now()-item[3]<900 and row["owner"]==w["chat"]
                and row["topic"]==w["topic"] and row["buttons"]=="null"
                and row["reply_mid"]==item[2] and item[2] in (w["mid"],w["report_mid"])
                and sha(row["body"].encode())==item[1]
                and db.execute("SELECT 1 FROM goals WHERE id=? AND owner=? AND project=? AND state NOT IN ('stopped','stopping')",
                               (w["goal"],w["owner"],w["project"])).fetchone())



def register(db,project,raw,approved_digest,mid,report_mid,source):
    """Local owner entry only. Telegram cannot supply or widen the grant."""
    from . import goals
    if sha(raw)!=approved_digest or not re.fullmatch("[0-9a-f]{64}",source):
        raise ValueError("Сверьте исходные файлы")
    data=json.loads(raw)
    steps=normalize(data)
    ref=data["goal_key"]
    with dispatch.locked(db):
        install(db)
        owner=brain.owner(db)
        origin=db.execute("""SELECT d.chat,d.actor,d.topic,r.nonce FROM dialogue d
           JOIN roy_rooms r ON d.chat=r.chat AND d.owner=r.owner
           JOIN dialogue b ON b.chat=d.chat AND b.actor=d.actor AND b.topic=d.topic
           WHERE d.owner=? AND d.peer=1 AND b.peer=1 AND d.mid=? AND b.mid=?
           AND instr(d.body,?)>0 AND instr(b.body,?)>0""",(owner,mid,report_mid,ref,ref)).fetchone()
        if not origin:
            raise ValueError("Нет поручения в теме")
        prior=db.execute("SELECT * FROM roy_peer_work WHERE owner=? AND project=? AND ref=?",
                         (owner,project,ref)).fetchone()
        if prior:
            if prior["digest"]!=approved_digest or prior["source"]!=source or not valid(db,prior):
                raise ValueError("Версия или права изменены")
            return prior["goal"]
        n=db.execute("""INSERT INTO goals(owner,project,title,body,created,phase)
            VALUES(?,?,?,?,?,'steps')""",(owner,project,"StreamXR",ref+" · "+data["title"],int(time.time()))).lastrowid
        row=db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
        governance.save(db,row,steps)
        plan=db.execute("SELECT revision FROM roy_plans WHERE goal=?",(n,)).fetchone()[0]
        db.execute("INSERT INTO roy_peer_work VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (n,ref,approved_digest,owner,project,origin[1],origin[0],origin[2],mid,report_mid,origin[3],plan,source))
        w=lookup(db,n)
        goals.log(db,n,"accepted",detail=ref)
        for s in steps:
            db.execute("INSERT INTO steps(goal,seq,role,task,criterion,kind) VALUES(?,?,?,?,?,?)",
                       (n,*(s[k] for k in ("seq","role","task","criterion","kind"))))
        for s in governance.schedule(db,row):
            goals.log(db,n,"team.assigned",s["seq"],detail=json.dumps(dict(
                work=s["work_type"],executor=s["role"],reviewer=s["reviewer"],
                after=s["depends_on"],skill=s["skill_id"])))
        goals.log(db,n,"planned",detail=plan)
        reply(db,w,f"{ref} · цель №{n} зарегистрирована. СТРИМ → проекты → StreamXR → Ход работы → Рой · проект. "
              f"Шагов {len(steps)}, последовательное исполнение, проверяет verifier. "
              "Для planning у архитектора использую тип architecture, для тестов разработчика — code. "
              f"Критерии сохранены. SHA-256 графа (начало) {plan[:16]}. Это регистрация, выполнение проверю отдельно.",intro=True)
        return n

def check(db,row,w):
    if (not valid(db,w) or w["owner"]!=row["owner"] or w["project"]!=row["project"]
            or not row["body"].startswith(w["ref"]+" · ")
            or db.execute("SELECT revision FROM roy_plans WHERE goal=?",(row["id"],)).fetchone()[0]!=w["plan"]):
        raise governance.InvalidBinding()


def output(w,op):
    from . import plan_revision
    if not re.fullmatch("[a-f0-9]{32}",op["operation_id"]):
        raise governance.InvalidBinding()
    return plan_revision.inputs()/(w["ref"]+"-A-"+op["operation_id"])


def prepare(runner,row,step,w):
    from . import plan_revision, executor
    db=runner.db
    op=dispatch.claim(runner,row,step)
    if not op:
        return
    try:
        files=plan_revision.compile_plan(w["source"])
        with dispatch.locked(db):
            check(db,row,w)
            if not dispatch.live_claim(runner,op):
                raise executor.DispatchCancelled()
            folder=output(w,op)
            folder.mkdir()
            for file,raw in files.items():
                with (folder/file).open("xb") as f:
                    f.write(raw)
            record=json.loads(files["revision.json"])
            job=executor._remember(row["project"],step["role"],"git + plan_revision",
                    "Сформирован проект правок "+folder.name+"/plan.md · SHA-256 "+record["plan"],
                    [json.dumps(record,sort_keys=True)],False)
            dispatch.accepted(runner,op,job)
    except Exception:
        dispatch.interrupted(runner,op,step)
        raise


def notify_review(db,row,step,w,extra=""):
    from . import goals
    n=row["id"]
    seq=step["seq"]
    code=w["ref"]+"-"+chr(64+seq)
    key=step["job"][:12]
    db.execute("INSERT INTO roy_peer_reports VALUES(?,?,?,?,NULL,NULL)",(n,seq,step["job"],int(time.time())))
    outbound=reply(db,w,f"{code} · цель №{n}, шаг {seq}. Локальная проверка пройдена. Квитанция {step['job']}. "
          +extra+f"\nДля перехода ответь отдельной строкой «{code} принят {key}» или «{code} возврат {key}» с замечаниями. До проверки жду.")
    prefix="Жду проверки Нолика · " if outbound else "Вопрос Нолику не отправлен · "
    db.execute("UPDATE goals SET state='paused',note=? WHERE id=?",(prefix+code,n))
    goals.log(db,n,"peer.review",seq,step["job"],code)


def review_plan(runner,row,step,w):
    from . import plan_revision, goals, goal_profile
    db=runner.db
    op=dispatch.latest(db,row["id"],1)
    folder=output(w,op)
    record=plan_revision.verify(folder)
    from .executor import _local_result
    receipt=_local_result(step["job"])
    if (record["source"]!=w["source"] or not receipt or receipt["projectId"]!=row["project"]
            or receipt["evidence"]!=[json.dumps(record,sort_keys=True)]):
        raise governance.InvalidBinding()
    with dispatch.locked(db):
        check(db,row,w)
        if (not runner.current(row["id"]) or not goal_profile.current(db,row)
                or runner.stop.is_set() or dispatch.epoch(db,row["id"])!=op["goal_epoch"]
                or governance.choose(governance.schedule(db,row))!=step):
            return
        governance._binding(db,row,step)
        governance.observe(db,row,step,"pass")
        db.execute("UPDATE steps SET state='pass',reason=? WHERE goal=? AND seq=1",
                   ("Проверены архив, дерево и структура плана. Ожидается внешняя оценка.",row["id"]))
        goals.log(db,row["id"],"review.pass",1,step["job"])
        notify_review(db,row,step,w,
            f"Пункт 1. HEAD {record['commit']}, дерево {record['tree']}. SHA-256 (первые 16 знаков) архива HEAD {record['archive'][:16]}. "
            f"EXE {record['exe'][:16]}. Полные суммы в revision.json. Архив без незакоммиченных изменений.\n"
            f"Пункт 2. work/{folder.name}/plan.md:1 и §6, SHA-256 (начало) {record['plan'][:16]}. "
            f"python -m streamxr.roy.plan_revision work/{folder.name} — verify() успешно, 24 владельца W, 7 эталонов, 5 метрик. "
            "План исправлен отдельной копией. Проверка структуры не подтверждает содержание. Публикации не было.")


def incoming(db,chat,topic,actor,mid,body):
    """Only explicit decisions on an outstanding receipt in its original topic."""
    from . import goals
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='roy_peer_reports'").fetchone():
        return False
    match=re.fullmatch(r"(WORK-[A-Z0-9-]+)-([A-H])\s+(принят|возврат)\s+([0-9a-f]{12})(?:[.\s]+(.*))?",
                       body.strip(),re.I|re.S)
    if not match:
        return False
    ref,letter,decision,key,note=match.groups()
    seq=ord(letter.upper())-64
    with dispatch.locked(db):
        w=db.execute("""SELECT w.* FROM roy_peer_work w JOIN roy_peer_reports r ON r.goal=w.goal
           WHERE w.chat=? AND w.topic=? AND w.peer=? AND w.ref=? AND r.seq=?
           AND substr(r.job,1,12)=? AND r.verdict IS NULL AND w.mid<?""",
           (chat,topic,actor,ref.upper(),seq,key.lower(),mid)).fetchone()
        if not w or not valid(db,w):
            return False
        n=w["goal"]
        row=db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
        if row["state"]!="paused" or not row["note"].startswith("Жду проверки Нолика"):
            return False
        check(db,row,w)
        step=governance.schedule(db,row)[seq-1]
        if step["state"]!="pass" or not step["job"].startswith(key.lower()) or not governance.verified(db,row,step):
            return False
        accepted=decision.lower()=="принят"
        db.execute("UPDATE roy_peer_reports SET verdict=?,mid=? WHERE goal=? AND seq=? AND job=?",
                   (decision.lower(),mid,n,seq,step["job"]))
        db.execute("UPDATE goals SET state=?,note=?,due=0 WHERE id=?",
                   ("active" if accepted else "blocked","" if accepted else "Возврат · "+(note or "")[:300],n))
        goals.log(db,n,"peer.accept" if accepted else "peer.return",seq,step["job"],str(mid))
        reply(db,w,f"{w['ref']} · шаг {seq}. "+("Проверку получил, продолжаю." if accepted else "Возврат зарегистрировал, переход остановлен."))
        return True

def recover_plan_reports(db,n):
    """Recover a missing transport receipt once after migration. Never replay unknown delivery."""
    from . import plan_revision
    with dispatch.locked(db):
        w=lookup(db,n)
        row=db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
        check(db,row,w)
        step=governance.schedule(db,row)[0]
        if (row["state"]!="paused" or not governance.verified(db,row,step)
                or not db.execute("SELECT 1 FROM roy_peer_reports WHERE goal=? AND seq=1 AND job=? AND verdict IS NULL",
                                  (n,step["job"])).fetchone()):
            raise governance.InvalidBinding()
        folder=output(w,dispatch.latest(db,n,1))
        record=plan_revision.verify(folder)
        if record["source"]!=w["source"] or record["plan"]!=digest_from_job(step["job"]):
            raise governance.InvalidBinding()
        result=[]
        for intro,mid in ((True,w["mid"]),(False,w["report_mid"])):
            if (db.execute("SELECT 1 FROM roy_delivery_receipts WHERE chat=? AND topic=? AND parent=? AND stamp>=?",
                           (w["chat"],w["topic"],mid,row["created"])).fetchone()
                    or db.execute("SELECT 1 FROM outbox WHERE owner=? AND reply_mid=?",(w["chat"],mid)).fetchone()):
                continue
            if intro:
                body=(f"{w['ref']} · цель №{n} зарегистрирована. СТРИМ → проекты → StreamXR → Ход работы → Рой · проект. "
                      "Шесть шагов A–F, каждый зависит от предыдущего. A — architect, B–F — coder, все проверяет verifier. "
                      "В ядре planning сопоставлен с architecture, test с code. Критерии сверены по исходным хешам. Жду проверки A.")
            else:
                code=w["ref"]+"-A"
                job=step["job"]
                body=(f"{code} · цель №{n}. Локальная проверка пройдена. Квитанция {job}.\n"
                      f"1. HEAD {record['commit']}, дерево {record['tree']}. Архив только HEAD, без локальных изменений. "
                      f"Начало SHA-256 архива {record['archive'][:16]}, EXE {record['exe'][:16]}.\n"
                      f"2. work/{folder.name}/plan.md:1 и §6. Начало SHA-256 плана {record['plan'][:16]}. "
                      f"python -m streamxr.roy.plan_revision work/{folder.name} — код 0. "
                      "24 назначения W, 7 эталонов, 5 метрик, угрозы и свёртка дублей. Полные суммы в revision.json. "
                      "Проверка структуры не доказывает содержание. Исходник сохранён.\n"
                      f"Для приёмки ответь в этой теме отдельным сообщением «{code} принят {job[:12]}» или «{code} возврат {job[:12]}» с замечаниями. До проверки жду.")
            result.append(reply(db,w,body,intro=intro))
        return result


def digest_from_job(job):
    from .executor import _local_result
    return json.loads(_local_result(job)["evidence"][0])["plan"]
