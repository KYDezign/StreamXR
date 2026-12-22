"""Local owner hand-off. A workshop is bound to an existing authorised scene, never chat input."""
from hashlib import sha256
import json
from pathlib import Path
import re
import time
import uuid

from . import dispatch, goals, scene_atlas as atlas, scene_order as order, scene_plan as plan
from . import scene_visual as vision

VERSION = "workshop-v1"


def _parent(db, n, project):
    row = db.execute("SELECT * FROM goals WHERE id=?", (n,)).fetchone()
    job = db.execute("SELECT * FROM roy_scene_jobs WHERE goal=?", (n,)).fetchone()
    if (not row or not job or row["project"] != project or row["state"] != "paused"
            or job["lease"] or not goals.allowed(db, row)
            or order.binding(row, job["config"]) != job["binding"]):
        raise PermissionError("paused owner project required")
    cfg = json.loads(job["config"])
    if (cfg.get("workshop") or not vision.enabled(cfg) or cfg["project"] != project
            or row["title"] != cfg["title"] or (cfg.get("model_profile")
            and cfg["model_profile"] != order.brain.snapshot(db))):
        raise PermissionError("different order")
    atlas.work(cfg)
    return row, job, cfg, json.loads(job["state_json"])



def inherited_profile(cfg, profile):
    """Match the current profile or the origin of this one local effort change."""
    selected = plan.selection(cfg)
    if selected == profile:
        return True
    return (cfg.get("workshop_effort")=="high" and cfg.get("public_qwen_xhigh") is True
            and profile==dict(selected,effort="xhigh"))


def reduce_effort(db,n,project,expected_binding):
    """Local only. Lower one paused public workshop. Keep global chat, parent and old records intact."""
    from . import brain, qwen_mcp
    if db.in_transaction or plan._active.get() is not None or brain._active.get() is not None:
        raise PermissionError("local handover only")
    catalog = qwen_mcp.probe()
    if not catalog["available"] or "high" not in catalog["efforts_by_model"].get("qwen4-max",()):
        raise ValueError("high unavailable")
    with dispatch.locked(db):
        row=db.execute("SELECT * FROM goals WHERE id=? AND project=?",(n,project)).fetchone()
        job=db.execute("SELECT * FROM roy_scene_jobs WHERE goal=?",(n,)).fetchone()
        if (not row or not job or row["owner"]!=brain.owner(db) or not goals.allowed(db,row)
                or row["state"]!="paused" or job["lease"] or job["token"] or dispatch.outstanding(db,n)
                or job["binding"]!=expected_binding or order.binding(row,job["config"])!=expected_binding):
            raise PermissionError("expected an idle owner workshop")
        cfg=json.loads(job["config"])
        spec=cfg.get("workshop") or {}
        old=plan.selection(cfg)
        if (spec.get("version")!=VERSION or cfg.get("public_qwen_xhigh") is not True
                or cfg.get("model_profile") or cfg.get("selected_mcp") or cfg.get("workshop_effort")
                or cfg["project"]!=project or cfg["title"]!=row["title"] or not vision.enabled(cfg)
                or old!=dict(provider="qwen",model="qwen4-max",effort="xhigh")):
            raise PermissionError("not a public Qwen workshop")
        _,parent,base,_=_parent(db,spec["parent"],project)
        if (parent["binding"]!=spec["binding"] or parent["token"] or base["root"]!=cfg["root"]
                or base["title"]!=cfg["title"] or plan.selection(base)!=old):
            raise PermissionError("changed parent")
        data=json.loads(job["state_json"])
        w=data["workshop"]
        draft=w.get("draft")
        if (w["history"]!=spec["pins"]["history"] or w.get("effort_change")
                or (draft and (draft["profile"]!=old or draft["object"]!=atlas.current(data)))
                or any(r["source"].startswith("C") for r in data.get("part",{}).get("video",{}).get("frames",[]))):
            raise PermissionError("incompatible evidence")
        cfg["workshop_effort"]="high"
        new=plan.selection(cfg)
        if new!=dict(old,effort="high"):
            raise ValueError("incompatible selection")
        raw=json.dumps(cfg,ensure_ascii=False)
        w["effort_change"]=dict(previous=old,current=new,at=int(time.time()),stage=job["stage"],
            subject=atlas.current(data)["id"],previous_binding=expected_binding)
        dispatch.fence(db,n)
        db.execute("UPDATE roy_scene_jobs SET config=?,binding=?,state_json=? WHERE goal=?",
                   (raw,order.binding(row,raw),json.dumps(data,ensure_ascii=False),n))
        goals.log(db,n,"scene.workshop.effort",detail="qwen4-max xhigh -> high")
        return new


