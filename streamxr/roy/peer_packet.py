"""Owner-authorized resubmission of the three bounded plan artifacts to the same reviewer."""
import io
import json
import subprocess
import sys
import time
import zipfile

from . import dispatch, goals, governance, peer_work as work, plan_revision as plan


def package(folder):
    record=plan.verify(folder)
    command=[sys.executable,"-B","-m","streamxr.roy.plan_revision",str(folder.relative_to(plan.ROOT))]
    proc=subprocess.run(command,cwd=plan.ROOT,capture_output=True,timeout=60)
    if proc.returncode or json.loads(proc.stdout)!=record:
        raise ValueError("Проверка не пройдена")
    text=(folder/"plan.md").read_text(encoding="utf-8")
    lines=text.splitlines()
    result=["python "+" ".join(command[1:]),"exit=0",proc.stdout.decode(),"plan.md"]
    for i,line in enumerate(lines,1):
        if line.startswith(("| Версия |","| Архив HEAD |","| Установленный EXE |","S13 контролирует","| W-","- S","### Угрозы","### Пять метрик","Подробности находятся")) and (i<30 or i>text[:text.index("## 6. Ответственность")].count("\n")):
            result.append(f"{i}  {line}")
    blob=io.BytesIO()
    with zipfile.ZipFile(blob,"w") as archive:
        for name,data in [("plan.md",text.encode()),("revision.json",(folder/"revision.json").read_bytes()),
                          ("verification.txt","\n".join(result).encode())]:
            archive.writestr(zipfile.ZipInfo(name),data,compress_type=zipfile.ZIP_DEFLATED)
    return blob.getvalue()


def resubmit(db,api,n,stop,*,approved_plan=None):
    row=db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
    w=work.lookup(db,n)
    work.check(db,row,w)
    step=governance.schedule(db,row)[0]
    folder=work.output(w,dispatch.latest(db,n,1))
    data=package(folder)
    digest=work.sha(data)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        record=json.loads(archive.read("revision.json"))
        if (work.digest_from_job(step["job"])!=work.sha(archive.read("plan.md"))
                or record["source"]!=w["source"] or stop.is_set()):
            raise ValueError("Изменился план или остановлена служба")
    from .executor import _local_result
    if _local_result(step["job"])["evidence"]!=[json.dumps(record,sort_keys=True)]:
        raise ValueError("Изменился пакет")
    ref=w["ref"]+"-A"
    key=step["job"][:12]
    name="Roy-"+(plan.ROOT/"VERSION").read_text().strip()+"-"+digest[:12]+".zip"
    with dispatch.locked(db):
        work.check(db,row,w)
        parent=db.execute("""SELECT mid FROM roy_peer_reports WHERE goal=? AND seq=1
                       AND verdict='возврат' AND job=?""",(n,step["job"])).fetchone()
        if (not parent or not governance.verified(db,row,step) or row["state"]!="blocked"
                or not db.execute("SELECT 1 FROM goals WHERE id=? AND state='blocked' AND note=?",(n,row["note"])).fetchone()):
            raise ValueError("Нет активного возврата")
        install(db)
        if approved_plan:
            if approved_plan!=(parent[0],record["plan"]):
                raise ValueError("Разрешение не относится к этой ревизии")
            name="plan.md"
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                data=archive.read(name)
            digest=work.sha(data)
            if digest!=record["plan"]:
                raise ValueError("Подменён план")
        db.execute("INSERT INTO roy_peer_packets VALUES(?,?,?,?,NULL)",(n,step["job"],parent[0],digest))
    caption=(f"@{work.escalation._PEER} {ref} · повторная проверка после возврата №{parent[0]}. "
             f"План, полные SHA-256 и вывод команды с номерами строк. SHA-256 этого пакета {digest}. "
             f"Исходники и EXE не вложены. Ответь в исходной теме №{w['topic']} отдельным сообщением "
             f"«{ref} принят {key}» или «{ref} возврат {key}» с замечаниями.")
    if approved_plan:
        caption=(f"@{work.escalation._PEER} {ref} · plan.md отдельно после возврата №{parent[0]}. "
                 f"python -B -m streamxr.roy.plan_revision work/{folder.name} · код 0. "
                 f"Вывод исходной проверки {json.dumps(record)}. Архив и EXE относятся к исходному замеру A. "
                 f"Для приёмки ответь «{ref} принят {key}» или «{ref} возврат {key}» с замечаниями.")
    if stop.is_set() or not work.valid(db,w):
        raise ValueError("Доступ отозван")
    mid=api.send_review_document(w["chat"],name,data,caption,reply_to=parent[0])
    with dispatch.locked(db):
        db.execute("UPDATE roy_peer_packets SET mid=? WHERE goal=? AND job=? AND parent=?",(mid,n,step["job"],parent[0]))
        goals.log(db,n,"peer.package",1,step["job"],json.dumps(dict(mid=mid,sha=digest)))
        if work.valid(db,w) and db.execute("""UPDATE goals SET state='paused',note=?
          WHERE id=? AND state='blocked' AND note=?""",("Жду проверки Нолика · "+ref,n,row["note"])).rowcount:
            if approved_plan:
                from . import peer_lessons
                peer_lessons.record(db,w,"A",json.dumps(dict(ok=True,receipt=mid,sha=digest)).encode())
            db.execute("UPDATE roy_peer_reports SET stamp=?,mid=NULL,verdict=NULL WHERE goal=? AND seq=1 AND mid=?",
                       (int(time.time()),n,parent[0]))
    return mid

def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS roy_peer_packets(
          goal INTEGER,job TEXT,parent INTEGER,sha TEXT,mid INTEGER,PRIMARY KEY(goal,job,parent))""")


def process(db,api,stop):
    if db.execute("SELECT 1 FROM meta WHERE k='desktop_manual_review' AND v='1'").fetchone():
        return False
    """StreamXR's own review worker resumes only an explicit evidence return."""
    if stop.is_set() or not db.execute("SELECT 1 FROM sqlite_master WHERE name='roy_peer_reports'").fetchone():
        return False
    install(db)
    pending=db.execute("""SELECT r.goal,r.mid,g.note FROM roy_peer_reports r
        JOIN goals g ON g.id=r.goal JOIN roy_peer_work w ON w.goal=g.id
        WHERE r.seq=1 AND r.verdict='возврат' AND g.state='blocked' AND r.mid IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM roy_peer_packets p WHERE p.goal=g.id AND p.job=r.job)
          AND NOT EXISTS (SELECT 1 FROM goal_log l WHERE l.goal=g.id AND l.event='peer.packet.error')
          ORDER BY r.stamp LIMIT 1""").fetchone()
    if not pending:
        return False
    n,parent,note=pending
    if "plan.md" not in note.lower() or not ("файл" in note.lower() or "revision.json" in note.lower()):
        return False
    try:
        resubmit(db,api,n,stop)
    except Exception as exc:
        db.rollback()
        with dispatch.locked(db):
            goals.log(db,n,"peer.packet.error",1,detail=type(exc).__name__)
            db.execute("UPDATE goals SET note=? WHERE id=? AND state='blocked'",
                       ("Доставка пакета не подтверждена · "+type(exc).__name__+" · "+note[:230],n))
        return False
    return True
