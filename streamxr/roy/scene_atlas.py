"""Per-object reconstruction, ordered by an owner and executed by Roy. No model-selected paths."""
from collections import Counter
import json
from pathlib import Path
import re
import time
from . import scene_order as order, scene_plan as plan, scene_research as web, scene_run as run

from . import scene_visual as vision, scene_team as team

STAGES={
    **vision.STAGES,
    **team.STAGES,
    "names":("Сверяю синонимы и устраняю дубли реестра","architect"),
    "joint":("Планирую общую сборку по сверке с картой","architect"),
    "assemble":("Объединяю проверенные компоненты","blender"),
    "rescan":("Сопоставляю новый вид сверху и карту","verifier"),
    "refresh":("Проверяю незакрытые позиции","roy"),
    "skim":("Снимаю замеры кадров с отметками времени","roy"),
    "timeline":("Проверяю смены планов в видеоматериалах","verifier"),
    "overhead":("Сверяю модель с обзорной картой строго сверху","verifier"),
    "discover":("Сверяю перечень объектов и альтернативные названия","architect"),
    "gather":("Ищу материалы по отдельному объекту","roy"),
    "draft":("Разбираю свидетельства и проектирую объект","coder"),
    "angles":("Строю объект и проверяю ракурсы","blender"),
    "assess":("Сравниваю источники и результат","verifier"),
    "store":("Сохраняю проверенную версию","roy"),
    "reconcile":("Проверяю пропуски в реестре","architect"),
}
VIEWS=("overview","top","left","right","front","back")
LOOKUP=re.compile(r"[\wА-Яа-яЁё +()«».,–—-]{2,100}")
def key(s):return re.sub(r"[^a-zа-яё0-9+]","",s.casefold()).replace("плюс","+")
def label_ok(label):
    from .bot import SECRET
    return (LOOKUP.fullmatch(label) and len(key(label))>1 and not web._PRIVATE_TOPIC.search(label)
            and not SECRET.search(label) and not re.search(r"\d{6}|__|[a-zA-Z]{18}",label))

def prior(db,cfg):
    if not cfg.get("atlas"):return []
    row=db.execute("SELECT * FROM goals WHERE id=? AND project=?",(cfg['atlas'],cfg['project'])).fetchone()
    job=db.execute("SELECT * FROM roy_scene_jobs WHERE goal=?",(cfg['atlas'],)).fetchone()
    if (not row or not job or row['owner']!=order.brain.owner(db) or row['state']!='done'
        or job['stage']!='done' or order.binding(row,job['config'])!=job['binding']):
        raise PermissionError("prior")
    old=json.loads(job['config'])
    if (old.get("audit") or old.get("atlas") or old['root']!=cfg['root'] or
            plan.selection(old)!=plan.selection(cfg) or old['title']!=cfg['title']
            or not old.get("public_cache") or old['query']!=cfg['query']):
        raise ValueError("unrelated inputs")
    path=order.safe(order.output(old)/"inventory.json")
    state=json.loads(job['state_json'])
    if path.stat().st_nlink!=1 or order.sha(path)!=state['build']['hashes']['inventory.json']:
        raise ValueError("changed inventory")
    return [dict(label=z["label"],family=z["family"]) for z in state["zones"]]

def digest_sources(records, length=650):
    return [dict(id=s['id'],kind=s['kind'],title=s['title'][:140],excerpt=s['excerpt'][:length])
            for s in records[:18]]

def discover(cfg,data,initial,again=False):
    old=data.get("catalog",[])
    rows=old[:] if again else []
    response=plan.request(
        "Ты отвечаешь за полный реестр учебного макета по открытым публикациям. "
         "Составь перечень по каждой установке, парку, отгрузочному и вспомогательному объекту. До 90 символов в строке. "
        "Не ограничивайся прошлым количеством. Отделяй объект от его синонимов. Убери повторные названия. "
        "Ищи также исторические и современные имена, уточняй назначения. Не выдумывай наличие на площадке. "
        "Неподтверждённое — кандидат. Обязательно учти все первоначальные участки. Главный готовый комплекс "
        "учтён отдельно. В rows одна строка на каждый новый объект, без заголовков, строго "
        "family|название|поисковое имя|замысел и назначение. family = unit, storage, loading, support или links. "
        "Названия для поиска краткие предметные без сайтов или имён людей, 2–5 слов. "
        "При повторной сверке только новые строки, если новых нет верни NONE. Сначала наиболее достоверные "
        "установки с фотографиями. В gaps назови пробелы, альтернативные названия и где продолжить поиск.",
        dict(goal=cfg["topic"],covered=cfg.get("base_label"),initial=initial,
             video_limits=[v['ranges'][:360] for v in data.get("timeline",[])],
             map_review=data['map']['difference'],remaining_check=again,already=[r['label'] for r in old],
             evidence=digest_sources(data["sources"]),new_headings=data.get('headings',[])[:70]),
        dict(rows=10800,gaps=1700),8100)
    seen={key(z["label"]) for z in rows}|{key(cfg.get("base_label",""))}
    def add(family,label,alias,idea):
        if (family not in plan.FAMILIES or not label_ok(label) or key(label) in seen):return
        if not label_ok(alias):alias=label
        rows.append(dict(id=f"part_{len(rows)+len(data.get('synonyms',[]))+1:03}",family=family,label=label,
                         alias=alias,design=idea[:380]))
        seen.update((key(label),key(alias)))
    for line in response['rows'].splitlines():
        bits=list(map(str.strip,line.strip(" |").split("|",3)))
        if len(bits)==4:add(*bits)
    if not again:
        if not rows:raise ValueError("empty catalog")
        for z in initial:
            add(z["family"],z["label"],z["label"],"Из предварительной описи, требуется идентификация")
    data['catalog']=rows
    data.setdefault("gaps",[]).append(response["gaps"])
    data.setdefault("cursor",0)
    data.setdefault("finished",[])
    data.setdefault("held",[])
    if len(rows)>len(old):
        data["deduplicated"]=False
        return 'names'
    return redraw(data)

