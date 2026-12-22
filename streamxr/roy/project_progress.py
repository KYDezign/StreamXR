"""Read-only local project journal. No inference, filesystem probing, or message bodies."""
import json
import re
import sqlite3
import time

from . import brain, goals, knowledge_graph, responsibility, scene_order, scene_plan, scene_team, scene_worker
from .bot import SECRET


_EVENTS = {
    "peer.package":"Пакет передан Нолику","peer.return":"Возврат Нолика","peer.review":"На проверке у Нолика",
    "peer.accept":"Нолик подтвердил шаг","peer.packet.error":"Пакет не доставлен",
    "checks.queued":"Проверка в очереди","checks.start":"Запущена независимая проверка","checks.run":"Выполняю проверку",
    "checks.ok":"Проверка пройдена","checks.fail":"Нужны исправления","checks.error":"Проверка прервана",
    "accepted":"Цель зарегистрирована", "planned":"План составлен",
    "team.assigned":"Назначен исполнитель", "dispatch":"Передача шага",
    "accepted.step":"Шаг передан", "received":"Получена квитанция",
    "editor.progress":"Редактор сообщил о продвижении", "review.pass":"Шаг проверен",
    "review.retry":"Шаг возвращён на доработку", "review.blocked":"Шаг заблокирован",
    "final.pass":"Итог проверен", "final.rework":"Назначена доработка",
    "wait":"Ожидание повтора", "permission.revoked":"Доступ отозван",
    "receipt.lost":"Квитанция не получена", "dispatch.unknown":"Передача не подтверждена",
    "scene.assigned":"Задание на сцену принято", "scene.feedback":"Получены замечания",
    "scene.feedback.pending":"Ожидается сверка замечаний",
    "scene.workshop.decision":"Получено решение по учебной версии",
    "research.pages":"Проверены источники", "research.reference":"Добавлен источник",
    **goals.LABELS,
}
_REASONS = {"sources":"источники", "angles":"ракурсы", "geometry":"геометрия",
            "support":"опоры", "structure":"стыки и конструкции", "isolated":"связность",
            "map":"вид сверху", "evidence":"материалы проверки"}
_STEPS = {"pending":"Ожидание квитанции", "ready":"В очереди", "sending":"Передача",
          "unknown":"Исход неизвестен", "lost":"Нет квитанции", "verifying":"Проверка"}


# The previous stage can end in a retry. The event proves the transition, not
# that a model was accepted or even that an output file was produced.
_SCENE_LABELS = {
    "teach":"Проверка навыка", "briefing":"План сборки", "fabricate":"Разработка модуля",
    "integrate":"Сборка в Blender", "assess":"Сопоставление с источниками",
    "lesson":"Разбор результата", "store":"Проверка комплекта",
    "formulate":"Подбор запросов", "references":"Поиск источников",
    "footage":"Разбор видео", "match":"Сверка ракурсов", "expand_views":"Поиск других ракурсов",
    "clip_lookup":"Поиск кадров по объектам",
}
_TRANSITIONS = {
    ("integrate","integrate"):"Выбраны совместимые модули сцены",
    ("integrate","assess"):"Сборка передана на проверку",
    ("integrate","fabricate"):"Модуль возвращён после сборки",
    ("integrate","store"):"Сборка остановлена до проверки",
    ("assess","fabricate"):"Рецензент вернул модуль",
    ("assess","integrate"):"Запрошена сборка следующего вида",
    ("assess","lesson"):"Рецензия передана на разбор",
    ("fabricate","fabricate"):"Назначена следующая попытка разработки",
    ("fabricate","integrate"):"Код модулей передан на сборку",
    ("fabricate","store"):"Разработка приостановлена до проверки",
    ("briefing","fabricate"):"Составлены задания для модулей",
    ("briefing","formulate"):"Запрошены дополнительные источники",
    ("lesson","store"):"Подготовлен отчёт для проверки",
    ("store","workshop_done"):"Учебная проверка завершена",
}


