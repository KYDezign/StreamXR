"""Fixed Blender adapter. All geometry is chosen by Roy, never run model code."""
from collections import Counter
import json
import math
from pathlib import Path
import re
import subprocess
import time
from . import scene_order as order, scene_plan as plan

def dump(path, value):
    with path.open('x',encoding='utf8') as f:json.dump(value,f,ensure_ascii=False,indent=2)

def folder(cfg,token):
    if len(token)!=32 or not token.isalnum():raise ValueError("token")
    return order.safe(order.output(cfg).parent/(".roy-"+token))

def compose(data,has_base):
    if data.get('layout'):
        from . import scene_layout
        return scene_layout.compose(data,has_base)
    zones=data['zones']
    if (len(zones)!=len(data['items']) or len({z['id'] for z in zones})!=len(zones)
            or sum(map(len,data['items'].values()))>plan.LIMIT):raise ValueError('scope')
    # Non-overlapping lots ordered by the planner. Reserve the central lot for a verified base.
    nx=max(2,round(math.sqrt((len(zones)+has_base)*.83)))
    ny=math.ceil((len(zones)+has_base)/nx)
    cx,cy=nx//2,ny//2
    slots=iter(((i-cx)*256,(j-cy)*162) for j in range(ny) for i in range(nx)
               if not (has_base and i==cx and j==cy))
    parts=[]
    for zone in zones:
        dx,dy=next(slots)
        items=[dict(o,x=o['x']+dx,y=o['y']+dy) for o in data['items'][zone['id']]]
        parts.append({"id":zone['id'],"label":zone['label'],"items":items})
    return {"parts":parts}

def render(path,mode,check,base=None):
    if mode not in ("build","inspect","views","assemble","readback"):raise ValueError
    exe=Path(r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe")
    if not exe.is_file():raise FileNotFoundError("Blender")
    src=base if mode in ("build","views","assemble") else path/'result.blend'
    args=[str(exe),'-b','--factory-startup','--disable-autoexec']
    if src:args.append(str(src))
    args+=['--python-exit-code','17','--python',str(Path(__file__).with_name('scene_renderer.py')),
           '--',mode,str(path)]
    if mode=='views':
        if base:raise ValueError("views require standalone scene")
        args[-4:]=[str(Path(__file__).with_name('scene_views.py')),'--',str(path)]
    if base and mode in ("build","assemble"):args.append(str(base))
    with (path/(mode+'.log')).open('xb') as log:
        check()
        p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                           creationflags=subprocess.CREATE_NO_WINDOW,cwd=path)
        deadline=time.monotonic()+330
        try:
            while p.poll() is None:
                check()
                if time.monotonic()>deadline:raise TimeoutError(mode)
                time.sleep(.4)
            if p.returncode:raise RuntimeError(mode)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=10)
        check()

def observed(path,scene,has_base):
    obj=json.loads(order.safe(path/'observed.json').read_text(encoding='utf8'))
    counts={p['id']:len(p['items']) for p in scene['parts']}
    if (not counts or len(counts)!=len(scene['parts']) or not isinstance(obj,dict)
            or set(obj)-{'parts','cameras','base','blender','device'}
            or not isinstance(obj.get('blender'),str)
            or not re.fullmatch(r'5\.\d+(?:\.\d+)?(?: LTS)?',obj['blender'])
            or obj.get('device','CPU') not in ('CPU','GPU')
            or not isinstance(obj.get('parts'),list) or len(obj['parts'])!=len(counts)):
        raise ValueError("observation")
    for part in obj['parts']:
        if (not isinstance(part,dict) or set(part)!={'id','items','meshes','faces'}
                or not isinstance(part['id'],str)
                or any(type(part[k]) is not int or part[k]<=0 for k in ('items','meshes','faces'))
                or part['items']!=counts.pop(part['id'],None)
                or part['faces']<max(part['items'],part['meshes'])):
            raise ValueError("observation")
    base=obj.get('base')
    if (not isinstance(base,dict) or set(base)!={'meshes','faces'}
            or any(type(v) is not int or (v<=0 if has_base else v!=0) for v in base.values())
            or base['faces']<base['meshes']):
        raise ValueError("base observation")
    cameras=obj.get('cameras')
    if (not isinstance(cameras,list) or len(cameras)!=2
            or any(not isinstance(c,str) or not re.fullmatch(r'(?:overview|top)(?:\.[0-9]{3,})?',c)
                   for c in cameras)
            or {c.split('.')[0] for c in cameras}!={'overview','top'}):
        raise ValueError("camera observation")
    return obj

def metrics(path):
    # Image statistics are measurements, not opinions of a second model.
    import struct
    angles={}
    for key in ('overview','top'):
        f=path/(key+'.png')
        with f.open('rb') as raw:
            head=raw.read(24)
        if (head[:8]!=b'\x89PNG\r\n\x1a\n' or struct.unpack('>II',head[16:])!=(1920,1080)
                or f.stat().st_size<12000):
            raise ValueError("frame")
        angles[key]=f.stat().st_size
    return angles