def current(data):return data['catalog'][data['cursor']]

def redraw(data):
    if data.get("rework") and "retry_positions" not in data:return "gather"
    if data["held"] and not data.get("repeat_held"):
        data['repeat_held']=True
        data['again']=True
        ids={row["id"] for row in data["held"]}
        data['retry_positions']=[i for i,z in enumerate(data['catalog']) if z["id"] in ids]
        data['held']=[]
        data['cursor']=data['retry_positions'].pop(0)
        return 'gather'
    return 'joint' if any(not r.get("rejected") for r in data["finished"]) else 'end'

def terms(cfg,z,second):
    # Only the public topic and the words of one proposed asset. No URLs or operator identifiers.
    def phrase(text):
        return " ".join(re.findall(r"[a-zа-яёA-ZА-ЯЁ0-9+-]{1,24}",text)[:6])[:70].strip()
    start=phrase(' '.join(cfg['query'].split()[:2]))
    names=[phrase(x) for x in (z["alias"],z["label"])]
    if not all(names) or not all(label_ok(x) for x in names):raise ValueError("keyword")
    extra=("монтаж","чертежи","запуск видео","вид сверху","панорама","история пуск","технологический процесс") if second else ("фото","общий вид","строительство","презентация","вид сбоку","реконструкция","статья")
    return list(dict.fromkeys(" ".join((start,names[i%2],word)) for i,word in enumerate(extra)))

def work(cfg):
    root=order.output(cfg)
    if not root.is_dir() or (root/"order.id").read_text("ascii")!=cfg["id"]:raise ValueError("work root")
    return root

def initialize(cfg):
    path=order.output(cfg)
    if not path.exists():
        path.mkdir()
        with (path/"order.id").open("x",encoding="ascii") as f:f.write(cfg["id"])
    return work(cfg)

def index(cfg,data):
    base=work(cfg)
    records={r['id']:r for r in data["finished"]}
    rows=[dict(**z,outcome=records.get(z["id"])) for z in data["catalog"]]
    completed=sum(not r.get("rejected") and (not vision.enabled(cfg) or r.get("decision")=="review") for r in records.values())
    state=dict(route='roy_infer',**plan.current_model(),goal=cfg['topic'],catalog=rows,base=cfg['base_label'],
               aliases=data.get("synonyms",[]),disputed=data.get("disputed",[]),gaps=data["gaps"],versions=data.get('versions',[]),verified_identity=False,
               visual_method=vision.VERSION if vision.enabled(cfg) else 'measurements only',
               visual_batch=list(data.get("image_batch",{}).get("originals",{})),unresolved=data.get("unresolved",[]),
               clip_reviews=[dict(sha256=k,cells=v["cells"],matches=len(v["matches"])) for k,v in data.get("clip_index",{}).items()],
               review_counts=dict(Counter(r.get("decision","pending") for r in records.values())),
               studies=len(records),completed=completed,held=data.get('held',[]),remaining=len(rows)-completed)
    if data.get("team"):
        from . import knowledge_graph
        graph=knowledge_graph.summarize(data)
        counts=graph["counts"]
        state.update(method=data["team"]["version"],skills=team.skills.overview(data),team_studies=counts["studies"],
                     team_returns=counts["returned"],team_review=counts["review"],evidence=graph["evidence"],
                     team_pending=counts["catalog"]-counts["studies"],base_id=data["team"]["base_id"])
        state.update(studies=counts["studies"],completed=counts["review"],
                     remaining=counts["catalog"]-counts["review"])
        state["review_counts"]={"review":counts["review"],"return":counts["returned"],
                                "pending":graph["evidence"]["unverified"]}
    if data.get("team") and data.get("superseded") and data["finished"]:
        from . import scene_comparison
        baseline=data["team"].get("base_id")
        # Keep the teaching example visible when later objects finish their first pass.
        item=next((r for r in data["finished"] if r["id"]==baseline and r.get("method")
                   and any(x.get("id")==baseline and x.get("method")==r.get("method")
                           for x in data["superseded"])),data["finished"][-1])
        try:
            page=scene_comparison.publish(cfg,data,item["id"])
            if page:
                state["comparison"]=dict(id=item["id"],file=page.name,sha256=order.sha(page))
        except (OSError,ValueError,TypeError,KeyError,IndexError):
            # A missing or altered prior version must never validate a replacement.
            state["comparison"]=dict(id=item["id"],error="comparison_unavailable")
    target=base/"Реестр.json"
    tmp=base/("."+order.uuid.uuid4().hex)
    run.dump(tmp,state)
    tmp.replace(order.safe(target))
    from . import scene_status
    scene_status.write(base,state)