def _event(row):
    key, label, detail = row["event"], "Событие цели", ""
    match = re.fullmatch(r"scene\.(\w+)\.(ok|start|error)", key)
    if match:
        stage, status = match.groups()
        label = _SCENE_LABELS.get(stage,scene_worker.TITLES.get(stage,"Этап сцены"))
        if status == "ok":
            following = row["detail"]
            label = _TRANSITIONS.get((stage,following),label)
            if following in ("pilot_review","workshop_review"):
                label = "Пауза до решения по проверке"
            elif (stage,following) in (("assess","fabricate"),("integrate","fabricate")):
                status = "return"
        if status == "error":
            # Never forward a free-form exception, model output or a path.
            issue = row["detail"] or ""
            if not SECRET.search(issue):
                if re.fullmatch(r"MCP [a-z_]{1,24}(?: · [\wА-Яа-яёЁ ,]{1,65})?", issue):
                    detail = issue
                elif issue.startswith(("строка", "формат строки", "габариты", "выход за", "слишком мало")):
                    detail = "Ошибка формата или размеров геометрии"
                elif re.fullmatch(r"[a-zA-Z]+Error \w+ \d+(?: \w+)?", issue):
                    detail = issue.split()[0]
    else:
        stage = key if key in _EVENTS else "event"
        label = _EVENTS.get(key, label)
        if key.startswith("checks.") and row["detail"] in ("W-02","W-03","W-05"):
            detail=row["detail"]
        if row["seq"]:
            label = f'Шаг {row["seq"]} · {label}'
        status = ("return" if key=="peer.return" else "start" if key in ("checks.queued","checks.start","checks.run","peer.review") else "error" if key in {"checks.fail","checks.error","peer.packet.error","blocked","unconfirmed","wait","permission.revoked","receipt.lost",
                                     "dispatch.unknown","review.retry","review.blocked","final.rework"}
                  else "start" if key in {"dispatch","accepted.step","active"} else "ok")
    return dict(id=row["rowid"],stamp=row["stamp"],stage=stage,label=label,status=status,detail=detail)


def _profile(view, profile):
    for key in ("provider","model","effort"):
        name = profile[key]
        if not re.fullmatch(r"[\w.:/-]{1,90}", name) or SECRET.search(name):
            raise ValueError()
        view[key] = name


_WORKSHOP_PROBLEMS = {
    "Нет связанного изображения и публикации", "По повторному поиску нет новых ракурсов",
    "Нет подтверждённой пары ракурсов и сверки по карте", "Нужны дополнительные виды и сверка сверху",
    "Код требует проверки после четырёх попыток", "Повторена геометрия другого объекта. Требуется новый разбор.",
    "Три проекции повторяют другой объект. Требуется новый разбор.", "Требуется доработка",
}


def _built(b, jobs):
    """Запись Blender после повторного открытия. Рецензия появляется на следующем шаге."""
    geometry, views, hashes = b.get("geometry",{}), b.get("views",{}), b.get("hashes",{})
    return (knowledge_graph._digest(b.get("sha256")) and geometry.get("blend")==b["sha256"]
            and knowledge_graph._digest(geometry.get("inputs")) and bool(hashes)
            and hashes.keys()==geometry.get("modules",{}).keys() and hashes.keys() <= jobs.keys()
            and set(views)=={"top","front","right","iso"}
            and all(knowledge_graph._digest(h) for h in (*hashes.values(),*views.values())))