def _study(cfg, state, item):
    record = next((r for r in state["finished"] if r["id"] == item["id"]), None)
    if not record or not record.get("receipt_sha256") or record.get("visual_method") != vision.VERSION:
        return None
    if not re.fullmatch(re.escape(item["id"]) + r"(?:_v\d{1,5})?", record["folder"]):
        raise ValueError("receipt location")
    base = order.safe(atlas.work(cfg)/record["folder"])
    path = vision.checked(base, "review.json", record["receipt_sha256"])
    if path.stat().st_size > 600000:
        raise ValueError("review size")
    raw = path.read_bytes()
    doc = json.loads(raw)
    if (sha256(raw).hexdigest() != record["receipt_sha256"] or doc["object"] != item
            or doc["studio"]["profile"] != plan.selection(cfg)
            or doc["hashes"]["result.blend"] != record["sha256"]
            or doc["visual"]["method"] != vision.VERSION):
        raise ValueError("unbound source material")
    # Only use the evidence chain. A prior design, prompt or .blend is never a starting layout.
    part = {k:doc[k] for k in ("visual","photos","video","sources","queries")}
    part["origin"] = record["receipt_sha256"]
    part["token"] = uuid.uuid4().hex
    target = atlas.run.folder(cfg, part["token"])
    target.mkdir()
    for r in part["photos"] + part["video"]["frames"]:
        name = r["filename"]
        if not re.fullmatch(r"photo-[a-f0-9]{24}\.(jpg|webp|png)", name):
            raise ValueError("unknown asset")
        f = vision.checked(base, name, r["sha256"])
        if f.stat().st_size > 20000000:
            raise ValueError("image size")
        buf = f.read_bytes()
        if sha256(buf).hexdigest() != r["sha256"]:
            raise ValueError("changed image")
        with (target/name).open("xb") as dest:
            dest.write(buf)
    return part


def assign(db, parent, project, start, pins):
    """CLI/local owner action. Fork the method and keep the original checkpoint immutable."""
    from . import workshop_lessons
    if (set(pins) != {"manifest","blender"} or not all(re.fullmatch("[a-f0-9]{64}", s)
            for s in pins.values()) or not re.fullmatch(r"part_\d{3,5}", start)):
        raise ValueError("local pins")
    row, job, cfg, state = _parent(db,parent,project)
    lessons = workshop_lessons.learn(Path(cfg["root"]),pins)
    pins = dict(pins,history=lessons["history"])
    spec = dict(version=VERSION,parent=parent,binding=job["binding"],pins=pins,start=start)
    catalog = list(state["catalog"])
    if (len({z["id"] for z in catalog}) != len(catalog)
            or any(not re.fullmatch(r"part_\d{3,5}",z["id"]) for z in catalog)):
        raise ValueError("duplicate identity")
    catalog.sort(key=lambda z:z["id"] != start)
    if not catalog or catalog[0]["id"] != start:
        raise ValueError("unknown object")
    def existing():
        for r in db.execute("""SELECT j.goal,j.config,g.state FROM roy_scene_jobs j JOIN goals g ON
                            g.id=j.goal WHERE g.project=? AND g.owner=?""",(project,row["owner"])):
            prior = json.loads(r[1]).get("workshop")
            if prior == spec:
                return r[0]
            if prior and prior["parent"] == parent and r[2] not in ("stopped","done"):
                raise ValueError("workshop occupied")
    duplicate = existing()
    if duplicate:
        return duplicate
    data = {k:state[k] for k in ("sources","clips","clip_index","clip_owners","synonyms","map") if k in state}
    data.update(catalog=catalog,cursor=0,finished=[],held=[],gaps=[],deduplicated=True,
                workshop=dict(reports=[],lessons=lessons["lessons"],history=lessons["history"]))
    part = _study(cfg,state,catalog[0])
    if part:
        data["part"] = part
    ident = uuid.uuid4().hex
    cfg = dict(cfg,id=ident,directory="Мастерская Роя "+ident[:10],workshop=spec)
    out = atlas.initialize(cfg)
    atlas.run.dump(out/"Опыт.json",lessons)
    from . import workshop, workshop_code
    text = (workshop.GUIDE+"\n## Уроки исходных ревизий\n\n"+
            "\n".join("- "+s for s in lessons["lessons"])+"\n\n## Инструменты разработчика\n\n"+
            workshop_code.API_GUIDE+"\n")
    with (out/"SKILL.md").open("x",encoding="utf8") as file:
        file.write(text)
    raw = json.dumps(cfg,ensure_ascii=False,sort_keys=True)
    with dispatch.locked(db):
        latest = _parent(db,parent,project)[1]
        if latest["binding"] != job["binding"] or latest["state_json"] != job["state_json"] or existing():
            raise PermissionError("changed order")
        n = db.execute("INSERT INTO goals(owner,project,title,body,created) VALUES(?,?,?,?,?)",
            (row["owner"],project,row["title"],"Мастерская Роя · индивидуальная разработка и проверка каждого объекта",int(time.time()))).lastrowid
        child = db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
        db.execute("INSERT INTO roy_scene_jobs(goal,config,binding,stage,state_json) VALUES(?,?,?,'teach',?)",
                   (n,raw,order.binding(child,raw),json.dumps(data,ensure_ascii=False)))
        goals.log(db,n,"scene.assigned",detail=VERSION)
        return n
