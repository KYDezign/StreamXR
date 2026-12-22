"""Private desktop projection. Display-only entries never become model prompts."""
import base64
import json
import re
import sqlite3
import time

from . import brain, core, dispatch, peer_work, peer_checks, rooms

_portraits = {}


def portrait(api,db):
    from . import escalation
    m=dict(db.execute("SELECT k,v FROM meta WHERE k IN ('owner','peer','peer_name','peer_group')"))
    if (m.get("peer_name","").casefold()!=escalation._PEER.casefold()
            or not rooms.allowed(db,int(m.get("peer_group") or 0))):
        return
    peer=int(m["peer"])
    photos=api._call("getUserProfilePhotos",{"user_id":peer,"limit":1}).get("photos",[])
    if not photos:
        return
    small=min(photos[0],key=lambda p:p["width"])
    if small["width"]>320 or small.get("file_size",0)>30000:
        return
    image=api.photo(small["file_id"])
    if image.startswith(b"\xff\xd8") and len(image)<=30000:
        _portraits[(int(m["owner"]),peer)]="data:image/jpeg;base64,"+base64.b64encode(image).decode()


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS roy_stream_bindings(
        goal INTEGER PRIMARY KEY,owner INTEGER,project TEXT,session TEXT,
        provider TEXT,model TEXT,effort TEXT,revision INTEGER,updated INTEGER)""")


def binding(db,n):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='roy_stream_bindings'").fetchone():
        return None
    r=db.execute("""SELECT b.provider,b.model,b.effort,b.revision FROM roy_stream_bindings b
       JOIN goals g ON g.id=b.goal AND g.owner=b.owner AND g.project=b.project
       WHERE b.goal=? AND b.owner=?""",(n,brain.owner(db))).fetchone()
    return dict(zip(("provider","model","effort","revision"),r)) if r else None


def desktop_state(db,route):
    """Resolve the current window selection locally on each invocation, including after inference."""
    if (type(route) is not dict or set(route)!={"project","session","client","model"}
            or any(type(v) is not str or not v or len(v)>256 for v in route.values())
            or not brain.owner(db)):
        raise ValueError()
    ui=core._heartbeat()
    if (ui["view"]!="workspace" or ui["projectId"]!=route["project"]
            or ui["session"]!=route["session"] or not route["session"].startswith(route["project"]+":")
            or ui.get("selectedChat")!={"client":route["client"],"model":route["model"]}):
        raise brain.Unavailable("Сменился проект, чат или модель. Проверьте выбор Роя.")
    provider={"Qwen Code":"qwen","Codex":"codex"}.get(route["client"])
    model=route["model"]
    options=brain.catalog().get(provider,{}).get("efforts_by_model",{}).get(model,[])
    if not provider or not options:
        raise brain.Unavailable("Модель недоступна Рою. Подмена отключена.")
    if rooms._exists(db,"roy_stream_bindings"):
        pin=db.execute("""SELECT goal FROM roy_stream_bindings WHERE owner=? AND project=? AND session=?
            ORDER BY goal DESC LIMIT 1""",(brain.owner(db),route["project"],route["session"])).fetchone()
        if pin:
            selected=binding(db,pin[0])
            if (not selected or selected["model"]!=model or selected["provider"]!=provider
                    or selected["effort"] not in options):
                raise brain.Unavailable("Выбор не совпадает с моделью поручения. Сверьте статус шага.")
            return selected
    effort=next((x for x in ("high","medium","low","xhigh") if x in options),options[0])
    return dict(provider=provider,model=model,effort=effort,revision=0)


def desktop_context(db,route):
    """Only verified status fields. No Telegram prose, paths, account IDs or instructions."""
    if not rooms._exists(db,"roy_peer_work"):
        return {}
    db.row_factory=sqlite3.Row
    for w in db.execute("SELECT * FROM roy_peer_work WHERE owner=? AND project=? ORDER BY goal DESC LIMIT 5",
                        (brain.owner(db),route["project"])):
        if not peer_work.valid(db,w):
            continue
        n=w["goal"]
        if rooms._exists(db,"roy_stream_bindings"):
            pin=db.execute("SELECT session FROM roy_stream_bindings WHERE goal=?",(n,)).fetchone()
            if pin and pin[0]!=route["session"]:
                continue
        row=db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
        info=dict(goal=n,state=row["state"],steps=[])
        for seq,state in db.execute("SELECT seq,state FROM steps WHERE goal=? ORDER BY seq LIMIT 8",(n,)):
            info["steps"].append(dict(step=chr(64+seq),internal=state))
        info["review"]=[dict(step=chr(64+seq),decision=v or "нет решения")
            for seq,v in db.execute("SELECT seq,verdict FROM roy_peer_reports WHERE goal=?",(n,))]
        if rooms._exists(db,"roy_parallel_checks"):
            check=db.execute("SELECT proof,state FROM roy_parallel_checks WHERE goal=? AND seq=5",(n,)).fetchone()
            if check and check[1]=="checked":
                info["E"]={k:("проверено" if val.get("ok") else "на доработке")
                           for k,val in json.loads(check[0]).items() if k in peer_checks.LABELS}
        data=conversation(db,w)
        from . import peer_lessons
        info["правила проверки"]=peer_lessons.RULES
        info["уроки проверки"]=peer_lessons.read(db,w)
        info["Нолик"]=sorted(k for k,v in data.items() if v[2]=="peer")[-5:]
        info["последние замечания"]=[]
        for mid in info["Нолик"]:
            body=data[mid][3]
            tags=[tag for tag in (*peer_checks.LABELS,"Makefile","scripts/dev.sh","README","plan.md","SHA-256")
                  if tag.casefold() in body.casefold()]
            if tags:
                info["последние замечания"].append(dict(message=mid,topics=tags))
        return info
    return {}


def require_scope(db,n):
    db.row_factory=sqlite3.Row
    w=peer_work.lookup(db,n)
    if not w or not peer_work.valid(db,w) or not binding(db,n):
        raise ValueError()
    ui=core._heartbeat()
    session=db.execute("SELECT session FROM roy_stream_bindings WHERE goal=?",(n,)).fetchone()
    if ui["projectId"]!=w["project"] or ui["session"]!=session[0]:
        raise ValueError()


def select(db,w,session,client,model):
    n=w["goal"]
    saved=db.execute("SELECT session FROM roy_stream_bindings WHERE goal=?",(n,)).fetchone()
    if saved and saved[0]!=session:
        return None
    provider={"Codex":"codex","Qwen Code":"qwen","default":"local"}.get(client,"unsupported")
    if provider=="local":
        model="auto"
    old=binding(db,n)
    effort="auto"
    if provider!="local":
        levels=brain.catalog().get(provider,{}).get("efforts_by_model",{}).get(model,[])
        current=brain.snapshot(db)
        effort=next((x for x in [current["effort"] if current["model"]==model else "", "high","medium","low","xhigh"] if x in levels),"")
        if not effort:
            provider,effort="unavailable",""
    values=(provider,model,effort)
    if old and tuple(old.values())[:3]==values:
        return old
    row=db.execute("SELECT state FROM goals WHERE id=?",(n,)).fetchone()
    if row[0] not in ("paused","blocked") or db.execute(
            "SELECT 1 FROM steps WHERE goal=? AND state IN ('sending','pending','unknown','verifying')",(n,)).fetchone():
        return {"provider":"busy"}
    rev=(old["revision"] if old else 0)+1
    db.execute("INSERT OR REPLACE INTO roy_stream_bindings VALUES(?,?,?,?,?,?,?,?,?)",
               (n,w["owner"],w["project"],session,*values,rev,int(time.time())))
    # Only re-pin this idle, owner-imported goal. Never touch the global or Telegram profile.
    db.execute("""UPDATE roy_goal_profiles SET provider=?,model=?,effort=?,revision=?
                  WHERE goal=? AND owner=? AND project=? AND private=1""",(*values,rev,n,w["owner"],w["project"]))
    return binding(db,n)


def conversation(db,w):
    """Project-scoped view of the authorized Telegram thread and its owner replies."""
    from . import room_history
    chat,topic,ref=w["chat"],w["topic"],w["ref"]
    floor=min(w["mid"],w["report_mid"])
    unique=topic and db.execute("SELECT count(*) FROM roy_peer_work WHERE chat=? AND topic=?",
                              (chat,topic)).fetchone()[0]==1
    sole=db.execute("SELECT count(*) FROM roy_peer_work WHERE chat=?",(chat,)).fetchone()[0]==1
    room=room_history._room(db,chat)
    data={}
    def add(mid,t,branch,author,body,parent=0):
        refs=re.findall(r"\bWORK-[A-Z0-9-]+",body.upper())
        if refs and not any(k==ref or k.startswith(ref+"-") for k in refs):
            return
        if not (branch==topic and unique or ref in body or parent in data or
                (sole and not branch and author=="owner" and re.search(r"(?i)\b(?:рой|нолик)\b|@RoyStreamXRBot",body))):
            return
        old=data.get(mid)
        data[mid]=(t or (old and old[0]) or 0,branch,author,body)
    for mid,t,branch,actor,body in db.execute("""SELECT mid,stamp,topic,actor,body FROM dialogue
        WHERE chat=? AND owner=? AND mid>=? AND (actor=owner OR (actor=? AND peer=1))
        ORDER BY mid DESC LIMIT 80""",(chat,w["owner"],floor,w["peer"])):
        add(mid,t,branch,"owner" if actor==w["owner"] else "peer",body)
    if room and room[3] and room[1]==w["nonce"]:
        stamp="l.stamp" if any(r[1]=="stamp" for r in db.execute("PRAGMA table_info(roy_room_lines)")) else "0"
        history=db.execute(f"""SELECT l.mid,{stamp},l.topic,l.author,l.body,r.parent FROM roy_room_lines l
             LEFT JOIN roy_room_refs r ON r.chat=l.chat AND r.topic=l.topic AND r.nonce=l.nonce AND r.mid=l.mid
             WHERE l.chat=? AND l.nonce=? AND l.mid>=? AND l.part=0 ORDER BY l.mid DESC LIMIT 160""",
             (chat,w["nonce"],floor)).fetchall()
        for mid,t,branch,who,body,parent in reversed(history):
            if who==room_history._alias(room,branch,w["owner"]):
                who="owner"
            if who in ("owner","peer","roy"):
                add(mid,t,branch,who,body,parent)
    return data


def latest_feedback(db,n,stamp):
    w=peer_work.lookup(db,n)
    if not w or not peer_work.valid(db,w):
        return None
    data=conversation(db,w)
    last=max((mid for mid,(t,_,who,_) in data.items() if who=="peer" and mid>max(w["mid"],w["report_mid"]) and t>=stamp),default=0)
    if last:
        mid=max(k for k in data if k>=last and data[k][2]=="peer")
        return mid,data[mid][0] or data[last][0]
    return None


def entries(db,w):
    from .bot import clean
    from . import project_progress
    n=w["goal"]
    ref=w["ref"]
    topic=w["topic"]
    rows=[]
    def add(key,t,author,source,text):
        if text:
            rows.append(dict(id=f"{n}-{key}",stamp=int(t),author=author,source=source,text=text))
    data=conversation(db,w)
    from . import peer_lessons
    learned=peer_lessons.read(db,w)
    if rooms._exists(db,"roy_review_turns"):
        turns=db.execute("""SELECT mid,kind,tool,source,ms FROM roy_review_turns
            WHERE goal=? AND plan=? ORDER BY mid DESC LIMIT 20""",(n,w["plan"])).fetchall()
        if turns:
            count=len(turns)
            models=sum(t[3]=="model" for t in turns)
            for mid,kind,tool,source,ms in turns:
                if mid in data:
                    add("route"+str(mid),data[mid][0],"roy","Разбор №"+str(mid),
                        f"{kind} · {tool} · {ms/1000:.1f} с · "+("модель" if source=="model" else "резервная обработка"))
            if turns[0][0] in data:
                add("stats"+str(turns[0][0]),data[turns[0][0]][0],"roy","Разбор замечаний",
                    f"Последние {count} · модель {models/count:.0%} · резерв {(count-models)/count:.0%}")
    anchor=0
    for mid,(stamp,branch,who,body) in sorted(data.items()):
        anchor=stamp or anchor
        source=f"Telegram · тема №{branch}" if branch else "Telegram · общий чат"
        if body:
            add("in"+str(mid),anchor,who,source+f" · сообщение №{mid}",clean(body,4000))
            if not stamp:
                rows[-1]["undated"]=True
    for lesson in learned:
        mid=lesson["message"]
        if mid in data:
            proof=lesson["localProof"]
            add("lesson"+str(mid)+lesson["code"],data[mid][0],"roy","Урок · Нолик №"+str(mid),
                lesson["code"]+" · "+lesson["method"]+(" Локальная проверка "+proof[:12] if proof else " Ожидает проверки."))
    for r in db.execute("""SELECT rowid,stamp,event,seq,detail,job FROM goal_log
             WHERE goal=? ORDER BY rowid DESC LIMIT 42""",(n,)):
        ev=r["event"]
        if ev in ("team.assigned","accepted.step","checks.start","peer.review"):
            continue
        event=project_progress._event(r)
        text=event["label"]
        if ev in ("peer.return","peer.accept") and str(r["detail"]).isdigit():
            mid=r["detail"]
            if not any(x["id"]==f"{n}-in{mid}" for x in rows):
                add("in"+mid,r["stamp"],"peer",f"Telegram · №{mid}",
                    ("Возврат на доработку" if ev=="peer.return" else "Принято")+f" · шаг {r['seq']}")
            continue
        if ev=="team.inputs":
            info=json.loads(r["detail"])
            text="Исследование · проверено зависимостей "+str(info["dependencies"])+" · "+info["role"]
        elif ev=="team.lessons":
            text="Разбор уроков · "+("есть рекомендации" if json.loads(r["detail"])["available"] else "подходящих уроков нет")
        elif ev=="peer.items":
            info=json.loads(r["detail"])
            text="Замечания Нолика из Telegram №"+str(info["mid"])+" · "+", ".join(info["codes"])
        elif ev=="peer.evidence":
            info=json.loads(r["detail"])
            text="Telegram подтвердил отправку №"+str(info["mid"])+" · SHA-256 "+info["sha"]
        elif ev=="peer.package":
            info=json.loads(r["detail"])
            text="Передал Нолику план, контрольные суммы и вывод проверки · сообщение №"+str(info["mid"])
        elif ev in ("checks.ok","checks.fail"):
            check=(db.execute("SELECT proof FROM roy_check_evidence WHERE goal=? AND log_id=?",
                              (n,r["rowid"])).fetchone() if rooms._exists(db,"roy_check_evidence") else None)
            if not check:
                check=db.execute("SELECT proof FROM roy_parallel_checks WHERE goal=?",(n,)).fetchone()
            proof=json.loads(check[0] or "{}").get(r["detail"],{}) if check else {}
            text=r["detail"]+" · "+("Проверено" if ev=="checks.ok" else "Требуется доработка")+"\n"+clean(proof.get("details",""),1200)
        elif ev=="checks.run":
            text=peer_checks.LABELS.get(r["detail"],text)
        elif ev.startswith("review."):
            text="Проверка · "+text
        elif ev=="received" and r["job"]:
            text+=" · "+r["job"][:12]
        add("log"+str(r["rowid"]),r["stamp"],"roy",f"СТРИМ · цель №{n}",text)
    created=db.execute("SELECT created FROM goals WHERE id=?",(n,)).fetchone()[0]
    for mid,t,parent in db.execute("""SELECT message_id,stamp,parent FROM roy_delivery_receipts
         WHERE chat=? AND topic=? AND owner=? AND parent IN (?,?) AND stamp>=? AND status='sent'
         ORDER BY id DESC LIMIT 12""",(w["chat"],topic,w["owner"],w["mid"],w["report_mid"],created)):
        if mid in data:
            continue
        add("sent"+str(mid),t,"roy",f"Telegram · №{mid}","Ответ доставлен Нолику · в ответ на №"+str(parent))
    out=[]
    size=0
    for row in sorted(reversed(rows),key=lambda a:a["stamp"],reverse=True):
        size+=len(json.dumps(row,ensure_ascii=False).encode())
        if size>70000:
            break
        out.append(row)
    return list(reversed(out))


def stream(db,req):
    project,session=req["project"],req["session"]
    if not (isinstance(project,str) and project and isinstance(session,str)
            and session.startswith(project+":") and len(session)<=256
            and all(isinstance(req.get(k),str) and len(req[k])<128 for k in ("channel","model"))):
        raise ValueError()
    answer=dict(project=project,session=session,now=int(time.time()),rows=[])
    try:
        ui=core._heartbeat()
    except core.CoreError:
        raise brain.Unavailable("Нет связи с окном СТРИМа.") from None
    if (ui["projectId"]!=project or ui["session"]!=session or ui["view"]!="workspace"
            or ui.get("selectedChat")!={"client":req["channel"],"model":req["model"]}):
        raise brain.Unavailable("Сверяю выбор текущего чата.")
    db.row_factory=sqlite3.Row
    from . import control
    who,stamp=control._receiver_sync
    answer["polled"]=stamp if who and str(who)==str(brain.owner(db)) else 0
    from . import direct_review
    direct=direct_review.feed(db,project,session)
    readonly=req.get("inspect") is True or req["channel"]=="roy"
    from contextlib import nullcontext
    with (nullcontext() if readonly else dispatch.locked(db)):
        if not readonly:
            install(db)
        for w in (db.execute("""SELECT * FROM roy_peer_work WHERE owner=? AND project=?
                           ORDER BY goal DESC LIMIT 5""",(brain.owner(db),project)) if rooms._exists(db,"roy_peer_work") else []):
            if not peer_work.valid(db,w):
                continue
            if readonly:
                if rooms._exists(db,"roy_stream_bindings"):
                    pin=db.execute("SELECT session FROM roy_stream_bindings WHERE goal=?",(w["goal"],)).fetchone()
                    if pin and pin[0]!=session:
                        continue
                chosen={"provider":"read"}
            else:
                chosen=select(db,w,session,req["channel"],req["model"])
            if not chosen:
                continue
            if chosen["provider"]=="busy":
                answer["warning"]="Выполняется ранее закреплённый шаг. Выбор изменится после остановки."
            elif chosen["provider"]=="unavailable":
                answer["warning"]="Модель недоступна Рою. Автозамена отключена."
            elif not readonly:
                answer["model"]=brain.label(chosen)
            answer["goal"]=w["goal"]
            if req.get("inspect") is True:
                data=conversation(db,w)
                mids=[mid for mid,(_,_,author,_) in data.items() if author=="peer"]
                receipt=db.execute("SELECT MAX(mid) FROM roy_peer_reports WHERE goal=?",(w["goal"],)).fetchone()
                if receipt and receipt[0]:
                    mids.append(receipt[0])
                if mids:
                    answer["latest"]=dict(mid=max(mids),id=f"{w['goal']}-in{max(mids)}")
            else:
                answer["avatar"]=_portraits.get((w["owner"],w["peer"]))
                answer["rows"]=entries(db,w)
            goal=db.execute("SELECT * FROM goals WHERE id=?",(w["goal"],)).fetchone()
            answer["work"]=peer_checks.status(db,w["goal"]) or peer_checks.waiting(db,goal)
            if not answer["work"] and goal["state"]=="active":
                from . import project_progress
                state=project_progress._goal(db,goal,False)
                live=state["lease"]>answer["now"] and state["started"]>0
                answer["work"]=dict(id=w["goal"],state="running" if live else "waiting",
                    label=state["stageLabel"],started=state["started"],until=state["lease"],stamp=state["updated"])
            break
    if direct:
        if req.get("inspect") is True:
            for item in direct:
                if item["author"]=="peer":
                    mid=int(item["id"].split("-")[-1])
                    if mid>answer.get("latest",{}).get("mid",0):
                        answer["latest"]=dict(id=item["id"],mid=mid)
                        answer.setdefault("goal","—")
        else:
            answer["avatar"]=_portraits.get((brain.owner(db),target[3])) if (target:=direct_review.target(db,project)) else None
            merged=sorted(answer["rows"]+direct,key=lambda x:x["stamp"])
            size=0
            answer["rows"]=[]
            for item in reversed(merged):
                size+=len(json.dumps(item,ensure_ascii=False).encode())
                if size>70000:
                    break
                answer["rows"].append(item)
            answer["rows"].reverse()
    return answer