def _workshop_draft(d, attempt, view):
    from . import workshop_feedback
    jobs, code = d["jobs"], d["code"]
    valid = sum(knowledge_graph._digest(code.get(k,{}).get("hash")) for k in jobs)
    view.update(modulesTotal=len(jobs),modules=valid)
    builds = [b for b in d.get("builds",[]) if _built(b,jobs)]
    reviewed = [b for b in builds if b.get("review",{}).get("module","").strip() in {"NONE",*b["hashes"]}]
    latest = {b["phase"]:b for b in reviewed}
    revisions = d.get("revisions",0)
    details = [f"Проверка кода {valid}/{len(jobs)}",f"сборок {len(builds)}",
               f"рецензий {len(reviewed)}",f"доработок {revisions:d}"]
    if d.get("attempts"):
        details.append(f'неудачных попыток {len(d["attempts"])}')
    if attempt:
        details.append(f"ошибок шага {attempt:d}")
    if d.get("redesign"):
        batch = d["redesign"]
        total = len(d["configurations"][0]["modules"])
        remaining = len(batch["todo"])
        details[0] = f"Переработано {total-remaining}/{total}"
        view.update(modulesTotal=total,modules=total-remaining)
    key = d.get("next")
    pending = ""
    if key in jobs and re.fullmatch(r"m\d\d",key):
        details.insert(0,"Модуль "+key)
        if d.get("repair") or d.get("diagnostic") or key in code:
            pending = "исправить "+key
    # Не передаём исходный код, замечания рецензента или произвольные сообщения об ошибках.
    diagnostic = d.get("diagnostic","").split(". строка ",1)[0]
    if diagnostic in workshop_feedback._DIAGNOSTICS or diagnostic=="изменение не затронуло геометрию":
        details.append(diagnostic)
    view["module"] = " · ".join(details)
    for b in reversed(latest.values()):
        module = b["review"]["module"].strip()
        if not pending and (b.get("unresolved") or module!="NONE"):
            pending = "исправить "+module if re.fullmatch(r"m\d\d",module) else "Требуется доработка"
    return builds,pending


def _reported(report, builds):
    """В старых отчётах указан последний запуск, в новых — все фазы."""
    if "phases" not in report:
        return bool(builds) and builds[-1]["sha256"]==report.get("sha256")
    latest = {b["phase"]:b["sha256"] for b in builds}
    phases = {p["phase"]:p.get("sha256") for p in report["phases"]}
    return 0 in latest and latest[0]==report.get("sha256") and phases==latest


def verified_lessons(w):
    from . import workshop_feedback
    return list(dict.fromkeys(
        workshop_feedback._LESSONS[p["signal"]] for p in w.get("verified_lessons",[])
        if p.get("signal") in workshop_feedback._LESSONS and p.get("before")!=p.get("after")
        and all(knowledge_graph._digest(p.get(k)) for k in ("before","after","inputs","blend","scope","mesh"))))


def _workshop(data, ident, stage, view, db=None):
    """Один объект может иметь несколько сборок, рецензий и квитанций."""
    from . import preview, workshop_history
    w = data["workshop"]
    entries = preview.versions(w,ident)
    view["previews"] = [meta for meta,_ in entries]
    view["workshopLessons"] = verified_lessons(w)
    assembled, records = set(), []
    for r in w["reports"]:
        subject, receipt = r["id"], r.get("receipt_sha256")
        if not knowledge_graph._digest(receipt):
            records.append(dict(id=subject))
            continue
        if knowledge_graph._digest(r.get("sha256")):
            assembled.add(subject)
        vote = w.get("decisions",{}).get(receipt,{})
        action = vote.get("decision","") if vote.get("subject")==subject else ""
        problem = r.get("problem")
        reason = problem if problem in _WORKSHOP_PROBLEMS else ""
        decision = ""
        if action=="research":
            reason = "нужны новые материалы"
        elif action in ("replan","redesign"):
            reason = "переработать основную сцену"
        elif re.fullmatch(r"m\d\d",action):
            reason = "исправить "+action
        elif action=="accept" and vote.get("visual_study") and (
                w.get("accepted_receipt")==receipt or w.get("accepted",{}).get(subject)==receipt):
            reason = ""
            # The owner's vote has its own verification step before the worker advances.
            if w.get("accepted",{}).get(subject)==receipt and knowledge_graph._digest(r.get("sha256")):
                decision = "accepted"
        elif problem=="Требуется проверка сходства" and not r.get("incomplete") and r.get("needs_review",True):
            decision = "review"
        records.append(dict(id=subject,sha256=r.get("sha256"),receipt_sha256=receipt,
                            decision="return" if reason else decision,reason=reason))
    d = w.get("draft") or {}
    builds = []
    if not ident or d.get("id")!=ident:
        d = {}
    if d:
        builds,reason = _workshop_draft(d,data.get("attempt",0),view)
        if w.get("preview_archive",{}).get("id")==ident:
            view["module"] = "Новая компоновка · "+view["module"]
        if builds:
            assembled.add(ident)
        # Возврат по квитанции действует до следующего отчёта, включая повторную сборку.
        if reason:
            records.append(dict(id=ident,decision="return",reason=reason))
        elif records and records[-1]["id"]==ident and records[-1].get("decision")=="review":
            report = w["reports"][-1]
            if (stage!="store" or not _reported(report,builds)
                    or w.get("pilot_wait",report["receipt_sha256"])!=report["receipt_sha256"]):
                records[-1]["decision"] = ""
    archive = w.get("preview_archive",{})
    archived = len(archive["items"]) if ident and archive.get("id")==ident else 0
    workshop_history.details(db,view,d,entries,builds,archived)
    graph = knowledge_graph.summarize(dict(catalog=data["catalog"],finished=records))
    view["accepted"] = sum(r.get("decision")=="accepted" for r in graph["current"])
    graph["definitions"]["accepted"] = "Объекты, по которым решение владельца подтверждено повторной проверкой."
    graph["definitions"]["buildCount"] = "Сохранённые сборки этого объекта, включая архив. Разные ракурсы одной сборки считаются один раз."
    # Отчёт о нехватке материалов может вернуть объект ещё до первой сборки.
    if entries:
        assembled.add(ident)
    metrics = graph["evidence"]["metrics"]
    studies = sorted(assembled.intersection(metrics["catalog"]["objects"]))
    graph["counts"]["studies"] = len(studies)
    metrics["studies"].update(objects=studies,value=len(studies))
    graph["definitions"]["studies"] = "Объекты хотя бы с одной сборкой Blender. Версии одного объекта считаются один раз."
    return graph


