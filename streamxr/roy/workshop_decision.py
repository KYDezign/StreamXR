"""Local reviewer action on a single paused receipt. Never exposed as an MCP tool."""
import json
import re
import time
import unicodedata

from . import attention, brain, dispatch, goals, scene_atlas as atlas, scene_order as order
from . import scene_plan as plan, scene_visual as vision, web_reader, workshop, workshop_evidence, workshop_order


_EVENT = "scene.workshop.decision"
_MODULE = re.compile(r"m(?:0[1-9]|1[0-2])")
_PRIVATE = re.compile(
    r"(?i)\b(?:https?|www|ftp|file|mailto|телефон\w*|адрес\w*|контакт\w*|паспорт\w*|"
    r"фио|почт\w*|имейл\w*|email|инн|снилс|координат\w*|широт\w*|долгот\w*|"
    r"полномочи\w*|прав[аоу]|доступ\w*|разрешени\w*|владел\w*|роль|роли|"
    r"авторизац\w*|выдай|разреши\w*|смени\w*|переключ\w*|провайдер\w*|"
    r"permissions?|grant|owner|roles?|provider|change model|switch|mcp|codex|qwen\w*|xhigh)\b"
    r"|\w\.[а-яёa-z]|(?:\d[ ().-]*){7}|\d+[.,]\d{4,}")
_PERSON = re.compile(r"\b[А-ЯЁA-Z][а-яёa-z]{2,} +[А-ЯЁA-Z][а-яёa-z]{2,}\b")


def _observation(comment, decision):
    """Same public-only restrictions for a new search and a targeted code revision."""
    if type(comment) is not str or len(comment)>480:
        raise ValueError("short public observation required")
    text = unicodedata.normalize("NFKC",comment).strip()
    if not text and decision=="accept":
        return ""
    if (not re.fullmatch(r"""[a-zA-Zа-яА-ЯёЁ0-9 ,.!?()«»'"…–—-]+""",text)
            or not re.search("[a-zA-Zа-яА-ЯёЁ]",text)
            or not attention._safe(text,480) or web_reader._INJECTION.search(text)
            or _PRIVATE.search(text) or _PERSON.search(text)):
        raise ValueError("only public visual observations are allowed")
    return text


def _scope(db,n,project,subject,receipt):
    """SQL-only fence. Never keep a writer lock across reading the scene files."""
    if plan._active.get() is not None or brain._active.get() is not None:
        raise PermissionError("local reviewer required")
    owner = brain.owner(db)

    def paused(goal):
        row = db.execute("SELECT * FROM goals WHERE id=?",(goal,)).fetchone()
        job = db.execute("SELECT * FROM roy_scene_jobs WHERE goal=?",(goal,)).fetchone()
        if (not owner or not row or not job or row["owner"]!=owner or row["project"]!=project
                or not goals.allowed(db,row) or row["state"]!="paused"
                or job["token"] is not None or job["lease"]!=0
                or order.binding(row,job["config"])!=job["binding"]):
            raise PermissionError("paused owner order required")
        cfg = json.loads(job["config"])
        if cfg["project"]!=project or cfg["title"]!=row["title"]:
            raise PermissionError("wrong project")
        return job,cfg

    job,cfg = paused(n)
    spec = cfg.get("workshop") or {}
    profile = brain.snapshot(db)
    if (job["stage"]!="store" or spec.get("version")!=workshop_order.VERSION
            or not vision.enabled(cfg) or (cfg.get("model_profile") and cfg["model_profile"]!=profile)):
        raise PermissionError("wrong workshop or profile")
    parent,base = paused(spec["parent"])
    if (parent["binding"]!=spec["binding"] or base.get("workshop") or base["root"]!=cfg["root"]
            or base["title"]!=cfg["title"] or not workshop_order.inherited_profile(cfg,plan.selection(base))):
        raise PermissionError("wrong parent")
    data = json.loads(job["state_json"])
    w = data["workshop"]
    report = w["reports"][-1]
    d = w.get("draft")
    if (w["history"]!=spec["pins"]["history"] or atlas.current(data)["id"]!=subject
            or report["id"]!=subject or report.get("needs_review") is not True
            or report.get("receipt_sha256")!=receipt or w.get("pilot_wait")!=receipt
            or receipt in w.get("decisions",{}) or w.get("accepted_receipt")
            or (d and (d.get("id")!=subject or d.get("object")!=atlas.current(data)
                       or not workshop_order.inherited_profile(cfg,d.get("profile"))))
            or db.execute("SELECT 1 FROM goal_log WHERE goal=? AND event=? AND detail=?",
                          (n,_EVENT,receipt)).fetchone()):
        raise ValueError("stale or already decided receipt")
    fence = (owner,job["binding"],job["state_json"],dispatch.epoch(db,n),
             parent["binding"],dispatch.epoch(db,spec["parent"]),profile)
    return fence,cfg,data


