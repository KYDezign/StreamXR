"""Independent checks on saved studies. Review feedback never modifies an in-flight job."""
import json
import re
import time

from . import dispatch, goals, scene_order as order, scene_plan, scene_run, scene_visual

VIEWS = ("overview", "top", "left", "right", "front", "back")
REASONS = {
    "sources": "Не подтверждена привязка фото. Проверь описание снимка или сопоставь разные публикации, ракурсы и карту.",
    "angles": "Нужны разные ракурсы одного объекта и вид сверху. Не считай повторные кадры разными видами.",
    "geometry": "Проверка ракурсов обнаружила неисправленную геометрию. Сверь новую версию с замечанием.",
    "isolated": "Ряды выглядят разрозненными. По изображениям уточни масштаб, силуэт, опоры и связность объёмов.",
    "structure": "Проверь опоры, стыки и пересечения между узлами по списку замечаний.",
    "support": "На боковом виде край пролёта остался без опоры. Проверь торцы и опоры на торцевом виде.",
    "map": "Уточни сопоставление вида сверху с обзором, отдели видимое от гипотез.",
    "evidence": "Проверка источников или контрольных кадров не пройдена.",
}


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS roy_scene_feedback(
        goal INTEGER NOT NULL, binding TEXT NOT NULL, epoch INTEGER NOT NULL,
        part TEXT NOT NULL, folder TEXT NOT NULL, digest TEXT NOT NULL, issue TEXT NOT NULL,
        stamp INTEGER NOT NULL, PRIMARY KEY(goal,binding,epoch,part,folder,digest,issue))""")


def request(db, n, project, epoch, folder, digest, issue):
    """Owner maintenance tool. Never accepts free text, paths or model instructions."""
    if issue not in REASONS or not re.fullmatch(r"part_\d{3,5}(?:_v\d{1,5})?",folder):
        raise ValueError("review")
    with dispatch.locked(db):
        row = db.execute("SELECT * FROM goals WHERE id=? AND project=?", (n,project)).fetchone()
        job = db.execute("SELECT * FROM roy_scene_jobs WHERE goal=?", (n,)).fetchone()
        if (not row or not job or row["state"]!="active" or row["owner"]!=order.brain.owner(db)
                or not goals.allowed(db,row) or dispatch.epoch(db,n)!=epoch
                or order.binding(row,job["config"])!=job["binding"]):
            raise PermissionError("order")
        cfg = json.loads(job["config"])
        if cfg["project"]!=project or not scene_visual.enabled(cfg):
            raise PermissionError("profile")
        state=json.loads(job["state_json"])
        record, = (r for r in state["finished"] if r.get("folder")==folder)
        if state.get("team") and record.get("method")!=state["team"]["version"]:
            raise ValueError("superseded method")
        if record["sha256"]!=digest or not re.fullmatch("[a-f0-9]{64}",digest):
            raise ValueError("changed result")
        install(db)
        changed = db.execute("INSERT OR IGNORE INTO roy_scene_feedback VALUES(?,?,?,?,?,?,?,?)",
                     (n,job["binding"],epoch,record["id"],folder,digest,issue,int(time.time()))).rowcount
        if changed:
            goals.log(db,n,"scene.feedback",detail=folder+" "+issue)
        return bool(changed)


def _file(root,name,digest):
    f = order.safe(root/name)
    if f.parent!=root or f.stat().st_nlink!=1 or order.sha(f)!=digest:
        raise ValueError("changed artifact")


def corroboration(doc):
    """Suggest manual review without a caption only for corroborating publications.

    This is not an assertion of identity. The two photographs must occur on
    different fetched pages about this object, in different views, and be
    confirmed again during the second inspection of the render.
    """
    from urllib.parse import urlsplit
    from . import scene_photo_index as idx
    if not doc["object"].get("label"):
        return []
    visual=doc["visual"]
    if not scene_visual.map_observed(visual["map"]):
        return []
    part=doc["object"]
    sources={s["id"]:s for s in doc["sources"] if s["kind"]=="page" and s["id"] in doc["refs"]}
    noted=doc["inspections"][-1].get("corroborated","")
    if not isinstance(noted,str) or not re.fullmatch(r"P\d+(?: +P\d+)+",noted.strip()):
        return []
    photos=[]
    for r in doc["photos"]:
        key=r["id"]
        c=visual["classification"][key]
        s=sources.get(r["source"])
        if (key not in noted.split() or not s or r.get("provenance")!="page"
                or c["kind"]!="candidate" or c["view"] not in scene_visual.ANGLES
                or not c.get("why","").strip() or not idx.score(part,s.get("title",""))
                or not idx.score(part,s.get("excerpt",""))):
            continue
        try:
            url=urlsplit(s["url"])
            host=(url.hostname or "").rstrip(".").lower().split(".")
        except (KeyError,ValueError):
            continue
        if url.scheme!="https" or len(host)<2 or not re.fullmatch("[a-f0-9]{64}",s.get("sha256","")):
            continue
        # Treat sibling hosts, syndicated copies and identical shots as one source.
        domain=".".join(host[-2:])
        for prior,view,origin,article in photos:
            if (origin!=domain and article!=s["sha256"] and prior["sha256"]!=r["sha256"]
                    and view!=c["view"] and "top" in (view,c["view"])):
                return [prior["id"],key]
        photos.append((r,c["view"],domain,s["sha256"]))
    return []


def inspect(root, record, model):
    """Re-open files independently. A passing check only qualifies the study for visual review."""
    review = order.safe(root/"review.json")
    if review.stat().st_nlink!=1 or review.stat().st_size>500000:
        raise ValueError("review")
    doc = json.loads(review.read_text("utf8"))
    hashes = doc["hashes"]
    if (doc["object"]["id"]!=record["id"] or hashes["result.blend"]!=record["sha256"]
            or doc.get("route")!="roy_infer" or any(doc.get(k)!=v for k,v in model.items())
            or doc.get("visual_method")!=scene_visual.VERSION
            or set(hashes)!={"scene.json","observed.json","result.blend",*(v+".png" for v in VIEWS)}):
        raise ValueError("wrong receipt")
    for name,digest in hashes.items():
        _file(root,name,digest)
    scene=json.loads((root/"scene.json").read_text("utf8"))
    if [p["id"] for p in scene["parts"]]!=[record["id"]]:
        raise ValueError("object mismatch")
    scene_run.observed(root,scene,False)
    visual=doc["visual"]
    review=doc["inspections"][-1]
    if (review["render"]!=record["sha256"] or any(review[k]!=doc["review"][k] for k in ("review","redo","gaps"))
            or not visual["sheets"] or not review["sheets"]):
        raise ValueError("different inspection")
    evidence=doc["photos"]+doc["video"]["frames"]
    for row in evidence:
        if not re.fullmatch(r"photo-[a-f0-9]{24}\.(?:jpg|webp|png)",row["filename"]):
            raise ValueError("invalid evidence")
        _file(root,row["filename"],row["sha256"])
    ids={r["id"] for r in evidence}
    if len(ids)!=len(evidence) or set(visual["classification"])!=ids:
        raise ValueError("unclassified source")
    for phase in (visual,review):
        labels={label for sheet in phase["sheets"] if sheet["checked"] is True for label in sheet["labels"]}
        required=ids | {"M1","site top"}
        if phase is review:
            required.update("new "+v for v in VIEWS)
        if not required<=labels:
            raise ValueError("unverified sheet")
    reasons=[]
    if "studio" in doc or record.get("method"):
        from . import scene_team
        reasons.extend(scene_team.verify(doc,record,scene,model))
    linked={s["id"] for s in doc["sources"] if s["kind"] in ("page","reference") and s["id"] in doc["refs"]}
    candidates={k:v["view"] for k,v in visual["classification"].items() if v["kind"]=="candidate"}
    if not any(r["id"] in candidates and r["id"] in doc["matches"] and r["caption"].strip()
               and r["source"] in linked for r in doc["photos"]) and not corroboration(doc):
        reasons.append("sources")
    views=set(candidates.values()) & scene_visual.ANGLES
    if ("top" not in views or len(views)<2 or
            len({r["sha256"] for r in evidence if candidates.get(r["id"]) in views})<2):
        reasons.append("angles")
    if not scene_visual.map_observed(visual["map"]):
        reasons.append("map")
    if doc["review"]["redo"].strip()!="NONE":
        reasons.append("geometry")
    return reasons


def eligible(cfg,root,rec):
    """Admit only the exact materials reviewed in this revision."""
    if not scene_visual.enabled(cfg):
        return not rec.get("rejected")
    if (rec.get("rejected") or rec.get("decision")!="review"
            or rec.get("visual_method")!=scene_visual.VERSION
            or not rec.get("receipt_sha256")):
        return False
    _file(root,"review.json",rec["receipt_sha256"])
    return not inspect(root,rec,scene_plan.selection(cfg))


def evaluate(cfg,data, extra=()):
    from . import scene_atlas
    changed=False
    for rec in data["finished"]:
        if data.get("team") and rec.get("method")!=data["team"]["version"]:
            continue
        if rec.get("visual_method")!=scene_visual.VERSION:
            continue
        folder=rec["folder"]
        if not re.fullmatch(r"part_\d{3,5}(?:_v\d{1,5})?",folder):
            raise ValueError("revision")
        issues=[r["issue"] for r in extra if r["part"]==rec["id"] and r["folder"]==folder
                and r["digest"]==rec["sha256"] and r["issue"] in REASONS]
        if rec.get("receipt_sha256") and "decision" in rec and set(issues)<=set(rec.get("feedback",())):
            continue
        root=order.safe(scene_atlas.work(cfg)/folder)
        receipt=order.sha(order.safe(root/"review.json"))
        if rec.get("receipt_sha256",receipt)!=receipt:
            raise ValueError("changed review")
        reasons=inspect(root,rec,scene_plan.selection(cfg))
        _file(root,"review.json",receipt)
        manual=bool(set(issues)-set(rec.get("feedback",())))
        rec.update(receipt_sha256=receipt,feedback=sorted(set(rec.get("feedback",()))|set(issues)))
        reasons=list(dict.fromkeys(reasons+rec["feedback"]))
        rec.update(decision="return" if reasons else "review",issues=reasons)
        if not reasons:
            corroborated=corroboration(json.loads((root/"review.json").read_text("utf8")))
            if corroborated:
                rec["cross_check"]=corroborated
        changed=True
        if reasons:
            rec["rejected"]="evidence" if "sources" in reasons or "angles" in reasons else "shape"
            batch=data.setdefault("review_returns",{})
            # Each changed diagnosis earns another pass. A new review can always reopen it.
            key=rec["id"]
            signatures=data.setdefault("review_reasons",{}).setdefault(key,[])
            signature=",".join(sorted(reasons))
            enqueue=manual or (signature not in signatures and len(signatures)<2)
            waiting=data.setdefault("rework",{})
            if manual and data.get("revision",{}).get("id")==key:
                # The incoming order already covers this exact folder and will see these issues.
                waiting.pop(key,None)
                continue
            if enqueue:
                if signature not in signatures:
                    signatures.append(signature)
                batch[key]=folder
                waiting[key]=rec["rejected"]
                data["unresolved"]=[x for x in data.get("unresolved",[]) if x["id"]!=key]
            elif key not in waiting and not any(x["id"]==key for x in data.get("unresolved",[])):
                data.setdefault("unresolved",[]).append(dict(id=key,stage="review",issue=signature,folder=folder))
    return changed


def apply(db,n,binding,epoch,cfg,data):
    if not scene_visual.enabled(cfg) or not data.get("finished"):
        return False
    extra=db.execute("""SELECT * FROM roy_scene_feedback WHERE goal=? AND binding=? AND epoch=?
                        ORDER BY stamp, rowid""",(n,binding,epoch)).fetchall()
    return evaluate(cfg,data,extra)


def follow_up(db,n,binding,epoch,previous,data):
    """Last transaction of store. Catch feedback arriving after the work order or file rename."""
    ident=previous.get("revision",{}).get("id")
    if not ident:
        return False
    old=next(r for r in previous["finished"] if r["id"]==ident)
    if old.get("method")!=data["team"]["version"]:
        return False
    extra={r[0] for r in db.execute("""SELECT issue FROM roy_scene_feedback
        WHERE goal=? AND binding=? AND epoch=? AND part=? AND folder=? AND digest=?""",
        (n,binding,epoch,ident,old["folder"],old["sha256"])) if r[0] in REASONS}
    extra.difference_update(old.get("feedback",()))
    if not extra:
        return False
    current=next(r for r in data["finished"] if r["id"]==ident)
    current.update(rejected="shape",decision="return",
                   previous_feedback=dict(folder=old["folder"],issues=sorted(extra)))
    data.setdefault("rework",{})[ident]="shape"
    return True


def guidance(data,ident):
    rec=next((x for x in data.get("finished",[]) if x["id"]==ident), {})
    codes=rec.get("issues",[])+rec.get("previous_feedback",{}).get("issues",[])
    return [REASONS[code] for code in dict.fromkeys(codes) if code in REASONS]