def _catalog(data,graph,labels,ident,state):
    """The same unique IDs drive the total and the visible rows."""
    metrics = graph["evidence"]["metrics"]
    keys = set(metrics["catalog"]["objects"])
    status = {k:"Есть сборка" for k in metrics["studies"]["objects"]} if data.get("workshop") else {}
    if ident and state=="active":
        status[ident] = "Текущий объект"
    status.update({k:"К приёмке" for k in metrics["review"]["objects"]})
    status.update({k:"На доработке" for k in metrics["returned"]["objects"]})
    status.update({r["id"]:"Принято" for r in graph["current"]
                   if data.get("workshop") and r.get("decision")=="accepted"})
    return [dict(name=labels.get(k,"Объект без названия"),status=status.get(k,"Без оценки"))
            for k in (z["id"] for z in data.get("catalog",[])) if k in keys]


def _scene(row, job, logs, view, db=None, can_write=False):
    cfg = json.loads(job["config"])
    if cfg["project"] != row["project"] or scene_order.binding(row,job["config"]) != job["binding"]:
        raise ValueError()
    _profile(view,scene_plan.selection(cfg))
    data = json.loads(job["state_json"])
    stage = job["stage"]
    if row["state"] == "active":
        view.update(stage=stage,stageLabel=_SCENE_LABELS.get(stage,scene_worker.TITLES.get(stage,"Этап сцены")),
                    role=scene_worker.ROLES.get(stage,""),
                    responsibility=responsibility.stage(stage)["responsibility"] if stage in scene_worker.ROLES else "")
        # A short post-commit lease for writing the index is not the next step.
        last = next((r for r in logs if job["token"] and r["job"] == job["token"]),None)
        if last and last["event"] == "scene."+stage+".start" and job["lease"]:
            view.update(started=last["stamp"],lease=job["lease"])
    catalog = data.get("catalog",[])
    team = data.get("team") or {}
    labels = {z["id"]:z["label"] for z in catalog if scene_worker.atlas.label_ok(z["label"])}
    cursor = data.get("cursor",-1)
    ident = None
    if 0 <= cursor < len(catalog) and stage in {
            "gather","draft","angles","assess","store","formulate","expand_views","references",
            "footage","match","teach","briefing","fabricate","integrate","lesson"}:
        ident = catalog[cursor]["id"]
        view["object"] = labels.get(ident,"")
        if team and not data.get("workshop"):
            view["modulesTotal"] = len(scene_team.SLOTS)
            studio = (data.get("part") or {}).get("studio",{})
            if studio.get("object") == ident:
                view["modules"] = len(set(studio["modules"]) & scene_team.SLOTS.keys())
                if stage == "fabricate":
                    view["module"] = scene_team.SLOTS.get(studio.get("next"),"")
    if data.get("workshop"):
        graph = _workshop(data,ident,stage,view,db)
        if (can_write and row["state"]=="paused" and stage=="store" and job["token"] is None
                and job["lease"]==0 and ident in graph["evidence"]["metrics"]["catalog"]["objects"]):
            from .workshop_review import choices_for
            decision = choices_for(data)
            if decision and decision["subject"]==ident:
                view["decision"] = decision
    else:
        graph = knowledge_graph.summarize(data)
    returned = graph["returned"]
    view.update(**graph["counts"], definitions=graph["definitions"])
    if catalog:
        view["catalogItems"] = _catalog(data,graph,labels,ident,row["state"])
    lesson = knowledge_graph.lesson(data,labels)
    if lesson:
        view["lesson"] = lesson
    if returned:
        rec = returned[-1]
        reasons = ([rec["reason"]] if data.get("workshop") else
                   [_REASONS[k] for k in rec.get("issues",[]) if k in _REASONS])
        if (data.get("workshop") and row["state"]=="paused" and stage=="store"
                and rec["id"]==ident and data["workshop"]["reports"]):
            last = data["workshop"]["reports"][-1]
            problem = last.get("problem")
            if (last.get("id")==ident and knowledge_graph._digest(last.get("receipt_sha256"))
                    and last.get("receipt_sha256")==data["workshop"].get("pilot_wait")
                    and problem in _WORKSHOP_PROBLEMS and problem not in reasons and problem!="Требуется доработка"):
                reasons.append(problem)
        view.update(returnedObject=labels.get(rec["id"],""),returnReasons=reasons)