def _sufficient(cfg,data):
    w,p = data["workshop"],data["part"]
    d = w["draft"]
    latest = {b["phase"]:b for b in d["builds"]}
    if (not latest or d.get("repair") or d.get("next") or d.get("diagnostic")
            or any(b.get("unresolved") or b["review"]["module"].strip()!="NONE" for b in latest.values())
            or not vision.map_observed(p["visual"]["map"])):
        return False
    records = p["photos"]+p["video"]["frames"]
    # Local clip bindings include the selected profile. Supply it only for the
    # deterministic provenance check, with an explicit ban on inference.
    def deny_inference():
        raise PermissionError("review cannot call a model")
    token = plan._active.set((plan.selection(cfg),deny_inference))
    try:
        evidence = workshop_evidence.evidence(p,cfg=cfg,data=data)
    finally:
        plan._active.reset(token)
    refs = {r["id"]:r["sha256"] for r in records if r["id"] in evidence}
    if (not evidence or len(refs)!=len(evidence) or d["evidence"]!=evidence or d["refs"]!=refs
            or d["observations"]!=vision.findings(p) or len({r["id"] for r in records})!=len(records)
            or set(d["jobs"])!=set(d["code"]) or not d["jobs"]
            or any(not j["refs"] or not set(j["refs"])<=refs.keys() for j in d["jobs"].values())):
        return False
    views = {k:p["visual"]["classification"][k].get("view") for k in refs}
    if not any(a=="top" and b in vision.ANGLES-{"top"} and refs[i]!=refs[j]
               for i,a in views.items() for j,b in views.items()):
        return False
    folder = atlas.part_path(cfg,data)
    for r in records:
        if r["id"] in refs:
            vision.checked(folder,r["filename"],r["sha256"])
    return True


def _apply(cfg,data,receipt,decision,text,verified):
    w = data["workshop"]
    if decision=="accept":
        if not verified or not _sufficient(cfg,data):
            raise ValueError("insufficient evidence or open corrections")
        w["accepted_receipt"] = receipt
        return "store","Визуальная учебная проверка пройдена. Точное совпадение не подтверждено."
    if decision=="replan":
        from . import preview
        if not verified or not w.get("draft") or not text:
            raise ValueError("reviewed plans only")
        preview.archive(w,w["draft"])
        w.pop("draft")
        data["review_guidance"] = text
        return "briefing","Разобрать заново весь объект по исходным видам."
    if decision=="research":
        p = data.pop("part")
        w["research_previous"] = sorted(set(w.get("research_previous",[])) |
            {r["sha256"] for r in p["photos"]+p["video"]["frames"]})
        if verified:
            # If a scene already exists, new images must close the coverage gap
            # before commissioning another set of modules.
            w["research_views"] = True
        from . import preview
        if w.get("draft"):
            preview.archive(w,w["draft"])
        w.pop("draft",None)
        w.pop("retry_research",None)
        data.update(again=True,review_guidance=text)
        return "formulate","Нужны новые материалы для проверки объекта."
    d = w.get("draft") or {}
    if decision=="redesign":
        if not verified or not d.get("configurations") or d.get("redesign"):
            raise ValueError("verified completed assembly required")
        keys = list(d["configurations"][0]["modules"])
        if not keys or len(set(keys))!=len(keys) or any(k not in d["code"] or k not in d["jobs"] for k in keys):
            raise ValueError("incomplete assembly")
        d.update(current=0,revisions=0,next=keys[0],repair=text,
                 redesign=dict(todo=keys,comment=text,receipt=receipt,start=len(d.get("attempts",[]))))
        return "fabricate","Основная сцена возвращена на переработку всех узлов."
    if (decision not in d.get("jobs",{}) or (not verified and d.get("next")!=decision)):
        raise ValueError("unknown or unavailable module")
    if d.get("configurations"):
        phases = [i for i,g in enumerate(d["configurations"]) if decision in g["modules"]]
        if not phases:
            raise ValueError("module outside assembly")
        if d["current"] not in phases:
            d["current"] = phases[0]
    # A new reviewer order opens a fresh retry budget. Preserve prior attempts
    # and builds in the sealed receipt, including the first failed diagnosis.
    d["revisions"] = 0
    if sum(a["module"]==decision for a in d["attempts"])>=4:
        d["attempts"] = [a for a in d["attempts"] if a["module"]!=decision]
    if not workshop._revise(d,decision,text):
        raise ValueError("module revision unavailable")
    return "fabricate","Модуль возвращён на доработку и повторную проверку."


def decide(db,n,project,subject,receipt_sha256,decision,comment):
    """Review exactly one receipt. Return the next worker stage, never call a model."""
    if db.in_transaction:
        raise RuntimeError("review requires a separate transaction")
    if (type(n) is not int or n<1 or type(project) is not str or not project
            or type(subject) is not str or not re.fullmatch(r"part_[0-9]{3,5}",subject)
            or type(receipt_sha256) is not str or not re.fullmatch("[0-9a-f]{64}",receipt_sha256)
            or type(decision) is not str or (decision not in ("accept","research","redesign","replan") and not _MODULE.fullmatch(decision))):
        raise ValueError("invalid review request")
    text = _observation(comment,decision)
    args = (db,n,project,subject,receipt_sha256)
    fence,cfg,data = _scope(*args)
    verified = workshop.verify_review(cfg,data)
    stage,note = _apply(cfg,data,receipt_sha256,decision,text,verified)
    w = data["workshop"]
    w.pop("pilot_wait")
    w.setdefault("decisions",{})[receipt_sha256] = dict(subject=subject,decision=decision,
        comment=text,owner=fence[0],at=int(time.time()),visual_study=decision=="accept",verified_identity=False)
    data.pop("correction",None)
    data["attempt"] = 0
    raw = json.dumps(data,ensure_ascii=False,allow_nan=False)
    if db.in_transaction:
        raise RuntimeError("unexpected transaction during review")
    with dispatch.locked(db):
        current,_,_ = _scope(*args)
        if current!=fence:
            raise PermissionError("order changed during review")
        db.execute("UPDATE roy_scene_jobs SET state_json=?,stage=? WHERE goal=?",(raw,stage,n))
        db.execute("UPDATE goals SET state='active',note=?,due=0,failures=0 WHERE id=?",(note,n))
        goals.log(db,n,_EVENT,detail=receipt_sha256)
    return stage