def search_rank(row,z):
    words={w[:6] for w in re.findall("[а-яёa-z0-9]{3,}",(z['alias']+" "+z['label']).lower())}
    return sum(3*(word in row["title"].lower())+(word in row["excerpt"].lower()) for word in words)

def gather(cfg,data,token,allowed,check):
    from . import scene_photos
    z=current(data)
    path=run.folder(cfg,token)
    check()
    path.mkdir()
    second=bool(data.get('again') or data.get('revision'))
    queries=list(dict.fromkeys(data.pop("specific_queries",[])+terms(cfg,z,second)))
    fresh=web.collect(queries[0],allowed,terms=queries)
    if not any(r['kind']=='page' for r in fresh) or not second or data.get('revision'):
        # Try the other wording; never promote news headlines into read publications.
        queries2=terms(cfg,z,not second)
        fresh+=web.collect(queries2[0],allowed,terms=queries2)
        queries+=queries2
    data.setdefault('headings',[]).extend(s['title'] for s in fresh[:3] if s['title'] not in data.get("headings",[]))
    from . import scene_library
    refs=order.safe(Path(cfg['root'])/'Референсы')
    saved=scene_library.related(refs,z['alias'],allowed)
    if z['alias']!=z['label']:saved+=scene_library.related(refs,z['label'],allowed)
    for entry in data.get("synonyms",[]):
        if entry['target']==z['id']:
            saved+=scene_library.related(refs,entry['duplicate']['label'],allowed)
    from . import scene_publications
    subject=" ".join(queries[0].split()[:-1])
    fresh+=scene_publications.lookup(subject,allowed)
    candidates=fresh+saved+[r for r in data["sources"] if search_rank(r,z)]
    if not candidates and not vision.enabled(cfg):candidates=data['sources'][:2]
    ranked=sorted(candidates,key=lambda r:(-search_rank(r,z),r['kind'] not in ('page','reference')))
    sources=[]
    seen=set()
    for rec in ranked:
        if rec['url'] in seen:continue
        seen.add(rec['url'])
        sources.append(dict(rec,id=f"S{len(sources)+1}"))
        if len(sources)>=12:break
    check()
    if vision.enabled(cfg):
        stats={}
        visited=[]
        photos=scene_photos.discover(sources,allowed,path,queries=queries,target=z,refs=refs,
            atlas=work(cfg),finished=data["finished"]+data.get("superseded",[]),limit=6,check=check,stats=stats,visited=visited)
        check()
        data["part"]=dict(token=token,queries=queries,sources=sources,photos=photos,
                          checked_archive=True,photo_search=[stats],gallery_seen=visited)
        return "footage"
    photos=scene_photos.collect(sources,allowed,path)
    if len(photos)<4:
        photos+=scene_photos.archived(refs,sources,allowed,path,limit=4-len(photos),have=photos)
    check()
    data['part']=dict(token=token,queries=queries,sources=sources,photos=photos,checked_archive=True)
    return 'draft'

def part_path(cfg,data):
    p=run.folder(cfg,data['part']['token'])
    if not p.is_dir():raise ValueError("unavailable work")
    return p

def compact(measured):
    return dict(width=measured["width"],height=measured["height"],
                grid_tone=[row[::2] for row in measured["grid_tone"][::2]],
                regions_mean_sd=measured["regions_mean_sd"])

def photo_info(path,photos):
    from .scene_stats import measure
    out=[]
    for photo in photos:
        f=order.safe(path/photo['filename'])
        if f.parent!=path or f.stat().st_nlink!=1 or order.sha(f)!=photo['sha256']:
            raise ValueError("changed photo")
        m=compact(measure(f))
        out.append(dict(id=photo['id'],source=photo['source'],caption=photo['caption'][:200],measurements=m))
    return out

