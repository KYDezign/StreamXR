"""Read-only, owner-bound video evidence. No audio, clip, filename or local path goes to MCP."""
from io import BytesIO
from pathlib import Path
import json
from . import dispatch,scene_order as order,scene_plan as plan,scene_run as run

def pin(cfg,name):
    from . import recordings
    root=order.safe(Path(cfg['root'])/'Референсы')
    path=order.safe(root/name)
    if (Path(name).is_absolute() or ":" in name or not path.is_relative_to(root)
            or path.suffix.casefold() not in recordings.CLIP_FORMATS or not path.is_file()
            or path.stat().st_nlink!=1 or not 12<=path.stat().st_size<=recordings.DISK_CLIP_BYTES):
        raise ValueError("outside authorized media")
    return dict(name=name,sha256=order.sha(path))

def attach(db,n,project,names):
    """Owner CLI only. Pins a batch to this goal, without replacing the original work order."""
    row=db.execute("SELECT * FROM goals WHERE id=? AND project=?",(n,project)).fetchone()
    job=db.execute("SELECT * FROM roy_scene_jobs WHERE goal=?",(n,)).fetchone()
    if not row or not job or row["owner"]!=order.brain.owner(db) or not order.goals.allowed(db,row):
        raise PermissionError("order")
    cfg=json.loads(job["config"])
    if (not cfg.get("atlas") or not cfg.get("public_cache") or not 1<=len(names)<=12 or
            job['binding']!=order.binding(row,job['config'])):raise PermissionError("unscoped")
    refs=[pin(cfg,name) for name in names]
    if len(set(r['sha256'] for r in refs))!=len(refs):raise ValueError("repeated media")
    with dispatch.locked(db):
        rec=db.execute("SELECT * FROM roy_scene_jobs WHERE goal=?",(n,)).fetchone()
        live=db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
        if (rec["token"] or rec['binding']!=job['binding'] or live['state'] not in ('active','blocked')
                or live["owner"]!=order.brain.owner(db) or not order.goals.allowed(db,live)
                or order.binding(live,rec["config"])!=rec["binding"]):raise PermissionError("busy")
        state=json.loads(rec["state_json"])
        if state.get('clips'):
            if state['clips']!=refs:raise ValueError("another attachment exists")
            return
        if rec['stage'] in ("done","archive","publish"):raise ValueError("closed")
        state.update(clips=refs,timeline=[],return_stage=rec["stage"],attempt=0)
        db.execute("UPDATE roy_scene_jobs SET state_json=?,stage='skim' WHERE goal=?",
                   (json.dumps(state,ensure_ascii=False),n))
        order.goals.log(db,n,'scene.video.attach',detail=str(len(refs)))

def frames(grid):
    from PIL import Image,ImageStat
    prev=None
    samples=[]
    for stamp,raw in grid["sheets"]:
        with Image.open(BytesIO(raw),formats=['JPEG']) as src:
            if src.size!=(1280,720):raise ValueError("sheet")
            gray=src.convert("L")
            for i in range(16):
                x,y=i%4*320,i//4*180
                crop=gray.crop((x,y,x+320,y+180))
                pixels=list(crop.resize((8,5)).tobytes())
                delta=round(sum(abs(a-b) for a,b in zip(prev,pixels))/40,1) if prev else 0
                prev=pixels
                samples.append(dict(t=round(stamp+(i+.5)*grid['cell_seconds'],2),
                    contrast=round(ImageStat.Stat(crop).stddev[0],1),change=delta,
                    grid="".join(chr(65+n//10) for n in pixels)))
    return samples

def skim(cfg,data,check):
    from . import file_worker
    ref=data['clips'][len(data['timeline'])]
    check()
    if pin(cfg,ref["name"])!=ref:raise ValueError("changed recording")
    clip=order.safe(Path(cfg["root"])/"Референсы"/ref["name"])
    grid=file_worker.parse_local_video(clip,sheets=True)
    check()
    if pin(cfg,ref["name"])!=ref:raise ValueError("changed recording")
    data['sequence']=dict(sha256=ref['sha256'],duration=round(grid['duration'],2),
                          samples=frames(grid))
    return 'timeline'

def timeline(cfg,data,check):
    sequence=data['sequence']
    result=plan.request(
        "Сверь замеры кадров для повторного исследования. t — секунды, change — среднее изменение яркости, "
        "contrast — отклонение, grid — яркость 8×5 от A до Z. Исходного видео и речи ты не видишь. "
        "Выдели смены планов, приоритетные временные диапазоны с аргументами по цифрам для просмотра "
        "общего вида, монтажа, пуска. Не называй содержимое кадра или этап подтверждённым по яркости. "
        "Укажи что проверить вручную. До 850 символов.",dict(sequence=sequence['samples']),
        dict(ranges=1300),5300)
    check()
    from . import scene_atlas
    base=scene_atlas.initialize(cfg)
    record=dict(**sequence,**result,route='roy_infer',**plan.current_model())
    path=order.safe(base/("Видео-%02d.json"%(len(data['timeline'])+1)))
    if not path.exists():run.dump(path,record)
    saved=json.loads(path.read_text('utf8'))
    if saved.get("sha256")!=sequence['sha256'] or saved.get("samples")!=sequence['samples']:
        raise ValueError("changed video receipt")
    data["timeline"].append({k:saved[k] for k in ('sha256','duration','ranges')})
    del data["sequence"]
    return 'skim' if len(data['timeline'])<len(data['clips']) else data.pop('return_stage')