def _ordinary(db,row,view):
    n = row["id"]
    profile = db.execute("""SELECT provider,model,effort,private FROM roy_goal_profiles
                           WHERE goal=? AND project=? AND owner=?""",(n,row["project"],row["owner"])).fetchone()
    if profile:
        if profile["private"] and not brain.local_only(row["body"]):
            _profile(view,profile)
        else:
            view.update(provider="local",model="auto",effort="auto")
    if row["state"]!="active":
        return
    phase = row["phase"]
    view.update(stage=phase,stageLabel=goals.PHASE.get(phase,"Этап цели"))
    if phase!="steps":
        return
    step = db.execute("""SELECT seq,state,sent,attempts,role FROM steps WHERE goal=? AND state!='pass'
                         ORDER BY state='ready',seq LIMIT 1""",(n,)).fetchone()
    if not step:
        return
    view.update(stageLabel=f'Шаг {step["seq"]} · '+_STEPS.get(step["state"],"Выполнение"))
    try:
        owner = responsibility.for_profile(step["role"])
    except ValueError:
        owner = ""
    if owner:
        view.update(role=step["role"],responsibility=owner)
    if step["state"] in ("pending","sending"):
        op = db.execute("""SELECT phase,lease_until FROM roy_operations
                           WHERE project=? AND goal=? AND seq=? AND attempt=? ORDER BY serial DESC LIMIT 1""",
                        (row["project"],n,step["seq"],step["attempts"])).fetchone()
        if op and op["phase"] in ("preparing","publishing","pending") and step["sent"]:
            view.update(lease=op["lease_until"],started=step["sent"])


