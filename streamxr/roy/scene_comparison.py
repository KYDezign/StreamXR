"""Owner-side visual comparison of two sealed revisions of one study. No model calls."""
from html import escape
import json
import re
import uuid

from . import scene_acceptance, scene_order as order

VIEWS = dict(overview="Общий вид", top="Сверху", left="Слева", right="Справа",
             front="Спереди", back="Сзади")
LABEL = dict(sources="Привязка фотографий",angles="Ракурсы оригинала",map="Сверка с картой",
             geometry="Замечания по форме",structure="Сборка",supports="Опоры",
             overlap="Пересечения",round="Круглые сечения",footprint="Габариты",
             provenance="Происхождение",views="Полнота видов",isolated="Связность",
             joint="Стыки",support="Опора",evidence="Материалы проверки")
CSS = """
*{box-sizing:border-box}body{margin:0;color:#eaf1fa;background:#0a101a;font:16px/1.5 "Segoe UI",sans-serif}
main{width:min(96%,1800px);margin:2.5vh auto}a{color:#82d8ff;text-decoration:none}
header,.row,nav{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
header{justify-content:space-between}h1{font-size:clamp(24px,2.4vw,36px);margin:6px 0}
small,summary,.meta{color:#a7bacd}summary,label{cursor:pointer}small{letter-spacing:.07em}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
nav{margin:18px 0;gap:6px}label,article,.badge,details{border-radius:11px;background:#142233;padding:.55em 1em}
article{padding:16px}article+article{background:#102a38}.row{justify-content:space-between}
input{position:absolute;width:1px;height:1px;opacity:0}
.panel{display:none}figure{margin:0}img{display:block;width:100%;height:auto;border-radius:12px}
h2{font-size:20px;margin:0}p{margin:10px 0}.badge{color:#ffd39e}b{color:#7ee3ce}
.stats{display:grid;grid-template-columns:repeat(4,1fr);margin:14px 0;gap:12px}
.stats strong{font-size:24px;display:block;font-variant-numeric:tabular-nums}
.stats div,details{padding:14px 18px;background:#111b29;border-radius:12px}
details{margin-top:12px}summary{font-weight:600}a:hover,summary:hover,label:hover{color:white;text-decoration:underline}
.muted{color:#a7bacd;font-size:14px}code{overflow-wrap:anywhere}footer{margin-top:20px}
@media(max-width:850px){.grid,.stats{gap:6px}.stats{grid-template-columns:1fr 1fr}article,details{padding:8px}body{font-size:14px}}
"""


def read(base, record, model):
    folder, ident = record["folder"], record["id"]
    if (not re.fullmatch(r"part_\d{3,5}(?:_v\d{1,5})?",folder) or folder.split("_v")[0]!=ident
            or record.get("decision") not in ("return","review")):
        raise ValueError("unscoped comparison")
    root=order.safe(base/folder)
    receipt=order.safe(root/"review.json")
    if receipt.stat().st_nlink!=1 or receipt.stat().st_size>500000:
        raise ValueError("invalid review")
    if order.sha(receipt)!=record["receipt_sha256"]:
        raise ValueError("review digest")
    issues=scene_acceptance.inspect(root,record,model)
    if set(issues)-set(record["issues"]):
        raise ValueError("unreported problems")
    info=json.loads(receipt.read_text("utf8"))
    if order.sha(receipt)!=record["receipt_sha256"] or "studio" not in info:
        raise ValueError("review changed")
    return info


def _labels(codes):
    return " · ".join(LABEL.get(k,"Другое замечание") for k in sorted(codes)) or "Нет"


def _fields(info):
    from .scene_geometry_check import _LIMIT
    n=len(info["studio"]["checks"])
    return (len(info["photos"]),len(info["visual"]["views"]),
            str(n)+("+" if n>=_LIMIT else ""),sum(x["count"] for x in info["studio"]["modules"].values()))


def _panel(index, rows, key, title):
    figures="".join(f'<figure><a href="{r["folder"]}/{key}.png"><img loading="lazy" '
                    f'src="{r["folder"]}/{key}.png" alt="{side} · {title}"></a></figure>'
                    for side,r,_ in rows)
    return f'<div class="grid panel p{index}">{figures}</div>'


def _text(side, record, info):
    name=record["folder"]
    title="На доработке" if record.get("rejected") or record["decision"]=="return" else "К проверке"
    return (f'<article class="row"><h2>{side} · {title}</h2><span>'
            f'<a href="{name}/result.blend">Сцена Blender</a>　'
            f'<a href="{name}/review.json">Протокол</a></span></article>')


