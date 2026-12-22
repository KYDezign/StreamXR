"""Independent survey of a read-only model, with the selected MCP provider only."""
import json
from pathlib import Path
import subprocess
import time
from . import scene_order as order, scene_plan as plan, scene_run

def images(root, names, *, overhead=False):
    paths=[]
    for name in names:
        if Path(name).is_absolute() or ".." in Path(name).parts or ":" in name:raise ValueError("unscoped")
        path=order.safe(root/name)
        if (not path.is_relative_to(root) or path.stat().st_nlink!=1 or path.stat().st_size>12000000
                or path.suffix.casefold() not in (".png",".jpg",".jpeg")):raise ValueError("image")
        paths.append(dict(name=name,digest=order.sha(path)))
    if len(paths) not in (range(2,7) if overhead else (0,2,4,6)):raise ValueError("pairs")
    return paths

def survey(cfg,data,token,check):
    root=scene_run.folder(cfg,token)
    src=order.base(cfg)
    if src is None:raise ValueError("missing model")
    check()
    root.mkdir()
    with (root/"survey.log").open("xb") as log:
        proc=subprocess.Popen([r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe",
            "-b","--factory-startup","--disable-autoexec",str(src),"--python-exit-code","17",
            "--python",str(Path(__file__).with_name("scene_probe.py")),"--","survey",str(root)],
            cwd=root,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            end=time.monotonic()+120
            while proc.poll() is None:
                check()
                if time.monotonic()>end:raise TimeoutError()
                time.sleep(.4)
            if proc.returncode:raise ValueError("survey")
        finally:
            if proc.poll() is None:proc.kill();proc.wait(timeout=5)
    check()
    order.base(cfg)
    rec=json.loads((root/"survey.json").read_text("utf8"))
    # No names or paths from the project go to the provider.
    samples=sorted((x for x in rec["objects"] if min(x["dimensions"])>0 and
                    max(x["dimensions"])<200),key=lambda x:-x['dimensions'][2])
    data["survey"]=dict(token=token,digest=order.sha(root/"survey.json"),
                        measurements=dict(units=rec["units"],scale=rec['scale'],meshes=len(rec["objects"]),
                                          cameras=len(rec['cameras']),largest=[v['dimensions'] for v in samples[:30]]))
    return 'compare' if cfg.get('pairs') else 'report'

def compare(cfg,data,check):
    root=order.safe(Path(cfg['root']))
    pairs=cfg["pairs"]
    offset=2*len(data.get("comparisons",[]))
    group=pairs[offset:offset+2]
    if len(group)!=2 or images(root,[p['name'] for p in group])!=group:raise ValueError("changed images")
    from .scene_stats import measure
    frames=[measure(root/p['name']) for p in group]
    check()
    result=plan.request(
        "Сверка измерений. Первая матрица от публичного фото, вторая от рендера. "
        "Ты получаешь только измерения, самих фото не видишь. Сопоставь крупные контуры по горизонтали "
        "и вертикали, распределение контраста и относительные отличия крупных зон. В grid_tone буквы от A до Z "
        "это яркость от чёрного до белого. Ячейки regions_mean_sd содержат среднее и стандартное отклонение. "
        "Назови численные отличия и ограничения. По ним нельзя опознать конкретные аппараты и проверить точность. "
        "Не вводи субъективный процент сходства. Выводи до 950 символов.",
        {"task":cfg["topic"],"measurements":frames},{"comparison":2200},5600)
    if 'UNSEEN' in result['comparison']:raise ValueError('unseen')
    data.setdefault("comparisons",[]).append(result['comparison'])
    return "compare" if offset+2<len(pairs) else "report"

def report(cfg,data,check):
    check()
    result=plan.request(
        "Ты отвечаешь за новую проверку учебного проекта. Используй только приложенные свидетельства текущего прогона. "
        "Составь по-русски краткий отчёт в Markdown по исходному поручению. Укажи идентификаторы источников S, "
        "проверенные данные, предположения и приоритет конкретных правок. Отдельно укажи недостаток материалов. "
        "Сетевой поиск выполнялся по переданным запросам. Считай прочитанными заново только page. Для reference "
        "использован сохранённый текст. Различай похожие аппараты по назначению, не объединяй их по габаритам. "
        "Сниппет или заголовок не подтверждают факт. Размеры сеток включают обвязку и не равны размерам отдельных "
        "аппаратов. Кадры не передавались. Сравнения основаны только на численных матрицах. Укажи это явно. Не публикуй ссылки или HTML. До 2600 символов.",
        dict(goal=cfg["topic"],queries=data["search"]["terms"],measured=data["survey"]["measurements"],comparisons=data.get("comparisons",[]),
             evidence=[dict(id=s['id'],title=s['title'],kind=s['kind'],excerpt=s['excerpt'][:660])
                       for s in data['sources']]),{"report":3600},4500)
    data['report']=result['report']
    return 'archive'

def archive(cfg,data):
    src=order.base(cfg)
    path=scene_run.folder(cfg,data["survey"]["token"])
    if (not src or order.sha(path/'survey.json')!=data["survey"]["digest"] or
            set(p.name for p in path.iterdir())!={'survey.log','survey.json'}):
        raise ValueError("changed")
    out=order.output(cfg)
    if out.exists():raise FileExistsError()
    doc=dict(updates=data.get('more',[]),base_sha256=cfg["sha256"],search=data['search'],sources=data["sources"],
             comparisons=data.get('comparisons',[]),image_hashes=[s['digest'] for s in cfg.get('pairs',[])],
             visual_method='pixel statistics only',**plan.current_model(),route='roy_infer')
    scene_run.dump(path/'evidence.json',doc)
    with (path/'Отчёт.txt').open('x',encoding='utf8') as f:
        f.write(data['report']+'\n\n')
        for s in doc['sources']:f.write(s['id']+' · '+s['kind']+' · '+s['url']+'\n')
        for i,s in enumerate(doc['comparisons']):f.write(f'\nРакурс {i+1}\n{s}\n')
    path.rename(out)