def draft(cfg,data,check):
    from . import scene_acceptance
    p=data["part"]
    z=current(data)
    path=part_path(cfg,data)
    if p.get("redo") and not p.get("changes"):
        revise_lines(p,z,data.get("correction",""),notes=scene_acceptance.guidance(data,z["id"]),
                     images=vision.sheets(cfg,data,render=True) if p.get("visual") else None)
        data.pop("correction",None)
        return 'angles'
    visual=vision.findings(p)
    if vision.enabled(cfg) and not visual:raise ValueError("unverified visual analysis")
    measurements=photo_info(path,p['photos']) if not visual else [
        dict(id=r["id"],source=r["source"],caption=r["caption"]) for r in p["photos"]]
    image_prompt=("Используй приложенные листы M, site top, old, P, V и результаты визуального отбора. "
        "Сравни прежний вариант с найденными ракурсами. Исправь его по видимым признакам. "
        "Не воспроизводи посторонние предметы по отвергнутым кадрам. " if visual else
        "Переданы только численные сетки яркости и контраста, оригиналов не видишь. ")
    check()
    result=plan.request(plan.RULES.replace("6–12","14–24").replace("10–42","28–95")+
        " Это отдельная модель одного объекта. Изучи свидетельства и отличи общую фотографию предприятия "
        "от фотографии нужной установки. "+image_prompt+
        "Все P остаются кандидатами. В photos верни через пробел только номера P с прямой подписью объекта либо NONE. "
        "В sources только номера S с прямым текстом о нём или NONE. В brief отдели исторические версии, пуск, "
        "модернизацию и нынешний вид, укажи источники, процессы, форму, отличия, "
        "гипотезы и пробелы по ракурсам. Для неподтверждённого дай учебную версию и явно скажи об этом. "
        "Сам разработай уникальные пропорции, силуэт и характерные детали. Каждый ряд lines начинается с данного id. "
        "Оставляй плотный производственный ансамбль. Не заменяй участок пустой плитой или рамкой по периметру. "
        "Воссоздай опорные конструкции, коммуникации и сервисные площадки в общем масштабе. "
        "По результатам приёмки ранних образцов исключи отдельно стоящие случайные коробки и декоративные деревья, "
        "пустые пролёты, одиночные висящие блоки, вытянутые торцы труб. У труб поперечник равен высоте, "
        "для вертикальных цилиндров w=d. Применяй осмысленные ряды оборудования и несущих конструкций, учитывай "
        "плотность застройки, сходство с конкретными фотографиями и назначение, приведи границы уверенности. "
        "Исключи взаимные пересечения основных объёмов. Применяй рекомендации проверки. "
        "На общей проекции не должно быть россыпи изолированных примитивов. Проверяй непрерывность "
        "видимых галерей и силуэт групп по фото. Не домысливай производственных связей, если их не видно.",
        dict(goal=cfg['topic'],object=z,map_review=visual["map"] if visual else data["map"]["correction"],
             analysis=visual,sources=digest_sources(p['sources']),images=measurements,
             quality_notes=scene_acceptance.guidance(data,z['id']),
             review=p.get("redo",""),rejected=data.get("revision",{}).get("issue",""),previous=p.get("lines",""),format_issue=data.get("correction","")),
        dict(brief=1800,photos=80,sources=90,lines=6100),8192,
        images=vision.sheets(cfg,data) if visual else None)
    items=plan.expand(result["lines"],[z],limit=150)[z['id']]
    if len(items)<8:raise ValueError('слишком мало деталей')
    p['refs']=[s['id'] for s in p['sources'] if s['kind'] in ('page','reference')
              and s["id"] in re.findall(r"\bS\d+\b",result['sources'])]
    p['matches']=[s['id'] for s in p['photos'] if s['source'] in p['refs'] and s['caption']
                  and (not visual or visual["classification"][s["id"]]["kind"]=="candidate")
                  and s['id'] in re.findall(r"\bP\d+\b",result['photos'])]
    p.update(brief=result['brief'],lines=result["lines"],items=items)
    data.pop('correction',None)
    return 'angles'

def angles(cfg,data,token,check):
    z=current(data)
    p=data['part']
    path=run.folder(cfg,token)
    check()
    path.mkdir()
    scene=dict(parts=[dict(id=z['id'],label=z['label'],items=p['items'])])
    run.dump(path/'scene.json',scene)
    run.render(path,'views',check)
    run.render(path,'inspect',check)
    observed=run.observed(path,scene,False)
    run.metrics(path)
    from .scene_stats import measure
    frames={}
    for view in VIEWS:
        m=measure(order.safe(path/(view+'.png')))
        if m["width"]!=1920 or m["height"]!=1080 or max(m["row_contrast"])<1:raise ValueError("frame")
        frames[view]=m
    if len({order.sha(path/(v+'.png')) for v in VIEWS})<3:raise ValueError("repeated views")
    keys=['scene.json','result.blend','observed.json']+[v+'.png' for v in VIEWS]
    p.update(render=token,observed=observed,frames=frames,hashes={k:order.sha(path/k) for k in keys})
    return 'assess'

