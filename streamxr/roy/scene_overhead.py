"""Pinned overhead references for direct visual comparison on the selected profile."""
from . import scene_order as order,scene_plan as plan,scene_audit as audit
from .scene_stats import measure
from pathlib import Path

def describe(path):
    from PIL import Image,ImageStat,ImageFilter
    metrics=measure(path)
    with Image.open(path) as src:
        value=src.convert("L")
        w,h=value.size
        # A scale-independent edge profile is useful when comparing different resolutions.
        sample=value.resize((256,256))
        gradient=sample.filter(ImageFilter.FIND_EDGES)
        bands=[]
        for i in range(16):
            line=[]
            for j in range(16):
                pixels=gradient.crop((16*j+1,16*i+1,16*j+15,16*i+15))
                hist=pixels.histogram()
                line.append(round(100*sum(hist[40:])/sum(hist)))
            bands.append(line)
    # Keep a compact profile for the selected text model, independent of resolution.
    edges=[[round(sum(bands[i+dy][j+dx] for dy in (0,1) for dx in (0,1))/4)
            for j in range(0,16,2)] for i in range(0,16,2)]
    return dict(shape=[w,h],grid_tone=[row[::2] for row in metrics['grid_tone'][::2]],edge_fraction_percent=edges)

def compare(cfg,data,check,after=None):
    root=order.safe(Path(cfg['root']))
    refs=cfg['overhead']
    if not refs or audit.images(root,[r['name'] for r in refs],overhead=True)!=refs:
        raise ValueError("unverified top views")
    survey=[describe(root/item['name']) for item in refs]
    if after:survey[-1]=describe(after)
    check()
    from . import scene_visual as vision
    sheets=[vision.maps(cfg,after)] if vision.enabled(cfg) else None
    intro=("Прилагаются сами виды M и site top. В первую очередь смотри изображения, матрицы — дополнительные замеры. "
           if sheets else "Переданы измерения, исходных изображений нет. ")
    result=plan.request(intro+
        "Ты Рой. До проектирования или после пересборки обязательно сопоставь СТРОГО ВИД СВЕРХУ "
        "с обзорной картой. Первые матрицы — обзорные спутниковые снимки, последняя — ортографический "
        "рендер целого макета. В grid_tone A темно, Z светло. В edge_fraction_percent — процент контуров "
        "в ячейках 8x8, собранных из исходного кадра. Учитывай разницу "
        "масштабов, полей и ориентации. Определи, различимы ли общие пропорции, характер застройки, пустоты, "
        "ширина проходов. Приведи численные примеры из матриц. Выпиши конкретные правки макета. Не заявляй "
         "опознание установок, размеры или совмещение по пикселям без доказательств. Если ориентиров мало, "
        "обозначь, что ещё искать. Для повторной сверки без обоснованных правок верни correction равным NONE. "
        "В выводе не описывай адресов и географических координат.",
        dict(overheads=survey,prior=data.get('map',{}).get('difference','')),
        dict(difference=1500,correction=1100,missing=850),8000,images=sheets)
    check()
    if audit.images(root,[r['name'] for r in refs],overhead=True)!=refs:raise ValueError("changed top views")
    return dict(**result,images=[r['digest'] for r in refs[:-1]]+[order.sha(after) if after else refs[-1]['digest']],
                method=vision.VERSION if sheets else 'numerical top views only',
                sheets=[s.receipt() for s in sheets or []],route='roy_infer',**plan.current_model())
