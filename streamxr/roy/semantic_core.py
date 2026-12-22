"""Local graph of the team's methods and one owner's evidence. No model or remote access."""
import hashlib
import json
import re
from functools import lru_cache

from . import knowledge_graph, responsibility, roster, semantic_catalog, semantics


_TABLE = {
    "roles":"Роли команды", "profiles":"Профили", "skills":"Навыки",
    "methods":"Виды работ", "assignments":"Допустимые назначения",
    "objects":"Объекты исследования", "versions":"Учебные версии",
    "reviews":"Квитанции проверки", "issues":"Замечания", "steps":"Шаги поручения",
    "stages":"Этапы работы", "tools":"Инструменты", "uses":"Связи инструментов и профилей",
}
_ISSUE = {
    "angles":"Ракурсы", "sources":"Источники", "geometry":"Геометрия", "support":"Опоры",
    "supports":"Опоры", "structure":"Конструкции", "isolated":"Связность", "map":"Карта",
    "evidence":"Материалы проверки", "provenance":"Происхождение данных", "overlap":"Пересечения",
    "round":"Круглые сечения", "footprint":"Габариты", "views":"Виды модели", "joint":"Стыки",
}
_STATES = {"watch":"Есть наблюдение", "recurring":"Повторяется", "withdrawn":"Перенос отозван",
           "resolved":"Снято при сверке"}
_METRIC_NAMES = {"catalog":"В каталоге","studies":"Учебные версии","returned":"На доработку","review":"К проверке"}
_DOMAINS = {
    "blender":"блендер blender геометрия рендер ракурсы", "unreal":"анрил unreal ue5 движок",
    "figma":"фигма figma", "stream":"стрим streamxr",
}


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,
                                     separators=(",",":"),allow_nan=False).encode()).hexdigest()


def _valid(value):
    return isinstance(value,str) and re.fullmatch("[0-9a-fA-F]{64}",value) is not None


@lru_cache(maxsize=256)
def _tokens(text):
    # Only for short registry constants, never store project text or queries here.
    return frozenset(semantics.terms(text))


def rank_methods(options,goal,remaining):
    """Expand only existing eligible methods through tool, skill and editor edges."""
    query, pending = semantics.terms(goal[:2000]),semantics.terms(remaining[:480])
    scores = {}
    for key,m in options.items():
        terms = _tokens(" ".join((key,m["subject"],m["deliverable"],m["subject_type"],m["result_type"])))
        actions = _tokens(" ".join(m["operations"]))
        related = _tokens(" ".join([m["skill"],_DOMAINS.get(m["editor"],""),*m["tools"]]))
        rank = (4*len(terms & query)+len(actions & query)+8*len(terms & pending)+2*len(actions & pending)
                +3*len((related-terms)&query)+6*len((related-terms)&pending))
        if rank:
            scores[key]=rank
    floor=min(4,max(scores.values(),default=0))
    return [k for k in sorted(scores,key=scores.get,reverse=True) if scores[k]>=floor][:4]


def directory():
    """The inventory describes design-time eligibility. Grant checks remain in the executor."""
    roles = [dict(id=k,title=responsibility.describe(k)["title"]) for k in responsibility.KEYS]
    profiles = [dict(id=k,role_id=responsibility.for_profile(k)) for k in roster.ROSTER]
    skills = sorted({w.skill for w in roster.WORK_TYPES.values()})
    methods, pairs, uses = [],[],set()
    for k,w in roster.WORK_TYPES.items():
        methods.append(dict(id=k,skill_id=w.skill,meaning=responsibility.work_contract(k)["digest"]))
        for p in w.roles:
            pairs.append(dict(id=k+"/"+p,method_id=k,profile_id=p))
            for tool in roster.profile(p,k).tools:
                uses.add((p,tool))
    return dict(roles=roles,profiles=profiles,skills=[dict(id=k) for k in skills],methods=methods,
                assignments=pairs,tools=[dict(id=t) for t in sorted({t for _,t in uses})],
                uses=[dict(id=p+"/"+t,profile_id=p,tool_id=t) for p,t in sorted(uses)],
                stages=[dict(id=k,profile_id=s["profile"],origin=s["input"],result=s["output"])
                        for k,s in sorted(responsibility._stages().items())])