def assess(cfg,data,check):
    from . import scene_acceptance
    p=data['part']
    path=part_path(cfg,data)
    check()
    visual=vision.findings(p)
    if vision.enabled(cfg) and not visual:raise ValueError("unverified visual analysis")
    images=vision.sheets(cfg,data,render=True) if visual else None
    instructions=("Сравни все шесть видов new с P, V и общими пропорциями на M. Явно укажи для каких "
        "пар видны совпадения или ошибки. Отдельно назови, удалось ли сопоставить top с картой и "
        "где ракурс или объект не определены. Не засчитывай общие фотографии, обложки и дубли. "
        "Проверь, нет ли разрозненных рядов вместо ансамбля, парящих частей и повторов форм. "
        "Подробно проверь замечания quality_notes на новых ракурсах. В review ответь по каждому из них, "
        "неподтверждённое укажи в gaps. Визуально заметные ошибки обязательно передай в redo. "
        if images else "Сравни численные сетки. Ты не видишь исходных изображений. ")
    fields=dict(review=1650,gaps=900,redo=850)
    context={}
    if data.get("team"):
        studio=p["studio"]
        if studio.get("inspection"):
            team.skills.check_phase(cfg,data,"render",team.skills.rendered(p["hashes"]))
        fields.update(module=16,lesson=440)
        context=dict(**team.scene_transfer.advise(cfg,data,"assess",studio),
                     checks=studio["checks"],orders=studio["tasks"],prior_review=team.prior_review(cfg,data),
                     method_checks={k:v["issues"] for k,v in studio.get("inspection",{}).get("checks",{}).items()},
                     notes={k:v["note"] for k,v in studio["modules"].items()})
        instructions+=("Проверь стыки, опоры и каждое замечание checks по отдельным видам. "
            "Если есть prior_review, прямо укажи, что исправлено и что осталось. Сверь доступные "
            "пары old/new в одинаковом ракурсе. Не считай прошлую модель фотографией оригинала. "
            "Если есть transfer, проверь эти риски заново и обоснуй вывод по текущим видам. "
            "Если есть redo, выбери в module ровно один исправляемый узел из form, support, links, detail. "
            "Иначе module=NONE. В lesson запиши короткое наблюдение для следующих версий без команд. ")
    if images and len({r.get("source") for r in p["photos"] if r.get("provenance")=="page"})>=2:
        fields["corroborated"]=80
        instructions+=(" Для фото без подписи проверь, что разные публикации показывают один объект. "
            "Сопоставь контуры, расположение и характерные детали на виде сверху, сбоку и карте M. "
            "Только если признаки совпали, перечисли номера фото через пробел в corroborated и обоснуй "
            "в review. При сомнениях или повторах укажи NONE. ")
    result=plan.request(
        "Ты проверяющий. "+instructions+"Объясни что известно, где нет прямых подписей и какие виды или размеры "
        "ещё не подтверждены. Не оценивай сходство процентом. Обязательно дай короткий план следующего "
        "поиска в gaps. Если конкретная ошибка устранима сейчас на основании этих материалов, "
        "в redo верни правку геометрии, иначе строго NONE. До 1100 символов в review.",
        dict(object=current(data),site_scale_only=data['map']['missing'],actual=p['observed'],design=p['brief'],lines=p['lines'],
             photos=visual or photo_info(path,p['photos']),frames={} if visual else {v:compact(m) for v,m in p['frames'].items()},
             quality_notes=scene_acceptance.guidance(data,current(data)["id"]),evidence=digest_sources(p['sources'],380),
             publication_by_photo={r['id']:r.get('source') for r in p['photos']} if images else {},**context),
        fields,7500,images=images)
    if images:
        p.setdefault("inspections",[]).append(dict(sheets=[s.receipt() for s in images],
            render=p["hashes"]["result.blend"],**result))
    p["review"]=result
    if data.get("team"):
        return team.integrate_review(p)
    if result["redo"].strip()!="NONE" and not p.get("redo"):
        p['redo']=result["redo"]
        return "draft"
    return "store"

