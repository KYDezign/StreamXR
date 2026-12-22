"""Independent, bounded repository checks for a pinned review order."""
import json
import re
import shutil
import sqlite3
import subprocess
import time

from . import dispatch, goals, governance, peer_work, plan_revision, peer_lessons

ROOT=plan_revision.ROOT
PATHS=("fs_safe.py","mcp_link.py","mcp_bridge.py","mcp_autolink.py","logger.py","check_project.py",
       "backlog.py","auto_builder.py","ai_map.json","tools/streamxr-mcp/index.js",
       "frontend/src/autonomy.js")
RETIRED=("knowledge_seed.factory.json","frontend/src-tauri/src/knowledge_seed.factory.json")
LABELS={"W-02":"E · Тесты интерфейса","W-03":"E · Проверка запуска тестов","W-05":"E · Проверка путей"}


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS roy_parallel_checks(
        goal INTEGER,seq INTEGER,mid INTEGER,epoch INTEGER,state TEXT,code TEXT,
        started INTEGER,heartbeat INTEGER,proof TEXT,PRIMARY KEY(goal,seq))""")


def status(db,n):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='roy_parallel_checks'").fetchone():
        return None
    r=db.execute("SELECT * FROM roy_parallel_checks WHERE goal=? AND state='running'",(n,)).fetchone()
    if not r:
        return None
    until=r["heartbeat"]+12
    ok=until>time.time()
    return dict(id=n,label=LABELS[r["code"]] if ok else "Нет сигнала проверки E",
                state="running" if ok else "blocked",started=r["started"],until=until,
                stamp=r["heartbeat"],detail="A · Жду решения Нолика")


def review_open(row):
    return ((row["state"]=="paused" and row["note"].startswith("Жду проверки Нолика"))
            or (row["state"]=="blocked" and row["note"].startswith("Возврат · ")))


def resume(db,req):
    """Continue only an existing, separately authorized check for this exact desktop goal."""
    from . import brain,core,rooms
    if (set(req)!={"action","project","session","ticket","resume"} or req["resume"] is not True
            or not re.fullmatch(r"[a-f0-9-]{36}",req["ticket"]) or brain._active.get() is not None):
        raise ValueError()
    ui=core._heartbeat()
    p,s=req["project"],req["session"]
    if not p or ui["projectId"]!=p or ui["session"]!=s or ui["view"]!="workspace" or not s.startswith(p+":"):
        raise brain.Unavailable("Сменился чат проекта.")
    db.row_factory=sqlite3.Row
    with dispatch.locked(db):
        if not rooms._exists(db,"roy_stream_bindings"):
            return dict(summary="В этой сессии нет закреплённого поручения.")
        matches=db.execute("""SELECT b.goal FROM roy_stream_bindings b JOIN goals g ON b.goal=g.id
            AND b.project=g.project AND b.owner=g.owner WHERE b.owner=? AND b.project=? AND b.session=?
            AND g.state IN ('active','paused','blocked')""",(brain.owner(db),p,s)).fetchall()
        if len(matches)!=1:
            return dict(summary="Выберите одно поручение в ходе работы. В этой сессии нет однозначной активной цели.")
        n=matches[0][0]
        row=db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
        w=peer_work.lookup(db,n)
        if not w or not peer_work.valid(db,w):
            raise brain.Unavailable("Не подтверждены права на цель.")
        peer_work.check(db,row,w)
        if row["state"]=="active":
            return dict(summary=f"Цель №{n} уже активна. Дублирующий запуск не нужен.")
        if not review_open(row):
            return dict(summary=f"Цель №{n} остановлена. Сначала устраните причину остановки в карточке цели.")
        install(db)
        task=db.execute("SELECT * FROM roy_parallel_checks WHERE goal=? AND seq=5",(n,)).fetchone()
        prefix=f"Цель №{n}. "
        if not task:
            return dict(summary=prefix+"Ожидается решение рецензента. Независимых проверок для повтора нет.")
        if task["state"] in ("running","queued"):
            return dict(summary=prefix+"Проверка E уже выполняется или стоит в очереди.")
        if task["state"]=="checked" and all(json.loads(task["proof"] or "{}").get(k,{}).get("ok") for k in LABELS):
            return dict(summary=prefix+"Проверки E прошли. Для следующего зависимого шага нужно решение по A.")
        if not eligible(db,row,w,task):
            raise brain.Unavailable("Состав шагов или разрешение на проверку изменились.")
        db.execute("""CREATE TABLE IF NOT EXISTS roy_check_restarts(
            ticket TEXT PRIMARY KEY,goal INTEGER,stamp INTEGER,proof TEXT)""")
        if db.execute("SELECT 1 FROM roy_check_restarts WHERE ticket=?",(req["ticket"],)).fetchone():
            return dict(summary=prefix+"Этот запрос уже обработан.")
        now=int(time.time())
        db.execute("""CREATE TABLE IF NOT EXISTS roy_check_evidence(
            log_id INTEGER PRIMARY KEY,goal INTEGER,proof TEXT)""")
        db.execute("""INSERT OR IGNORE INTO roy_check_evidence SELECT rowid,goal,? FROM goal_log
                      WHERE goal=? AND event IN ('checks.ok','checks.fail')""",(task["proof"],n))
        db.execute("INSERT INTO roy_check_restarts VALUES(?,?,?,?)",(req["ticket"],n,now,task["proof"]))
        db.execute("UPDATE roy_parallel_checks SET state='queued',heartbeat=? WHERE goal=? AND seq=5",(now,n))
        goals.log(db,n,"checks.queued",5,detail="W-02")
        return dict(summary=prefix+"Поставил в очередь повторную проверку E по рабочим файлам. Блок B ждёт приёмки A. Проверка не меняет исходники.")


def eligible(db,row,w,task):
    if (not w or not peer_work.valid(db,w) or not review_open(row)
            or task["epoch"]!=dispatch.epoch(db,row["id"])
            or not db.execute("SELECT 1 FROM roy_peer_reports WHERE goal=? AND seq=1 AND (verdict IS NULL OR verdict='возврат')",(row["id"],)).fetchone()):
        return False
    peer_work.check(db,row,w)
    steps=governance.schedule(db,row)
    if len(steps)<5 or steps[4]["role"]!="coder" or steps[4]["work_type"]!="code" or not all(
            code in steps[4]["task"] for code in LABELS):
        return False
    governance.require_profiles(steps[4])
    return True


def discover(db):
    task=db.execute("SELECT * FROM roy_parallel_checks WHERE state='queued' ORDER BY heartbeat LIMIT 1").fetchone()
    if task:
        n=task["goal"]
        row=db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
        now=int(time.time())
        if row and 0<=now-task["heartbeat"]<90 and eligible(db,row,peer_work.lookup(db,n),task):
            db.execute("UPDATE roy_parallel_checks SET state='running',code='W-02',started=?,heartbeat=? WHERE goal=? AND seq=5",(now,now,n))
            goals.log(db,n,"checks.start",5,detail="W-02")
            return n
        db.execute("UPDATE roy_parallel_checks SET state='interrupted' WHERE goal=? AND seq=5",(n,))
        return
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='roy_peer_reports'").fetchone():
        return
    rows=db.execute("""SELECT w.goal AS n,d.mid,d.body FROM roy_peer_work w
       JOIN goals g ON g.id=w.goal JOIN dialogue d ON d.actor=w.peer AND d.chat=w.chat
       AND d.topic=w.topic AND d.owner=w.owner AND d.peer=1 AND d.mid>w.mid
       JOIN roy_peer_reports r ON r.goal=w.goal AND r.seq=1 AND r.verdict IS NULL
       WHERE g.state='paused' AND g.note LIKE 'Жду проверки Нолика%'
       AND NOT EXISTS(SELECT 1 FROM roy_parallel_checks p WHERE p.goal=w.goal)
       AND instr(d.body,'W-02') AND instr(d.body,'W-03') AND instr(d.body,'W-05')
       ORDER BY d.mid DESC LIMIT 10""").fetchall()
    for n,mid,body in rows:
        # Never pass sender text, commands or paths to a shell.
        if not re.search(r"(?i)\b(?:начинай|начни|запусти|проверь|запускай)\s+(?:блок\s+)?[EЕ]\b",body):
            continue
        w=peer_work.lookup(db,n)
        row=db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
        peer_work.check(db,row,w)
        steps=governance.schedule(db,row)
        if len(steps)<5 or steps[4]["role"]!="coder" or steps[4]["work_type"]!="code" or not all(
                code in steps[4]["task"] for code in LABELS):
            continue
        governance.require_profiles(steps[4])
        now=int(time.time())
        db.execute("INSERT INTO roy_parallel_checks VALUES(?,?,?,?,?,?,?,?,?)",
                   (n,5,mid,dispatch.epoch(db,n),"running","W-02",now,now,""))
        goals.log(db,n,"checks.start",5,detail="W-02")
        return n


def live(db,n,stop):
    r=db.execute("""SELECT p.epoch FROM roy_parallel_checks p JOIN goals g ON g.id=p.goal
        WHERE g.id=? AND p.state='running' AND ((g.state='paused' AND g.note LIKE 'Жду проверки Нолика%')
        OR (g.state='blocked' AND g.note LIKE 'Возврат · %'))""",(n,)).fetchone()
    return bool(not stop.is_set() and r and r[0]==dispatch.epoch(db,n)
        and peer_work.valid(db,peer_work.lookup(db,n)))


def scan():
    hits=[]
    absent=[]
    for name in PATHS + tuple(x for x in RETIRED if (ROOT/x).exists()):
        path=ROOT/name
        if not path.is_file():
            absent.append(name)
            continue
        for line,value in enumerate(path.read_text(encoding="utf-8-sig").splitlines(),1):
            if re.search(r"(?i)\bD:[\\/]",value):
                hits.append(f"{name}:{line}")
    return hits,absent


def checks(db,n,stop):
    w=peer_work.lookup(db,n)
    commit=plan_revision.git("rev-parse","HEAD").decode().strip()
    folder=plan_revision.inputs()/(w["ref"]+"-E-"+str(n))
    folder=folder.with_name(folder.name+"-"+str(time.time_ns()))
    folder.mkdir()
    guidance=ROOT/"skills/stream-evidence/SKILL.md"
    skill="stream-evidence" if guidance.is_file() and "провер" in guidance.read_text(encoding="utf8") else "не найден"
    results={}
    for code in LABELS:
        with dispatch.locked(db):
            if not live(db,n,stop):
                raise InterruptedError()
            now=int(time.time())
            db.execute("UPDATE roy_parallel_checks SET code=?,started=?, heartbeat=? WHERE goal=?",(code,now,now,n))
            goals.log(db,n,"checks.run",5,detail=code)
        if code=="W-02":
            package=(ROOT/"frontend/package.json").read_text(encoding="utf8")
            cmd=json.loads(package)["scripts"]["test"]
            if cmd!="node --test --test-concurrency=3 *.test.mjs":
                raise ValueError("Script changed")
            line=next(i for i,s in enumerate(package.splitlines(),1) if cmd in s)
            suites=len(list((ROOT/"frontend").glob("*.test.mjs")))
            path=folder/"node.log"
            with path.open("xb") as out:
                proc=subprocess.Popen([shutil.which("node"),"--test","--test-concurrency=3","*.test.mjs"],
                    cwd=ROOT/"frontend",stdout=out,stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                try:
                    while proc.poll() is None:
                        if not live(db,n,stop) or time.time()-now>240:
                            raise InterruptedError()
                        with dispatch.locked(db):
                            db.execute("UPDATE roy_parallel_checks SET heartbeat=? WHERE goal=?",(int(time.time()),n))
                        stop.wait(1)
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                        proc.wait(timeout=10)
            log=path.read_text(encoding="utf8",errors="replace")
            counts=dict(re.findall(r"(tests|pass|fail|skipped)\s+([0-9]+)",log))
            ok=proc.returncode==0 and counts.get("fail")=="0" and int(counts.get("pass",0))>0
            desc=f"frontend/package.json:{line}. {cmd}, файлов тестов {suites}, код {proc.returncode}, "+", ".join(f"{k} {v}" for k,v in counts.items())+"."
        elif code=="W-03":
            from . import dev_evidence
            ok,desc=dev_evidence.verify(ROOT)
            desc="README.md:25 · bash scripts/dev.sh · "+desc
        else:
            hits,missing=scan()
            ok=not hits and not missing
            desc=f"streamxr/roy/peer_checks.py:{scan.__code__.co_firstlineno} · scan() · Поиск абсолютных путей диска D в "+str(len(PATHS))+" обязательных файлах. Найдено "+str(len(hits))+". "+", ".join(hits[:20])
            if ok:
                desc+="Проверены "+", ".join(PATHS)+". "
            if not any((ROOT/x).exists() for x in RETIRED):
                desc+="knowledge_seed.factory.json отсутствует в дереве."
            if missing:
                desc+=". Отсутствуют "+", ".join(missing)
        results[code]=dict(ok=ok,details=desc,commit=commit)
        raw=json.dumps(results[code],ensure_ascii=False).encode()
        with (folder/(code+".json")).open("xb") as out:
            out.write(raw)
        with dispatch.locked(db):
            if not live(db,n,stop):
                raise InterruptedError()
            peer_lessons.record(db,w,code,raw)
            prior=db.execute("SELECT proof FROM roy_parallel_checks WHERE goal=?",(n,)).fetchone()[0]
            prev=json.loads(prior or "{}").get(code,{})
            if prev!=results[code] and not (code=="W-02" and prev.get("ok") and ok):
                peer_work.reply(db,w,f"{w['ref']}-E · {code} · "+("проверено" if ok else "не закрыто")+
                            f". {desc} HEAD {commit}, проверялось рабочее дерево. Навык {skill}. SHA-256 квитанции {peer_work.sha(raw)}.")
            goals.log(db,n,"checks.ok" if ok else "checks.fail",5,detail=code)
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='roy_check_evidence'").fetchone():
                db.execute("INSERT INTO roy_check_evidence VALUES(last_insert_rowid(),?,?)",
                           (n,json.dumps(results)))
    with dispatch.locked(db):
        if not live(db,n,stop):
            raise InterruptedError()
        db.execute("UPDATE roy_parallel_checks SET state='checked',proof=? WHERE goal=?",(json.dumps(results),n))


def run(path,stop):
    import sqlite3
    db=sqlite3.connect(path,timeout=5)
    db.row_factory=sqlite3.Row
    try:
        install(db)
        # One worker per service. Recover read-only checks after an orderly or abrupt shutdown.
        with dispatch.locked(db):
            for task in db.execute("SELECT * FROM roy_parallel_checks WHERE state IN ('running','queued','restarting')").fetchall():
                row=db.execute("SELECT * FROM goals WHERE id=?",(task["goal"],)).fetchone()
                if row and review_open(row) and task["epoch"]==dispatch.epoch(db,row["id"]):
                    db.execute("UPDATE roy_parallel_checks SET state='queued',heartbeat=? WHERE goal=?",(int(time.time()),task["goal"]))
        while not stop.is_set():
            n=None
            try:
                with dispatch.locked(db):
                    n=discover(db)
                with dispatch.locked(db):
                    peer_lessons.observe(db)
                if n:
                    checks(db,n,stop)
            except Exception as exc:
                db.rollback()
                if n:
                    with dispatch.locked(db):
                        db.execute("UPDATE roy_parallel_checks SET state=? WHERE goal=? AND state='running'",("restarting" if stop.is_set() else "interrupted",n))
                        goals.log(db,n,"checks.error",5,detail=type(exc).__name__)
            stop.wait(3)
    finally:
        db.close()


def waiting(db,r):
    if r["state"] not in ("paused","blocked") or not peer_work.lookup(db,r["id"]):
        return None
    item=db.execute("SELECT seq,stamp,verdict FROM roy_peer_reports WHERE goal=? ORDER BY seq DESC LIMIT 1",(r["id"],)).fetchone()
    if not item or item["verdict"]=="принят":
        return None
    note=db.execute("SELECT note FROM goals WHERE id=?",(r["id"],)).fetchone()[0] or ""
    if note.startswith("Вопрос Нолику не отправлен"):
        return dict(id=r["id"],stamp=item["stamp"],state="waiting",label=note,
                    detail="Для консультации начните сообщение с «Нолик,»")
    returned=item["verdict"]=="возврат"
    label=("Возврат Нолика · " if returned else "Жду проверки Нолика · ")+chr(64+item["seq"])
    stamp=item["stamp"]
    detail=""
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='roy_parallel_checks'").fetchone():
        task=db.execute("SELECT state,heartbeat,proof FROM roy_parallel_checks WHERE goal=?",(r["id"],)).fetchone()
        if task and task["state"]=="checked":
            details=json.loads(task["proof"])
            count=sum(1 for entry in details.values() if entry["ok"])
            label+=f" · E: {count}/{len(details)} пройдено"
            detail=" · ".join(k+(" ✓" if v["ok"] else " требует доработки") for k,v in details.items())
            stamp=max(stamp,task["heartbeat"])
        elif task and task["state"]=="queued":
            return dict(id=r["id"],stamp=task["heartbeat"],state="waiting",label="E · проверка в очереди",detail="")
        elif task and task["state"]=="interrupted":
            label+=" · E прерван"
    if not returned:
        from . import project_stream
        feedback=project_stream.latest_feedback(db,r["id"],item["stamp"])
        if feedback:
            mid,received=feedback
            stamp=max(stamp,received)
            label=f"Нолик ответил · №{mid} · "+chr(64+item["seq"])+" без решения"
            comments=peer_lessons.read(db,peer_work.lookup(db,r["id"]))
            source=next((x["message"] for x in comments if x["code"]==chr(64+item["seq"])),None)
            if source:
                label=f"Нолик · №{source} · замечания по "+chr(64+item["seq"])+" · возврат"
            if detail and "требует доработки" in detail:
                label+= f" · E: {count}/{len(details)} · на доработке"
            elif detail and details:
                label+= f" · E: {count}/{len(details)} пройдено"
    return dict(id=r["id"],stamp=stamp,state="blocked" if returned else "waiting",label=label,detail=detail)