def _goal(db,row,has_scenes,can_write=False):
    n = row["id"]
    logs = db.execute("""SELECT rowid,stamp,seq,event,job,detail FROM goal_log
                         WHERE goal=? ORDER BY rowid DESC LIMIT 12""",(n,)).fetchall()
    view = dict(id=n,state=row["state"],stage=row["state"],stageLabel=goals.LABELS[row["state"]],
                object="",model="",effort="",provider="",role="",module="",returnReasons=[],returnedObject="",
                catalog=0,studies=0,review=0,returned=0,modules=0,modulesTotal=0,started=0,
                updated=logs[0]["stamp"] if logs else row["created"],lease=0,
                due=(row["due"] or 0) if row["state"]=="active" else 0,events=[_event(r) for r in logs])
    job = scene_worker.entry(db,n) if has_scenes else None
    if job:
        _scene(row,job,logs,view,db,can_write)
        if view.get("workshopLessons"):
            from . import lesson_audit
            view["lessonHistory"] = lesson_audit.details(db,view,job,can_write)
    else:
        _ordinary(db,row,view)
        from . import peer_work
        w=peer_work.lookup(db,n)
        if w:
            current=db.execute("SELECT seq,task FROM steps WHERE goal=? AND state!='pass' ORDER BY seq LIMIT 1",(n,)).fetchone()
            waiting=db.execute("SELECT seq FROM roy_peer_reports WHERE goal=? AND verdict IS NULL",(n,)).fetchone()
            view["object"]=w["ref"]+" · "+("Жду проверки Нолика · "+chr(64+waiting[0]) if waiting and row["state"]=="paused" else current[1][:95] if current else "Итог")
            from . import peer_checks
            signal=peer_checks.status(db,n) or peer_checks.waiting(db,row)
            if signal:
                view.update(workLabel=signal["label"],object=w["ref"]+" · "+signal["label"],model="",provider="",effort="")
                if signal["state"]=="running":
                    view.update(state="active",stage="steps",stageLabel=signal["label"],started=signal["started"],lease=signal["until"],role="coder")
            if current and current[0]==1:
                view.update(model="",provider="",effort="",stageLabel="A · Сверка ревизии и правка плана")
    return view


def _fit(reply):
    """Keep live card and counters intact if five long revision histories fill the channel."""
    from .brain_service import _LIMIT
    def trim(goal, key, limit):
        items = goal.get(key,())
        if len(items)>limit:
            omitted = goal.setdefault("omitted",{})
            omitted[key] = omitted.get(key,0)+len(items)-limit
            goal[key] = items[:limit]
    goals = reply["goals"]
    for limit in (12,4,1):
        if len(json.dumps(reply,ensure_ascii=False).encode())<=_LIMIT:
            return reply
        for g in goals[1:]:
            for key in ("previews","history","failures","catalogItems"):
                trim(g,key,limit)
    if goals and len(json.dumps(reply,ensure_ascii=False).encode())>_LIMIT:
        for g in goals[1:]:
            trim(g,"lessonHistory",0)
        trim(goals[0],"catalogItems",100)
    return reply


def snapshot(db,project):
    """Read one consistent SQLite snapshot including the current owner's permissions."""
    if type(project) is not str or not re.fullmatch(r"[\w.-]{1,128}",project):
        raise ValueError()
    factory, own = db.row_factory, not db.in_transaction
    try:
        db.row_factory = sqlite3.Row
        if own:
            db.execute("BEGIN")
        owner = brain.owner(db)
        rights = db.execute("SELECT v FROM meta WHERE k='rights'").fetchone()
        access = json.loads(rights[0]).get(project) if rights else None
        if not owner or access not in ("read","submit"):
            raise brain.Unavailable("У Роя нет доступа к этому проекту.")
        rows = db.execute("""SELECT id,owner,project,title,body,state,phase,due,created FROM goals
                             WHERE owner=? AND project=? ORDER BY state!='active',
                             state IN ('done','stopped'),id DESC LIMIT 5""",(owner,project)).fetchall()
        scenes = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='roy_scene_jobs'").fetchone()
        return _fit(dict(project=project,now=int(time.time()),goals=[_goal(db,r,scenes,access=="submit") for r in rows]))
    except (AttributeError,IndexError,TypeError,KeyError,ValueError,RecursionError):
        raise brain.Unavailable("Не удалось подтвердить журнал этого проекта.") from None
    finally:
        db.row_factory = factory
        if own and db.in_transaction:
            db.rollback()
