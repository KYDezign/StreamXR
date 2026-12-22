"""Assemble the independently reopened component studies and repeat the plan-view check."""
import json
from . import scene_layout,scene_overhead,scene_order as order,scene_run as run

def collect(cfg,data,db,*,inputs=None):
    from . import scene_atlas, scene_acceptance, scene_visual
    scene_atlas.prior(db,cfg)
    path=scene_atlas.work(cfg)
    previous=json.loads(db.execute("SELECT config FROM roy_scene_jobs WHERE goal=?",(cfg['atlas'],)).fetchone()[0])
    order.base(previous)
    zones=[]
    parts={}
    visual=scene_visual.enabled(cfg)
    for rec in data["finished"]:
        key=rec["id"]
        folder=rec.get('folder',key)
        if rec.get("rejected"):continue
        if data.get("team") and rec.get("method")!=data["team"]["version"]:
            raise ValueError("legacy study in team assembly")
        if folder!=key and not (folder.startswith(key+"_v") and folder[len(key)+2:].isdecimal()):
            raise ValueError("revision")
        root=order.safe(path/folder)
        if root.parent!=path:raise ValueError("revision")
        if visual and not scene_acceptance.eligible(cfg,root,rec):
            raise ValueError("unapproved part")
        review=order.safe(root/'review.json')
        if review.stat().st_nlink!=1:raise ValueError("linked review")
        doc=json.loads(review.read_text("utf8"))
        if doc['hashes']['result.blend']!=rec['sha256']:raise ValueError("model mismatch")
        for name in ('result.blend','scene.json'):
            f=order.safe(root/name)
            if f.stat().st_nlink!=1 or order.sha(f)!=doc['hashes'][name]:raise ValueError("part changed")
        row,=json.loads((root/'scene.json').read_text('utf8'))['parts']
        if (row["id"]!=key or key in parts or doc["object"] not in data["catalog"]
                or doc['object']['id']!=key):raise ValueError("wrong component")
        zones.append(doc['object'])
        parts[key]=row["items"]
        if inputs is not None:
            inputs.append(dict(id=key,folder=folder,sha256=rec["sha256"],
                               scene=doc["hashes"]["scene.json"],review=order.sha(review)))
    if not zones:raise ValueError("no available components")
    draft=dict(zones=zones,items=parts,audit=data.get("rescan",data["map"])["correction"],
               layout=data.get("assembly_plan"))
    if data.get("team",{}).get("base_id"):
        # The former static foundation is now a catalog asset with its own acceptance.
        return dict(cfg,base="",sha256="",base_label=""),draft
    return dict(cfg,base=previous["base"],sha256=previous["sha256"]),draft

def layout(cfg,data,db):
    inputs=[]
    merged,all_parts=collect(cfg,data,db,inputs=inputs)
    data['assembly_plan']=scene_layout.arrange(merged,all_parts)
    data['assembly_inputs']=inputs
    return 'assemble'

def build(cfg,data,db,token,check):
    inputs=[]
    merged,all_parts=collect(cfg,data,db,inputs=inputs)
    if data.get('assembly_inputs',inputs)!=inputs:raise ValueError("changed layout inputs")
    src=order.base(merged)
    scene=scene_layout.compose(all_parts,bool(src),max_items=6000)
    root=run.folder(cfg,token)
    check()
    root.mkdir()
    run.dump(root/'scene.json',scene)
    run.render(root,'assemble',check,src)
    run.render(root,'readback',check)
    observed=run.observed(root,scene,bool(src))
    run.metrics(root)
    order.base(merged)
    check()
    data['assembly']=dict(token=token,observed=observed,base=merged["sha256"],inputs=inputs,
                          hashes={f:order.sha(root/f) for f in ('scene.json','observed.json','result.blend','overview.png','top.png')})
    return 'rescan'

def _stamp(path):
    info=order.safe(path).stat()
    if info.st_nlink!=1 or not path.is_file():raise ValueError("unexpected link")
    return (info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)