def _project(data,steps):
    tables = {}
    if steps:
        tables["steps"] = [dict(id=s["seq"], profile_id=s["role"], state=s["state"]) for s in steps]
    if not data:
        return tables,None
    graph = knowledge_graph.summarize(data)
    tables["objects"] = [dict(id=r.get("id"),family=r.get("family")) for r in data.get("catalog",[])]
    versions,reviews,issues=[],[],[]
    for row in graph["current"]:
        rev=row.get("sha256")
        versions.append(dict(id=rev if _valid(rev) else None,object_id=row["id"]))
        receipt=row.get("receipt_sha256")
        if _valid(receipt):
            reviews.append(dict(id=receipt,version_id=rev if _valid(rev) else None,
                                outcome="return" if row.get("rejected") else row.get("decision")))
            for code in sorted(set(row.get("issues",())) & _ISSUE.keys()):
                issues.append(dict(id=receipt+"/"+code,review_id=receipt,reason=code))
    for k,v in (("versions",versions),("reviews",reviews),("issues",issues)):
        if v:
            tables[k]=v
    return tables,graph


def _card(key,title,kind,detail,source,state="checked",examples=(),aliases=(),revision="",reviewable=False):
    return dict(id=key,title=title,kind=kind,detail=detail,source=source,state=state,
                examples=list(examples)[:5],revision=revision,reviewable=reviewable,_aliases=aliases)


def _links(schema,tables,scope):
    for group in ("relationships","unresolved"):
        for edge in schema[group]:
            active=group=="relationships"
            a=edge["source"][6:]
            b=(edge["target"] or "")[6:]
            col=edge["sourceColumn"]
            ev=edge["evidence"]
            name=_TABLE[a]+" → "+_TABLE.get(b,"неизвестная цель")
            origin=a+"."+col+(" → "+b+"."+(edge["targetColumn"] or "?") if b else "")
            rev=digest([scope,edge,tables[a],tables.get(b,[])])
            detail=f'Совпало {ev["matched"]} из {ev["checked"]} непустых ссылок. Пропущено {ev["missing"]}.'
            if not active:
                reasons = {
                    "ambiguous_target":"Подходят несколько таблиц.",
                    "no_target":"Подходящая таблица отсутствует.",
                    "no_key":"У целевой таблицы нет ключа.",
                    "duplicate_key":"Идентификаторы повторяются.",
                    "invalid_key":"Ключ неполный или содержит разные типы данных.",
                    "ambiguous_key":"Несколько полей подходят на роль ключа.",
                    "incomplete":"Есть пустые ссылки.",
                    "no_values":"Нет значений для сверки.",
                    "unmatched":"Некоторые ссылки ведут на отсутствующие записи.",
                    "key_mismatch":"Типы ключей не совпадают.",
                }
                detail+=" "+reasons.get(ev["reason"],"Требуется сверка ключей и полноты данных.")
            yield _card(edge["id"],name,"Связь полей",detail,origin,edge["status"],
                        revision=rev,reviewable=active)


def _methods():
    from . import assignment
    for key,w in roster.WORK_TYPES.items():
        examples=[]
        for p in w.roles:
            profile=roster.profile(p,key)
            title=responsibility.describe(responsibility.for_profile(p))["title"]
            examples.append(f'{title} · {profile.title} → {roster.ROSTER[assignment.reviewer(key, p)].title}')
        yield _card("work:"+key,w.subject,"Правило назначения",w.deliverable+". "+w.restriction,
                    "roy_team.json · "+key+" · "+w.skill,examples=examples,
                    aliases=(*w.operations,*w.roles,*(t for p in w.roles for t in roster.profile(p,key).tools)))
    for k in responsibility.KEYS:
        group=responsibility.describe(k)
        profiles=[roster.ROSTER[p].title for p in roster.ROSTER if responsibility.for_profile(p)==k]
        yield _card("role:"+k,group["title"],"Роль",group["mission"],"roy_team.json · "+k,
                    examples=profiles,aliases=profiles)