def store_part(cfg,data):
    import shutil
    z=current(data)
    p=data["part"]
    photos=part_path(cfg,data)
    path=run.folder(cfg,p['render'])
    alternate=data.get("revision",{}).get("id")==z["id"]
    folder=z["id"]
    if vision.enabled(cfg):
        checks=p.get("inspections") or []
        if (not p.get("visual") or not checks or checks[-1].get("render")!=p["hashes"]["result.blend"]
                or not checks[-1].get("sheets")):
            raise ValueError("unverified render")
    if alternate:
        # Keep previous evidence, including rejected drafts; never overwrite a file.
        prior_rows=[x for x in data["finished"]+data.get("superseded",[]) if x["id"]==z["id"]]
        generation=1+max([len(prior_rows)]+[int(x["folder"].split("_v")[1])
                           for x in prior_rows if "_v" in x.get("folder","")])
        folder+=f"_v{generation}"
    target=order.safe(work(cfg)/folder)
    if path.exists():
        for name,digest in p["hashes"].items():
            f=order.safe(path/name)
            if f.parent!=path or f.stat().st_nlink!=1 or order.sha(f)!=digest:raise ValueError("changed artifact")
        for record in p['photos']+p.get("video",{}).get("frames",[]):
            f=order.safe(photos/record['filename'])
            dest=order.safe(path/f.name)
            if f.parent!=photos or f.stat().st_nlink!=1 or order.sha(f)!=record['sha256']:
                raise ValueError("changed photograph")
            if not dest.exists():
                with f.open('rb') as src,dest.open('xb') as out:shutil.copyfileobj(src,out)
            if dest.stat().st_nlink!=1 or order.sha(dest)!=record['sha256']:raise ValueError("changed copy")
        doc=dict(object=z,route='roy_infer',**plan.current_model(),status="study",
                 visual_method=vision.VERSION if p.get("visual") else "numerical grids, no direct image input",
                 **{k:p[k] for k in ("visual","initial_visual","inspections","video","photo_search","studio") if k in p},
                 verified_identity=False,
                 changes=p.get("changes",[]),
                 **{k:p[k] for k in ('queries','sources','photos','refs','matches','brief','review','hashes')})
        out=order.safe(path/'review.json')
        if not out.exists():run.dump(out,doc)
        if json.loads(out.read_text('utf8'))!=doc or target.exists():raise ValueError("state mismatch")
        if any(not order.safe(f).is_file() or f.stat().st_nlink!=1 for f in path.iterdir()):
            raise ValueError("unexpected link")
        path.rename(target)
    # A service restart after the atomic rename must adopt the receipt, never issue a second write.
    review=order.safe(target/"review.json")
    if review.stat().st_nlink!=1:raise ValueError("receipt")
    receipt=json.loads(review.read_text("utf8"))
    if receipt['object']!=z or receipt['hashes']!=p['hashes']:raise ValueError("wrong receipt")
    for name,digest in p["hashes"].items():
        if order.sha(order.safe(target/name))!=digest:raise ValueError("changed result")
    if alternate:
        old=next(r for r in data["finished"] if r['id']==z['id'])
        if p.get("visual"):
            data["unresolved"]=[r for r in data.get("unresolved",[]) if r["id"]!=z["id"]]
        data.setdefault("superseded",[]).append(old)
        data['finished'].remove(old)
    data['finished'].append(dict(id=z['id'],folder=folder,photo_candidates=len(p['photos']),caption_candidates=p['matches'],
        direct_text_candidates=p['refs'],gaps=p['review']['gaps'],status='study',sha256=p['hashes']['result.blend'],
        visual_method=(p.get('visual') or {}).get('method'),views=(p.get('visual') or {}).get('views',[]),
        expanded=p.get("expanded",False),frames=len(p.get('video',{}).get("frames",[]))))
    if data.get("team"):
        team.learn(data,p,z)
        data["finished"][-1].update(method=team.VERSION,studio_sha256=p["studio"]["sha256"],
                                    modules=len(p["studio"]["modules"]))
    if p.get("visual"):
        from . import scene_acceptance
        scene_acceptance.evaluate(cfg,data)
        if data.get("team") and p.get("studio"):
            team.skills.record(cfg,data,p)
    del data["part"]
    return next_part(data)

def next_part(data):
    if "format_resume" in data:
        data["cursor"]=data.pop("format_resume")
        data["team"].pop("typed",None)
        return "gather" if data.get("rework") or data["cursor"]<len(data["catalog"]) else redraw(data)
    if data.get("revision"):
        data["cursor"]=data.pop("revision")["resume"]
        if not data.get("team"):vision.pending_retry(data)
        if data.get("rework") or data['cursor']<len(data['catalog']):return 'gather'
        return redraw(data)
    if 'retry_positions' in data:
        if data['retry_positions']:
            data['cursor']=data['retry_positions'].pop(0)
            return "gather"
        data.pop('retry_positions')
        data['cursor']=len(data["catalog"])
        return redraw(data)
    data['cursor']+=1
    if data["cursor"]<len(data["catalog"]):return "gather"
    return "reconcile" if len(data["gaps"])<3 else redraw(data)

def advance(stage,cfg,data,token,allowed,check,db):
    if data.get("team"):
        team.require(cfg,data)
        if stage=="draft":return "briefing"
    if stage in team.STAGES:
        return team.advance(stage,cfg,data,check)
    if stage in vision.STAGES:
        following=vision.advance(stage,cfg,data,token,allowed,check)
        return "briefing" if following=="draft" and data.get("team") else following
    if stage=="refresh":
        data.pop('repeat_held',None)
        return redraw(data) if data['held'] else "reconcile"
    if stage in ("joint","assemble","rescan"):
        if not any(not r.get("rejected") for r in data["finished"]):return "end"
        from . import scene_assembly
        if stage=="joint":return scene_assembly.layout(cfg,data,db)
        if stage=="assemble":return scene_assembly.build(cfg,data,db,token,check)
        stage=scene_assembly.rescan(cfg,data,check)
        index(cfg,data)
        return stage
    if stage in ("skim","timeline"):
        from . import scene_movies
        return getattr(scene_movies,stage)(cfg,data,check)
    if stage=="overhead":
        from . import scene_overhead
        data['map']=scene_overhead.compare(cfg,data,check)
        check()
        root=initialize(cfg)
        out=order.safe(root/'Сверка сверху.json')
        if not out.exists():run.dump(out,data['map'])
        elif json.loads(out.read_text('utf8'))['images']!=data['map']['images']:raise ValueError("different data")
        return "discover"
    if stage=="discover":
        initial=prior(db,cfg)
        result=discover(cfg,data,initial)
        check()
        initialize(cfg)
        index(cfg,data)
        return result
    if stage=="reconcile":
        revisit(data)
        if data.get("revision") or "format_resume" in data:return "gather"
        result=discover(cfg,data,[],again=True)
        check()
        index(cfg,data)
        return result
    if stage=='names' or (stage=='gather' and not data.get('deduplicated')):
        result=resolve(data,check)
        index(cfg,data)
        return result
    if stage=="gather":
        revisit(data)
        if vision.enabled(cfg):
            from . import scene_part_video
            if data.get("clips"):
                key=scene_part_video._binding(cfg,data)
                if any(data.get("clip_index",{}).get(c["sha256"],{}).get("binding")!=key for c in data["clips"]):
                    return "clip_lookup"
            return "formulate"
        return gather(cfg,data,token,allowed,check)
    if stage in ('draft','assess'):
        p=data['part']
        if not p["photos"] and not p.get("checked_archive"):
            from . import scene_photos
            refs=order.safe(Path(cfg['root'])/'Референсы')
            p['photos']=scene_photos.archived(refs,p['sources'],allowed,part_path(cfg,data))
            p['checked_archive']=True
        return draft(cfg,data,check) if stage=='draft' else assess(cfg,data,check)
    if stage=="angles":return angles(cfg,data,token,check)
    if stage=="store":
        from . import dispatch
        with dispatch.locked(db):
            check()
            result=store_part(cfg,data)
            index(cfg,data)
            return result
    raise ValueError("stage")

