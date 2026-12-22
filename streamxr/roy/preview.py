"""Owner-only projections. The window can request a version, never a pathname."""
import base64
import hashlib
import io
import json
import re
import sqlite3

from . import brain, knowledge_graph, scene_atlas, scene_order, scene_visual, workshop_blender

ANGLES = {"top", "iso", "front", "right"}
BEAUTY_SIZE = (1536, 960)


def _label(value, phase):
    if isinstance(value,str) and scene_atlas.label_ok(value):
        return value.strip()
    return "Основная сцена" if phase==0 else f"Этап {phase+1}"


def _drawings(draft):
    """Keep the original phase name with its views, independently of any later draft."""
    from .project_progress import _built
    configs = draft.get("configurations",[])
    for b in draft.get("builds",[]):
        if not _built(b,draft["jobs"]):
            continue
        item = {k:b[k] for k in ("run","phase","sha256") if k in b}
        item.update(views=dict(b["views"]),review={"module":b.get("review",{}).get("module","")},
                    unresolved=bool(b.get("unresolved")))
        if knowledge_graph._digest(b.get("beauty")):
            item["beauty"] = b["beauty"].lower()
        phase = b.get("phase",0)
        if (type(phase) is int and isinstance(configs,list) and 0<=phase<len(configs)
                and isinstance(configs[phase],dict)):
            item["label"] = _label(configs[phase].get("label"),phase)
        yield item


def archive(w, draft):
    # Keep only verified drawing references while a new search replaces the draft.
    rows = w.get("preview_archive", {})
    old = rows["items"] if rows.get("id") == draft["id"] else []
    w["preview_archive"] = dict(id=draft["id"],items=(old+list(_drawings(draft)))[-24:])


def versions(w, ident):
    if not ident:
        return []
    cache = w.get("preview_archive", {})
    items = list(cache["items"]) if cache.get("id")==ident else []
    archived = len(items)
    d = w.get("draft") or {}
    if d.get("id")==ident:
        items.extend(_drawings(d))
    result = []
    for i, b in enumerate(items, 1):
        phase = b.get("phase",0)
        if (type(phase) is not int or phase < 0 or not re.fullmatch("run-[a-f0-9]{32}", b.get("run",""))
                or set(b.get("views",{})) != ANGLES):
            continue
        key = [ident,phase,b["run"],b["sha256"],b["views"]]
        has_beauty = knowledge_graph._digest(b.get("beauty"))
        if has_beauty:
            # Do not change any revision already issued for the four original views.
            key.append(b["beauty"].lower())
        revision = hashlib.sha256(json.dumps(key,sort_keys=True).encode()).hexdigest()
        review = b.get("review",{}).get("module","").strip()
        meta = dict(version=i,phase=phase,revision=revision,archived=i<=archived,
                    label=_label(b.get("label"),phase),hasBeauty=has_beauty,
                    reviewed=bool(review),rework=bool(b.get("unresolved") or review and review!="NONE"))
        result.append((meta,b))
    return result[::-1][:32]


def _encode(cfg, build, view):
    from PIL import Image
    folder = scene_order.safe(scene_atlas.work(cfg)/build["run"])
    if view=="beauty":
        digest, size, limit = build["beauty"].lower(), BEAUTY_SIZE, 8*1024*1024
    else:
        digest = build["views"][view]
        size, limit = (workshop_blender.WIDTH,workshop_blender.HEIGHT), 4*1024*1024
    path = scene_visual.checked(folder,view+".png",digest)
    with path.open("rb") as f:
        raw = f.read(limit+1)
    if len(raw)>limit or hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError()
    with Image.open(io.BytesIO(raw),formats=["PNG"]) as im:
        if im.size!=size:
            raise ValueError()
        pic = im.convert("RGB")
        for width, quality in ((size[0],88),(1024,74),(768,70),(512,55)):
            dest = io.BytesIO()
            pic.thumbnail((width,width))
            pic.save(dest,"JPEG",quality=quality)
            if dest.tell()<95000:
                return "data:image/jpeg;base64,"+base64.b64encode(dest.getvalue()).decode("ascii")
    raise ValueError()


def read(db, req):
    from . import project_progress
    keys = {"version","goal","project","revision","view"}
    if (set(req)!=keys|{"action"} or type(req["view"]) is not str or req["view"] not in ANGLES|{"beauty"} or
            any(type(req[key]) is not int or req[key]<=0 for key in ("goal","version"))):
        raise ValueError()
    project, goal = req["project"], req["goal"]
    saved, start = db.row_factory, not db.in_transaction
    try:
        db.row_factory = sqlite3.Row
        if start:
            db.execute("BEGIN")
        progress = project_progress.snapshot(db,project)
        visible = next((g.get("previews",[]) for g in progress["goals"] if g["id"]==goal),[])
        selected = next((x for x in visible if x["revision"]==req["revision"] and x["version"]==req["version"]),None)
        if not selected or (req["view"]=="beauty" and not selected["hasBeauty"]):
            raise ValueError()
        row = db.execute("SELECT config,state_json FROM roy_scene_jobs WHERE goal=?",(goal,)).fetchone()
        data = json.loads(row["state_json"])
        entries = versions(data["workshop"],scene_atlas.current(data)["id"])
        build = next((b for m,b in entries if m==selected),None)
        if build is None:
            raise ValueError()
        cfg = json.loads(row["config"])
    finally:
        db.row_factory = saved
        if start and db.in_transaction:
            db.rollback()
    try:
        image = _encode(cfg,build,req["view"])
    except (OSError,ValueError,ImportError):
        raise brain.Unavailable("Снимок недоступен или изменился после проверки.") from None
    return {k:req[k] for k in keys} | {"image":image}