def _notes(side, record, info):
    check=info["review"]
    todo=check.get("redo","").strip()
    body=f'<p>{escape(check["review"])}</p>'
    if todo and todo!="NONE":
        body+=f'<p><b>Следующая правка</b></p><p>{escape(todo)}</p>'
    return (f'<details><summary>{side} · заключение Роя</summary>{body}'
            f'<p>{escape(check["gaps"])}</p><small>SHA-256 · BLENDER</small>'
            f'<p><code>{escape(record["sha256"])}</code></p></details>')


def page(label, rows):
    before, after = rows
    a,b=(_fields(info) for _,_,info in rows)
    stats="".join(f'<div><span class="muted">{key}</span><strong>{first} → {second}</strong></div>'
                  for key,first,second in zip(("Фото для сверки","Ракурсы оригинала",
                                             "Замечания к сборке","Элементы модели"),a,b))
    sets=[set(r.get("issues",()))|set(r.get("skill_findings",())) for _,r,_ in rows]
    old,new=sets
    count=len(VIEWS)
    style="".join(f'#v{i}:checked~.p{i}{{display:grid}}#v{i}:checked~nav .v{i}'
                  '{background:#81d6ff;color:#081522;font-weight:600}'
                  f'#v{i}:focus-visible~nav .v{i}{{outline:2px solid white}}' for i in range(count))
    inputs="".join(f'<input type="radio" name="view" id="v{i}" {"checked" if not i else ""}>'
                   for i in range(count))
    tabs="".join(f'<label class="v{i}" for="v{i}">{title}</label>' for i,title in enumerate(VIEWS.values()))
    panels="".join(_panel(i,rows,k,title) for i,(k,title) in enumerate(VIEWS.items()))
    return f"""<!doctype html><html lang="ru"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; style-src 'unsafe-inline'; base-uri 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(label)} · Сравнение версий</title><style>{CSS}{style}</style>
<main><header><div><small>СТРИМ　 /　 РОЙ　 /　 BLENDER</small><h1>{escape(label)}</h1></div>
<span class="badge">Учебные версии · сходство с оригиналом не подтверждено</span></header>
{inputs}<nav>{tabs}</nav><div class="grid">{_text(*before)}{_text(*after)}</div>
<p class="muted">Одинаковое направление камеры. Кадрирование зависит от габаритов сцены. Нажмите на вид, чтобы открыть оригинал.</p>
{panels}<div class="stats">{stats}</div>
<p class="muted">Счётчик сборки ограничен 12 замечаниями. Фотографии и ракурсы относятся к материалам поиска. Шесть рендеров в них не входят.</p>
<article><p><b>Снято проверкой</b>　{_labels(old-new)}</p><p>Осталось　{_labels(old&new)}</p>
<p>Появилось　{_labels(new-old)}</p></article>
{_notes(*after)}{_notes(*before)}
<footer class="muted">Проверены контрольные суммы всех ракурсов, сцен и протоколов при создании сравнения. Большее число элементов само по себе не подтверждает качество модели.</footer></main></html>"""


def publish(cfg, data, ident):
    from . import scene_atlas, scene_plan
    base=scene_atlas.work(cfg)
    records=[r for r in data["finished"] if r["id"]==ident]
    if len(records)!=1:
        raise ValueError("current version")
    after=records[0]
    prior=[r for r in data.get("superseded",[]) if r["id"]==ident and r.get("receipt_sha256")
           and r.get("method")==after.get("method") and r.get("skill_revision")==after.get("skill_revision")]
    if not prior:
        return None
    before=prior[0]
    if before["folder"]==after["folder"] or before["sha256"]==after["sha256"]:
        raise ValueError("unchanged revision")
    model=scene_plan.selection(cfg)
    rows=[(title,r,read(base,r,model)) for title,r in [("Было",before),("Стало",after)]]
    label=rows[1][2]["object"]["label"]
    body=page(label,rows)
    dest=order.safe(base/("Сравнение-"+after["folder"]+".html"))
    if dest.exists():
        if dest.stat().st_nlink!=1 or dest.stat().st_size>500000 or dest.read_text("utf8")!=body:
            raise ValueError("comparison already exists")
        return dest
    tmp=order.safe(base/("."+uuid.uuid4().hex))
    with tmp.open("x", encoding="utf-8",newline="\n") as f:
        f.write(body)
    tmp.rename(dest)
    return dest