def resolve(data,check):
    """Ask the selected model to reconcile provisional names; preserve all source entries."""
    catalog=data['catalog']
    index={r['id']:r for r in catalog}
    matches=plan.request(
        "Перепроверь перечень до дальнейшего поиска. Часть названий из старого черновика повторяется с пометкой "
        "условно, сокращением или другим порядком слов. Отметь только уверенные дубли, проверяй принадлежность, "
        "тип продукции и назначение, разные номера установок и стадии производства НЕ склеивай. Одинаковая "
        "установка в разных комплексах тоже различна. В pairs каждая строка — ровно два id через пробел, "
        "первый — оставить, второй — его второе имя. Предпочитай сохранить более ранний id, каждый дубль не более "
        "одного раза. Если нет дублей, верни NONE. В separate укажи спорные и недоказанные идентичности. "
        "Варианты названий нужны для поиска. Не выдавай кандидаты за действующие установки.",
        dict(candidates=[[r["id"],r["label"],r["alias"]] for r in catalog]),dict(pairs=2500,separate=900),6700)
    check()
    locked={z['id'] for z in catalog[:data["cursor"]]}
    if data.get("team"):locked.add(data["team"]["base_id"])
    renames={}
    for line in matches['pairs'].splitlines():
        bits=line.strip().split()
        if len(bits)!=2 or not all(i in index for i in bits):continue
        first,other=sorted(bits)
        if first==other or other in locked or other in renames or other in renames.values():continue
        if index[first]['family']!=index[other]['family']:continue
        renames[other]=renames.get(first,first)
    data.setdefault("synonyms",[]).extend(dict(duplicate=index[k],target=v) for k,v in renames.items())
    data["catalog"]=[r for r in catalog if r["id"] not in renames]
    data.setdefault('disputed',[]).append(matches['separate'])
    data["deduplicated"]=True
    return "gather" if data['cursor']<len(data['catalog']) else redraw(data)

def prioritize_return(db, n, project, part_id, render_sha):
    """Move one existing return to the front at an owner-authorised checkpoint."""
    from . import dispatch
    with dispatch.locked(db):
        row = db.execute("SELECT * FROM goals WHERE id=? AND project=?", (n, project)).fetchone()
        job = db.execute("SELECT * FROM roy_scene_jobs WHERE goal=?", (n,)).fetchone()
        if (not row or not job or row["owner"] != order.brain.owner(db)
                or not order.goals.allowed(db, row) or row["state"] != "active"
                or not json.loads(job["config"]).get("atlas")
                or order.binding(row, job["config"]) != job["binding"]):
            raise PermissionError("inactive or mismatched goal")
        if job["token"] or job["lease"]:
            return "busy"
        state = json.loads(job["state_json"])
        entry = [r for r in state["finished"] if r["id"] == part_id]
        if (len(entry) != 1 or not render_sha or entry[0]["sha256"] != render_sha
                or not entry[0].get("rejected") or entry[0].get("decision") != "return"):
            raise ValueError("unverified return")
        if (state.get("revision") or {}).get("id") == part_id:
            return "current"
        queue = state.get("rework", {})
        if part_id not in queue or not queue[part_id]:
            raise ValueError("not queued")
        if next(iter(queue)) == part_id:
            return "first"
        state["rework"] = {part_id:queue.pop(part_id), **queue}
        db.execute("UPDATE roy_scene_jobs SET state_json=? WHERE goal=?",
                   (json.dumps(state,ensure_ascii=False),n))
        order.goals.log(db, n, "scene.priority.owner", detail=part_id)
        return "prioritized"