def files(path,with_review=False):
    allowed={'scene.json','sources.json','inventory.json','result.blend','overview.png',
             'top.png','observed.json','build.log','inspect.log'}
    if with_review:
        allowed.add('review.json')
    hashes={}
    for f in order.safe(path).iterdir():
        if f.name not in allowed or not order.safe(f).is_file() or f.stat().st_nlink!=1:
            raise ValueError("unexpected file")
        hashes[f.name]=order.sha(f)
    if set(hashes)!=allowed:
        raise ValueError("incomplete result")
    return hashes

def build(cfg,data,token,check):
    path=folder(cfg,token)
    src=order.base(cfg)
    scene=compose(data,src is not None)
    check()
    path.mkdir()
    dump(path/'scene.json',scene)
    dump(path/'sources.json',data['sources'])
    dump(path/'inventory.json',dict(analysis=data['analysis'],zones=data['zones'],search=data['search']))
    render(path,'build',check,src)
    render(path,'inspect',check)
    audit=observed(path,scene,src is not None)
    frames=metrics(path)
    order.base(cfg)
    return dict(token=token,observed=audit,frames=frames,hashes=files(path))

def verify(cfg,data):
    rec=data['build']
    path=folder(cfg,rec['token'])
    if order.output(cfg).exists() or rec['hashes']!=files(path):
        raise ValueError("changed result")
    scene=compose(data,bool(cfg['base']))
    inventory=dict(analysis=data['analysis'],zones=data['zones'],search=data['search'])
    if (json.loads((path/'scene.json').read_text(encoding='utf8'))!=scene
            or json.loads((path/'inventory.json').read_text(encoding='utf8'))!=inventory
            or json.loads((path/'sources.json').read_text(encoding='utf8'))!=data['sources']
            or observed(path,scene,bool(cfg['base']))!=rec['observed']
            or metrics(path)!=rec['frames']):
        raise ValueError("changed records")
    order.base(cfg)
    return path

def review(cfg,data,check):
    path=verify(cfg,data)
    stats=[]
    for z in data['zones']:
        items=data['items'][z['id']]
        stats.append(dict(id=z['id'],label=z['label'],family=z['family'],sources=z['refs'],
                          shapes=dict(Counter(i['kind'] for i in items))))
    check()
    from .scene_stats import measure
    visual={name:measure(path/(name+'.png')) for name in ('overview','top')}
    result=plan.request(
        "Ты проверяющий СТРИМа. Тот же провайдер, новая роль. Видишь только измерения яркости и контраста "
        "в двух ракурсах, не исходные кадры. Дополнительные заголовки не являются доказательством.  Сравни цель с реально перечитанным составом Blender. "
        "Полноту реального объекта не утверждать. Дай audit по-русски с пробелами и ограничениями источников, "
        "отличай визуальную реконструкцию от базы измерений. Не утверждай, что видел кадры без изображений. "
        "Анализ изложи в audit до 900 символов. В поле redo верни ровно OK, если состав учебной сцены достаточен, иначе только один существующий "
        "id участка, у которого виден существенный дефект состава и нужна повторная генерация.",
        dict(goal=cfg["topic"],inventory=stats,scope=data["analysis"],observed=data['build']['observed'],
             frames_bytes=data['build']['frames'],previous=data.get('corrections',[]),
             layout_note=(data.get("layout") or {}).get("note",""),frame_metrics=visual,additional=[dict(title=s['title'],kind=s['kind'],excerpt=s['excerpt'][:300])
                 for s in data.get("extra",{}).get("fresh",[])]),
        {"audit":1700,"redo":40},6000)
    check()
    redo=result['redo'].strip()
    if redo!='OK':
        if redo not in data['items'] or len(data.get('corrections',[]))>=2:
            raise ValueError("review")
        data.setdefault('corrections',[]).append(dict(part=redo,reason=result['audit'],previous=data['build']['token']))
        data['correction']=result['audit']
        del data['items'][redo]
        return 'model'
    data['audit']=result['audit']
    return 'publish'

def publish(cfg,data):
    dest=order.output(cfg)
    if dest.exists():raise FileExistsError
    path=verify(cfg,data)
    report=dict(audit=data['audit'],extra=data.get('extra',{}),updates=data.get('more',[]),layout=data.get('layout'),corrections=data.get("corrections",[]),
                provider=plan.selected_label(),sha256=data['build']['hashes'])
    dump(path/'review.json',report)
    current=files(path,with_review=True)
    del current['review.json']
    if current!=report['sha256'] or json.loads((path/'review.json').read_text(encoding='utf8'))!=report:
        raise ValueError("changed result")
    if order.output(cfg).exists():raise FileExistsError
    path.rename(dest)