def _results(data,graph,experience):
    from . import scene_atlas
    names={r["id"]:r["label"] for r in data.get("catalog",()) if scene_atlas.label_ok(r.get("label",""))}
    for key,count in graph["counts"].items():
        m=graph["evidence"]["metrics"][key]
        title=f'{_METRIC_NAMES[key]} · {count}'
        examples=[names.get(i,"Без названия") for i in m["objects"][:5]]
        yield _card("metric:"+key,title,"Показатель",m["definition"],m["source"],
                    examples=examples,aliases=roster._TEAM["metrics"][key]["aliases"])
    yield _card("final","Принято владельцем · нет данных","Приёмка",
                "В этом журнале фиксируется готовность к проверке. Для итоговой приёмки нужно отдельное решение.",
                "finished.decision","unresolved",aliases=("готово готовые завершены приняты принято утверждено",))
    for item in experience.get("categories",[]):
        title=_ISSUE.get(item["code"])
        if title:
            detail=(f'Объектов с замечанием {item["observed"]}. При повторной проверке снято '
                    f'{item["cleared"]}, осталось {item["unchanged"]}, появилось {item["introduced"]}.')
            yield _card("issue:"+item["code"],title,"Опыт · "+_STATES.get(item["state"],"Наблюдение"),
                        detail,"Проверки версий · "+item["code"],aliases=("дефекты ошибки навык обучение",))
    for r in reversed(graph["current"]):
        if r["id"] not in names:
            continue
        ready=r["id"] in graph["evidence"]["metrics"]["review"]["objects"]
        returned=r.get("rejected") or r.get("decision")=="return"
        status="На доработке" if returned else "К проверке" if ready else "Сведения неполны"
        sha=r.get("receipt_sha256")
        reason=sorted({_ISSUE[k] for k in (*r.get("issues",()),*r.get("skill_findings",())) if k in _ISSUE})
        yield _card("result:"+digest(r["id"])[:24],names[r["id"]],"Объект",status,
                    "review.json · "+sha[:12] if _valid(sha) else "Нет квитанции",
                    "checked" if _valid(sha) else "unresolved",examples=reason)


def compile_view(project,goal,data,steps):
    from . import scene_experience
    tables=directory()
    rows,graph=_project(data,steps)
    tables.update(rows)
    catalog=semantic_catalog.compile_catalog(project,tables)
    experience=scene_experience.summary(data) if data and (data.get("team") or {}).get("skills") else {}
    cards=[]
    if graph:
        cards.extend(_results(data,graph,experience))
    cards.extend(_links(catalog,tables,(project,goal)))
    cards.extend(_methods())
    for item in catalog["concepts"]:
        name=item["source"]
        fields=[col["name"] for col in item["columns"]]
        cards.append(_card(item["id"],_TABLE[name],"Понятие",f'Строк {item["evidence"]["rows"]}. '
                           +'Поля · '+", ".join(fields),name,"draft",aliases=item["aliases"]))
    totals=dict(concepts=len(catalog["concepts"]),links=len(catalog["relationships"]),
                unresolved=len(catalog["unresolved"]),metrics=len(graph["counts"]) if graph else 0)
    return dict(project=project,goal=goal,revision=digest([project,goal,tables,cards]),totals=totals,
                experience=experience,cards=cards)


def search(view,query,decisions):
    """A search result describes data. It cannot grant capabilities or execute text."""
    words=semantics.terms(query)
    asking_acceptance=any(row["id"]=="final" and words & semantics.terms(" ".join(row["_aliases"]))
                          for row in view["cards"])
    found=[]
    for row in view["cards"]:
        title=semantics.terms(row["title"])
        tags=semantics.terms(" ".join(row["_aliases"]))
        context=semantics.terms(" ".join((row["kind"],row["detail"],row["source"],*row["examples"])))
        score=6*len(words & title)+4*len(words & tags)+len(words & context)
        if asking_acceptance:
            if row["id"] in {"final","metric:review","metric:returned"}:
                score+={"final":30,"metric:review":20,"metric:returned":10}[row["id"]]
            elif row["kind"]!="Объект":
                continue
        if query.strip() and not score:
            continue
        card={k:v for k,v in row.items() if not k.startswith("_")}
        if card["reviewable"]:
            card["state"]=decisions.get((card["id"],card["revision"]),"draft")
        found.append((score,card))
    if words:
        found.sort(key=lambda pair:-pair[0])
    else:
        def priority(pair):
            card=pair[1]
            return {"metric":0,"final":1,"issue":2,"link":3,"result":4,"role":5}.get(card["id"].partition(":")[0],6)
        found.sort(key=priority)
    limit=18
    return dict(view,cards=[c for _,c in found[:limit]],more=max(0,len(found)-limit))