def return_for_revision(db,n,project,part_id,issue):
    """Owner feedback at a checkpoint. Preserve every superseded file and observation."""
    from . import dispatch
    if issue not in ('shape','evidence','layout'):raise ValueError("issue")
    with dispatch.locked(db):
        row=db.execute("SELECT * FROM goals WHERE id=? AND project=?",(n,project)).fetchone()
        job=db.execute("SELECT * FROM roy_scene_jobs WHERE goal=?",(n,)).fetchone()
        if (not row or not job or row["owner"]!=order.brain.owner(db) or not order.goals.allowed(db,row)
            or job["token"] or row["state"]!="active" or not json.loads(job["config"]).get("atlas")
            or order.binding(row,job["config"])!=job["binding"]):
            raise PermissionError("busy or inactive")
        state=json.loads(job["state_json"])
        entry=next(r for r in state['finished'] if r['id']==part_id)
        if part_id in state.get('rework',{}) or (state.get("revision") or {}).get('id')==part_id:return
        entry['rejected']=issue
        state.setdefault("rework",{})[part_id]=issue
        db.execute("UPDATE roy_scene_jobs SET state_json=? WHERE goal=?",
                   (json.dumps(state,ensure_ascii=False),n))
        order.goals.log(db,n,'scene.rejected',detail=part_id+" "+issue)

def revisit(data):
    if data.get("revision") or 'retry_positions' in data or "format_resume" in data:return
    team_state=data.get("team",{})
    base_id=team_state.get("base_id")
    codec=team_state.get("codec")
    if codec and team_state.get("applied_codec")!=codec:
        # Retry failed revisions against their original model, without dropping other work.
        team_state["applied_codec"]=codec
        prior={r["id"] for r in data["finished"] if r.get("rejected")}
        for failed in data.get("unresolved",[]):
            if failed["stage"]=="fabricate" and failed["id"] in prior:
                data.setdefault("rework",{}).setdefault(failed["id"],"shape")
    if base_id and (not team_state.get("retried_format") or not team_state.get("compact_dimensions")
                    or (codec and team_state.get("base_codec")!=codec)):
        for stuck in data["held"]:
            if (stuck["id"]==base_id and stuck["stage"]=="fabricate"
                    and not any(r["id"]==base_id for r in data["finished"])):
                pos=next(i for i,z in enumerate(data["catalog"]) if z["id"]==base_id)
                if pos>=data["cursor"]:break
                data["held"].remove(stuck)
                team_state.update(typed=True,retried_format=True,compact_dimensions=True,base_codec=codec)
                data["format_resume"],data["cursor"]=data["cursor"],pos
                return
    if data.get("team") and data["cursor"]<len(data["catalog"]):
        if current(data)["id"]==data["team"]["base_id"]:
            return
    positions={r["id"]:i for i,r in enumerate(data["catalog"])}
    for ident in list(data.get("rework",{})):
        i=positions[ident]
        rec=data['catalog'][i]
        issue=data["rework"].pop(ident)
        if not issue:continue
        data["revision"]=dict(id=rec['id'],resume=data["cursor"],issue=issue)
        data["cursor"]=i
        return

def revise_lines(part,z,feedback,*,images=None,notes=()):
    """Let the bound coder change a few numbered rows without regenerating the entire design."""
    rows=[s.strip() for s in part['lines'].splitlines() if s.strip()]
    answer=plan.request(
        "Исправь предыдущую модель по замечанию проверяющего. Верни только изменившиеся строки. "
        "Поле patches по одной правке на строку. Сначала номер заменяемой строки начиная с 1 или 0 "
        "для добавления. Приоритет — устранение разрывов, пропусков и уточнение пропорций. Не опустошай "
        "сцену и не удаляй группы оборудования по косвенным признакам. После номера пробел и полная "
        "новая строка с исходным id, kind, material, "
        "x y z w d h yaw и необязательными nx ny dx dy. Для удаления после номера слово DROP. "
        "Строго не более 8 правок. Без заголовка или пояснений. Не меняй корректные элементы. "
        "Локальные оси, основание от 0, углы 0 и 90. Габариты с повторами внутри X ±100, Y ±60. "
        "kind только "+' '.join(plan.KINDS)+". material только "+' '.join(plan.PALETTE)+".",
        dict(object=z['id'],correction=part["redo"],issue=feedback,quality_notes=list(notes),
             lines=[f"{i} {line}" for i,line in enumerate(rows,1)]),dict(patches=1700),5600,images=images)
    patches=answer["patches"].strip().splitlines()
    if not 1<=len(patches)<=8:raise ValueError("формат строки")
    additions=[]
    used=set()
    for patch in patches:
        index,txt=patch.strip().split(maxsplit=1)
        n=int(index)
        if not 0<=n<=len(rows) or (n>0 and n in used):raise ValueError("формат строки")
        if n==0:
            if txt=="DROP":raise ValueError("формат строки")
            additions.append(txt)
        else:
            used.add(n)
            rows[n-1]="" if txt=="DROP" else txt
    lines="\n".join(filter(None,rows+additions))
    items=plan.expand(lines,[z],limit=150)[z['id']]
    if len(items)<8 or items==part["items"]:raise ValueError("формат строки")
    def count(asset):
        return sum(i['kind'] not in ('trees','road','platform') for i in asset)
    if 4*count(items)<3*count(part['items']):
        raise ValueError("слишком мало деталей после массового удаления, сохрани основные конструкции")
    part.update(lines=lines,items=items,changes=patches)