def _verify(path,hashes):
    if set(hashes)!={"scene.json","observed.json","result.blend","overview.png","top.png"}:
        raise ValueError("incomplete assembly")
    stamps={}
    for name,digest in hashes.items():
        stamps[name]=_stamp(path/name)
        if order.sha(path/name)!=digest:raise ValueError("changed assembly")
    return stamps


def prepare_rescan(cfg,data,check,db):
    """Measure and verify outside the SQLite lock. No public version exists yet."""
    from . import scene_atlas
    record=data["assembly"]
    if db is not None and "inputs" in record:
        # Reject a superseded draft before spending a model call. Hashes of
        # the underlying files are checked independently after the call.
        planned=[(i["id"],i["folder"],i["sha256"],i["review"]) for i in record["inputs"]]
        current=[(r["id"],r.get("folder",r["id"]),r["sha256"],r.get("receipt_sha256"))
                 for r in data["finished"] if not r.get("rejected")]
        if planned!=current:raise ValueError("changed assembly inputs")
    path=run.folder(cfg,record['token'])
    result=order.safe(scene_atlas.work(cfg)/("Обзор "+str(len(data.get("versions",[]))+1)))
    # A crash can separate a successful directory rename from the DB commit.
    # Adopt only our own exact receipt, never overwrite a user-created folder.
    if not path.exists():
        if not result.is_dir():raise ValueError("missing assembly")
        path=result
    elif result.exists():
        raise ValueError("occupied destination")
    stamps=_verify(path,record['hashes'])
    receipt=order.safe(path/'review.json')
    expected=dict(before=data['map'],layout=data['assembly_plan'],held=data['held'],
                  identity_verified=False,hashes=record['hashes'],token=record['token'],
                  inputs=record.get('inputs',[]))
    if receipt.exists():
        if _stamp(receipt)[1]>2_000_000:raise ValueError("review")
        saved=json.loads(receipt.read_text("utf8"))
        after=saved.pop("after")
        if saved!=expected:raise ValueError("wrong assembly receipt")
    else:
        if path==result:raise ValueError("missing receipt")
        check()
        after=scene_overhead.compare(cfg,data,check,path/'top.png')
        check()
        run.dump(receipt,dict(**expected,after=after))
    if not isinstance(after.get("correction"),str):raise ValueError("review")
    stamps["review.json"]=_stamp(receipt)
    if db is not None:
        inputs=[]
        merged,all_parts=collect(cfg,data,db,inputs=inputs)
        if merged["sha256"]!=record["base"] or inputs!=record.get("inputs",inputs):
            raise ValueError("changed assembly inputs")
        if "inputs" not in record:
            # A pre-upgrade checkpoint has no list of source fingerprints.
            scene=scene_layout.compose(all_parts,bool(merged.get("base")),max_items=6000)
            if json.loads((path/"scene.json").read_text("utf8"))!=json.loads(json.dumps(scene)):
                raise ValueError("legacy assembly mismatch")
    check()
    return path,result,stamps,after


def commit_rescan(data,prepared):
    """Only cheap metadata checks and one atomic rename after the feedback fence."""
    path,result,stamps,after=prepared
    if any(_stamp(path/name)!=stamp for name,stamp in stamps.items()):
        raise ValueError("changed assembly")
    if path!=result:
        if order.safe(result).exists():raise ValueError("occupied destination")
        path.rename(result)
    record=data["assembly"]
    data['rescan']=after
    data.setdefault('versions',[]).append(dict(name=result.name,sha256=record['hashes']['result.blend'],
                                               inputs=record.get("inputs",[])))
    first=sum(not v.get("superseded") for v in data["versions"])==1
    return "joint" if first and data['rescan']['correction'].strip()!='NONE' else "end"


def rescan(cfg,data,check):
    # Compatibility for the non-visual atlas.
    from . import scene_visual
    if scene_visual.enabled(cfg):raise ValueError("visual rescan requires feedback fence")
    return commit_rescan(data,prepare_rescan(cfg,data,check,None))
