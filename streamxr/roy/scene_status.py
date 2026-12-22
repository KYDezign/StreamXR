"""Static local review, regenerated from verified outputs. No remote load or script."""
from html import escape
from pathlib import Path
import json
import re
from . import scene_order as order

def h(value):return escape(str(value),quote=True)
def write(folder,doc):
    folder=order.safe(folder)
    count=len(doc['catalog'])
    known=sum(bool((r['outcome'] or {}).get('photo_candidates')) for r in doc['catalog'])
    batch=set(doc.get("visual_batch",[]))
    updated=sum(1 for r in doc['catalog'] if r['id'] in batch and
                (r.get('outcome') or {}).get('visual_method')=="pixel-v1")
    viewed=sum(1 for r in doc['catalog'] if (r.get('outcome') or {}).get('visual_method')=="pixel-v1")
    rows=[]
    for z in doc["catalog"]:
        result=z['outcome']
        heading=f"<b>{h(z['id'])}</b> {h(z['label'])}"
        if result is None:
            rows.append(f"<li>{heading}<em>Проверка впереди</em></li>")
            continue
        name=result.get('folder',z['id'])
        if not re.fullmatch(r'part_\d{3,5}(?:_v\d{1,5})?',name):raise ValueError("invalid study")
        base=order.safe(folder/name)
        try:
            file=order.safe(base/'review.json')
            if file.stat().st_nlink!=1 or file.stat().st_size>500000:raise ValueError("review")
            info=json.loads(file.read_text('utf8'))
            if info['object']['id']!=z['id'] or info['hashes']['result.blend']!=result['sha256']:
                raise ValueError("different revision")
        except (ValueError,TypeError,KeyError,OSError):
            rows.append(f"<li>{heading}<em>Нужна повторная сверка файла</em></li>")
            continue
        def figure(f,label):
            return (f'<figure><a href="{name}/{f}"><img loading="lazy" src="{name}/{f}" alt="{h(label)}"></a>'
                    f'<figcaption>{h(label)}</figcaption></figure>')
        views=[figure(k+".png",v) for k,v in zip(("overview","top","left","right","front","back"),
                    ("Общий вид","Сверху","Слева","Справа","Спереди","Сзади"))]
        photos=[figure(p['filename'],p['id']+" · "+p["source"]+" · "+(p['caption'] or "Без подписи"))
                for p in info['photos'] if re.fullmatch(r"photo-[a-f0-9]{24}\.(jpg|webp|png)",p.get('filename',''))]
        visual=info.get('visual',{})
        video=info.get('video',{})
        names={"candidate":"кандидат","reject":"отклонён","general":"общий вид"}
        def classification(r):
            line=visual.get("classification",{}).get(r["id"],{})
            return names.get(line.get('kind'),'без сверки')+" · "+line.get("why","")
        def safe_image(r):
            return re.fullmatch(r"photo-[a-f0-9]{24}\.(jpg|webp|png)",r.get("filename",""))
        if visual:
            photos=[figure(r['filename'],r['id']+' · '+r['source']+' · '+classification(r))
                    for r in info['photos'] if safe_image(r)]
        frames=[figure(r['filename'],r['id']+' · '+r['source']+' · '+str(r['t'])+' с · '+classification(r))
                for r in video.get('frames',[]) if safe_image(r)]
        findings=(f'<h3>Видео</h3><div class="grid">{"".join(frames)}</div>'
                  f'<p>{h(" ".join(video.get("gaps",[])))}</p><h3>Сверка с картой</h3>'
                  f'<p>{h(visual.get("map",""))}</p><h3>Что изменить</h3><p>{h(visual.get("change",""))}</p>'
                  if visual else '')
        proof=(f'Фото {len(photos)} · Кадры {len(frames)} · Разных видов на проверку {len(visual.get("views",[]))}'
               if visual else 'Предыдущая версия · фото '+str(len(photos)))
        if result.get("cross_check"):proof="Сверка двух публикаций · "+proof
        if info.get("studio"):
            from .scene_team import SLOTS
            record=info["studio"]
            details="".join(f'<h3>{h(label)}</h3><p>{h(record["tasks"][key])}</p>'
                            f'<p>{h(record["modules"][key]["note"])}</p>' for key,label in SLOTS.items())
            if record.get("inspection"):
                method=record["inspection"]
                details+=f'<h3>Навык проверки · v{int(method["version"])}</h3>'
                gaps=[line for item in method["checks"].values() for line in item["issues"].values()]
                details+='<p>'+h(" ".join(gaps) or "По выбранным критериям замечаний нет.")+'</p>'
                details+=f'<p>Отменено правок с ростом числа ошибок · {len(record.get("declined",[]))}</p>'
            if record.get("transfer"):
                from .scene_transfer import CUES, ROLES
                roles=record["transfer"]["roles"]
                details+='<h3>Переданные уроки</h3>'
                from . import responsibility
                for key in ROLES:
                    title=h(responsibility.describe(key)["title"])
                    codes={code for channel,assigned in roles.items()
                           if channel.split("/")[0]==key for code in assigned}
                    messages=[cue[ROLES.index(key)] for code,cue in CUES.items() if code in codes]
                    if messages:
                        details+='<p><b>'+title+'</b> · '+h(" ".join(messages))+'</p>'
            findings+=(f'<details><summary>Задания команды · {len(SLOTS)} узла · '
                       f'правок {len(record["history"])}</summary>{details}'
                       f'<h3>Вывод проверки</h3><p>{h(record["lesson"]["lesson"])}</p></details>')
        if result.get("rejected"):proof="На доработке · "+proof
        elif result.get("decision")=="review":proof="Ожидает приёмки · "+proof
        from .scene_acceptance import REASONS
        reasons=" ".join(REASONS.get(code,"") for code in result.get("issues",[]))
        if reasons:findings=f'<h3>Причина возврата</h3><p class="gap">{h(reasons)}</p>'+findings
        comparison=doc.get("comparison",{})
        if comparison.get("id")==z["id"]:
            if comparison.get("file")==f"Сравнение-{name}.html":
                findings=f'<p><a href="{h(comparison["file"])}">Было и стало · 6 ракурсов</a></p>'+findings
            else:
                findings='<p class="gap">Не удалось сверить обе версии.</p>'+findings
        rows.append(f'<li><details><summary>{heading}<em>{proof}</em></summary>'
                    f'<p><a href="{name}/result.blend">Открыть Blender</a> · '
                    f'<a href="{name}/review.json">Источники и проверка</a></p><p>{h(info["brief"])}</p>'
                    f'<div class="grid">{"".join(views)}</div><h3>Фотографии из публикаций</h3>'
                    f'<div class="grid">{"".join(photos) or "Требуется поиск"}</div>'
                    f'{findings}<h3>Проверка модели</h3><p>{h(info["review"]["review"])}</p><p class="gap">{h(result["gaps"])}</p></details></li>')
    body="""<!doctype html><html lang="ru"><meta charset=utf-8><meta name="viewport" content="width=device-width">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; style-src 'unsafe-inline'; base-uri 'none'">
<title>Рой • Проверка моделей</title>
<style>body{background:#0b111c;color:#ecf2fc;font:16px/1.5 system-ui;margin:4vw auto;max-width:1180px;padding:0 24px}
h1{font-size:clamp(28px,4vw,48px);line-height:1.2}small,b{font:14px monospace;color:#7cb2ff;margin-right:12px}
ul{list-style:none;padding:0}li{padding:18px 20px;margin-bottom:6px;border-radius:10px;background:#131f31}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(280px,100%),1fr));gap:12px}
figure{margin:0}img{width:100%;aspect-ratio:16/9;object-fit:contain;background:#080e18}summary{cursor:pointer}
a{color:#86d3ff}em,figcaption{font-size:14px;color:#b1c3de;font-style:normal}em{float:right}
p{white-space:pre-line}.gap{color:#ffd19b}progress{width:100%;accent-color:#73bfff}
@media(max-width:720px){em{display:block;float:none}}</style><body>"""
    count=doc.get("evidence",{}).get("metrics",{}).get("catalog",{}).get("value",count)
    ready=doc.get("team_review",doc["completed"])
    returned=doc.get("team_returns",doc.get("review_counts",{}).get("return",0))
    studied=doc.get("team_studies",doc.get("studies",doc["completed"]))
    body+=f"""<small>РОЙ / {h(doc['model'])} / {h(doc['effort'])} / MCP</small>
<h1>Проверка моделей</h1>
<p>Учебных версий {studied} из {count} · С фотографиями на проверку {known} · Повторов названий {len(doc['aliases'])}</p>
<p>На проверку {ready} из {count} · На доработку {returned}</p>
<progress value="{ready}" max="{max(count,1)}"></progress>
<p>Сопоставлено по изображениям {viewed} версий · Роликов с проверенными кадрами {len(doc.get('clip_reviews',[]))}</p>
<p>Пересобрано прежних сцен {updated} из {len(batch)}. Ракурсы и признаки в карточке служат для сверки. Точное совпадение не подтверждено. Обновите страницу для получения новых результатов.</p>"""
    if doc.get("method"):
        body+=f'<p>Без учебной версии текущей методики {doc["team_pending"]}</p>'
        for metric in doc.get("evidence",{}).get("metrics",{}).values():
            body+=f'<details><summary>{h(metric["title"])} · {metric["value"]}</summary>{h(metric["definition"])} <small>{h(metric["source"])}</small></details>'
    for s in doc.get("skills",[]):
        phase={"active":"Подтверждён на двух объектах","trial":"Испытание на объектах","withdrawn":"Отозван"}[s["state"]]
        tests=s["test"]
        name=next((x["label"] for x in doc["catalog"] if x["id"]==s["origin"]),s["origin"])
        body+=f'<details open><summary>Навык проверки · {h(name)} · v{int(s["version"])} · {phase}</summary>'
        body+=f'<p>Контрольные дефекты {int(tests["detected"])} из {int(tests["total"])} · Ложных срабатываний {int(tests["false_alarms"])} · Проверено объектов {int(s["applied"])}</p>'
        if "transfer" in s:
            t=s["transfer"]
            body+=f'<p>Уроки для других объектов · переданы трём ролям {int(t["applied"])} · частично {int(t["partial"])} · отозваны {int(t["withdrawn"])}</p>'
            if t["compared"]:
                body+=f'<p>Сопоставлены версии одного и того же объекта для {int(t["compared"])} позиций. Замечания по переданным категориям · устранено {int(t["cleared"])} · осталось {int(t["persisted"])} · новых {int(t["new"])}. Причинная связь с советом не установлена.</p>'
            else:
                body+='<p>Сравнимых повторных версий пока нет. Влияние уроков на результат не измерено.</p>'
        body+='<ul>'+''.join(f'<li>{h(m)}</li>' for m in s["methods"])+'</ul></details>'
    counts=doc.get("review_counts",{})
    if counts and not doc.get("method"):
        body+=f'<p>На доработке {int(counts.get("return",0))} · Ожидают приёмки {int(counts.get("review",0))} · Прежних без проверки {int(counts.get("pending",0))}</p>'
    if (folder/'Сверка сверху.json').is_file():body+='<a href="Сверка сверху.json">Сверка сверху</a> · '
    body+='<a href="Реестр.json">Реестр</a>'
    for i in range(1,13):
        clip=f"Видео-{i:02}.json"
        if (folder/clip).is_file():body+=f' · <a href="{clip}">Видео {i}</a>'
    for r in doc.get('versions',[]):
        if r.get("superseded"):continue
        if re.fullmatch(r"Обзор \d+",r['name']):body+=f' · <a href="{h(r["name"])}/top.png">{h(r["name"])}</a>'
    body+='<ul>'+''.join(rows)+'</ul></body></html>'
    tmp=folder/("."+order.uuid.uuid4().hex)
    with tmp.open("x",encoding="utf8") as f:f.write(body)
    tmp.replace(order.safe(folder/'Проверка.html'))
