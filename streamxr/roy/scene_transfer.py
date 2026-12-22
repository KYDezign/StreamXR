"""Reuse a confirmed defect category, never an example's text, dimensions or identity.

All traces refer to an existing skill revision and an independently reopened result.
A trace says which instructions were supplied. It cannot certify learning or acceptance.
"""
import re

from . import responsibility, scene_plan as plan, scene_skills as skills

# Each concept routes to a different intervention, with a specific observation to request.
# Only these locally defined instructions can enter a subsequent model request.
ROLES = ("analyst", "engineer", "expert")
CUES = {
    "sources": ("Свяжи каждый признак с подписью и первоисточником. Непривязанные виды отдели.",
                "Не достраивай неизвестное по соседним примерам. В note отдели допущения.",
                "Сверь привязку признаков к источникам. Макеты не подтверждают оригинал."),
    "angles": ("Сопоставь контур сверху и профиль сбоку по общим ориентирам.",
               "Проверь пропорции в плане и профиле. Укажи недостающий вид.",
               "Сопоставь верхний и боковой виды с разными кадрами исходного объекта."),
    "supports": ("Назначь каждому пролёту точки опирания и один ответственный модуль.",
                 "Сверь низ пролёта с верхом опоры, проверь опирание до земли.",
                 "Осмотри оба торца и боковой вид на просвет под основанием."),
    "overlap": ("Распредели общие детали между модулями без двойного владения.",
                "Сверь объёмы с completed с учётом поворота. Касание не требует дублирования.",
                "Сопоставь план и боковой вид в местах стыков. Проверь взаимное проникновение."),
    "joint": ("Укажи хозяина каждого стыка и единую отметку в смежных заданиях.",
              "Увяжи концы с соседними модулями по высоте и плану без зазоров и наложений.",
              "Сверь контакты на двух взаимно перпендикулярных видах."),
    "geometry": ("Для силуэта задай контрольные признаки в двух проекциях.",
                 "Сверь силуэт с текущими снимками до добавления малых деталей.",
                 "Укажи конкретный расходящийся контур и исправляемый модуль."),
    "footprint": ("Задай границы модулей с учётом крайних экземпляров.",
                  "Сверь крайние точки с рамкой после поворота и повторов.",
                  "Проверь целиком внешнюю границу на плане."),
    "round": ("Для круглых элементов задай один диаметр вместо разных поперечников.",
              "У круглых деталей сверь обе поперечные оси до поворота.",
              "Сверь формы сечения с торца."),
    "map": ("Установи ориентацию по карте. Неподтверждённое оставь гипотезой.",
            "Сохрани ориентацию объёмов из плана текущего объекта.",
            "Назови подтверждённые ориентиры верхнего вида на карте."),
    "views": ("Выдели отдельные узнаваемые признаки для каждого вида.",
              "Учитывай видимость характерных признаков с разных сторон.",
              "Отдели похожие виды от дублей. Укажи наблюдения отдельно по каждому виду."),
    "isolated": ("Сверь группировку частей по силуэту до детализации.",
                 "Проверь связи между группами по текущим снимкам. Не выдумывай соединения.",
                 "Сверь связность групп по плану и сбоку."),
}
_SEARCH = {"sources":"Различай материалы разных публикаций, используй обозначение объекта.",
           "angles":"В первых запросах охвати вид сверху и сбоку.",
           "map":"Включи общий вид сверху."}


def _causes(rec):
    issues = set(rec.get("issues", ())) | set(rec.get("skill_findings", ()))
    if issues & {"provenance","evidence"}:
        issues.add("sources")
    if "support" in issues:
        issues.add("supports")
    if "structure" in issues and not issues & {"supports","overlap"}:
        issues.add("joint")
    return issues & CUES.keys()


def _bound(data, skill, rec):
    use = skill["uses"].get(rec["folder"], {})
    receipt = rec.get("receipt_sha256")
    return (re.fullmatch("[0-9a-f]{64}", receipt or "") and receipt == use.get("receipt")
            and rec["id"] == use.get("object") and rec.get("method") == data["team"]["version"]
            and rec.get("skill_revision") == skill["version"]
            and rec.get("skill_findings") == use.get("issues"))


def _basis(data, skill):
    """Use only the latest source revision, including receipts written before this feature."""
    source = skill["origin"]
    rec = next((r for r in data["finished"] if r["id"] == source), None)
    if not rec or not _bound(data,skill,rec):
        return None
    if rec.get("decision") == "return" and rec.get("rejected"):
        return rec, None
    if (rec.get("decision") == "review" and not rec.get("rejected") and not _causes(rec)
            and skill["uses"][rec["folder"]].get("eligible")):
        prior = next((r for r in reversed(data.get("superseded", ())) if r["id"] == source
                      and _bound(data,skill,r) and r.get("decision") == "return" and r.get("rejected")), None)
        if prior and prior["sha256"] != rec["sha256"]:
            return prior, rec
    return None


def _proposal(data, skill, target):
    if target["id"] == skill["origin"] or target.get("family") not in plan.FAMILIES:
        return None
    base = next((z for z in data["catalog"] if z["id"] == skill["origin"]), None)
    if not base or base.get("family") not in plan.FAMILIES:
        return None
    basis = _basis(data,skill)
    if not basis:
        return None
    failed, repaired = basis
    codes = _causes(failed)
    # Shape and grouping are family-specific. Evidence and contact tests are universal.
    same = target["family"] == base["family"]
    if not same:
        codes -= {"geometry","isolated"}
    if not codes:
        return None
    return dict(skill=skill["sha256"],source=failed["receipt_sha256"],
                correction=repaired["receipt_sha256"] if repaired else None,
                target=target["id"],same_family=same,codes=[k for k in CUES if k in codes])


def _codes(codes,channel):
    if channel in ("analyst","expert"):
        return codes
    if channel not in {"engineer/form","engineer/support","engineer/links","engineer/detail"}:
        raise ValueError("unexpected transfer stage")
    return [k for k in codes if k in {"supports","overlap","joint","round","footprint"}
            or channel == "engineer/form" or (channel == "engineer/links" and k == "isolated")]


def validate(studio):
    from . import scene_experience
    scene_experience.validate(studio)
    trace=studio.get("transfer")
    if trace is None:
        return
    base=trace["basis"]
    codes=base["codes"]
    if (set(trace)!={"basis","roles"} or set(base)!={"skill","source","correction","target","same_family","codes"}
            or base["target"]!=studio["object"] or base["skill"]!=studio["inspection"]["sha256"]
            or not re.fullmatch("[0-9a-f]{64}",base["source"])
            or base["correction"] is not None and not re.fullmatch("[0-9a-f]{64}",base["correction"])
            or type(base["same_family"]) is not bool or not base["same_family"] and {"isolated","geometry"}&set(codes)
            or not codes or codes!=[k for k in CUES if k in codes]
            or not trace["roles"] or any(not applied or applied!=_codes(codes,key)
                                         for key,applied in trace["roles"].items())):
        raise ValueError("invalid transfer receipt")


def advise(cfg,data,stage,journal=None,slot=None):
    """Amend an already scheduled request, without access to files, tools or a provider."""
    skill = skills.current(cfg,data)
    if not skill:
        return {}
    from . import scene_experience
    target = data["catalog"][data["cursor"]]
    proposal = _proposal(data,skill,target)
    codes = proposal["codes"] if proposal else []
    role = responsibility.stage(stage)["responsibility"]
    if stage == "formulate":
        learned = scene_experience.priority(data,skill,target,"search")
        if learned:
            codes = list(dict.fromkeys([*learned["codes"],*codes]))
        hints = [_SEARCH[k] for k in codes if k in _SEARCH]
        if not hints:
            return {}
        views = ["сверху","сбоку"] if "angles" in codes else ["сверху"] if "map" in codes else []
        return dict(search_lessons=hints, priority_views=views)
    # A resumed pre-inspection studio has no evidence receipt to attach this round to.
    if role != "analyst" and journal.get("inspection",{}).get("sha256") != skill["sha256"]:
        return {}
    channel = role if not slot else role+"/"+slot
    codes = _codes(codes,channel)
    advice = {}
    if codes:
        trace = journal.setdefault("transfer", dict(basis=proposal,roles={}))
        if proposal == trace["basis"]:
            trace["roles"][channel] = codes
            advice["transfer"] = dict(previous_issue="исправлено при повторной сверке" if proposal["correction"]
                                      else "риск по предыдущей проверке, проверить на месте",
                                      cues=[CUES[k][ROLES.index(role)] for k in codes])
        else:
            codes = []  # owner feedback changed while the study was running
    advice.update(scene_experience.advise(data,skill,target,channel,journal,codes))
    return advice


def record(data,skill,rec,studio):
    """Aggregate only receipts, never the model's narrative or an in-flight plan."""
    trace = studio.get("transfer")
    if not trace:
        return
    target = data["catalog"][data["cursor"]]
    if rec["id"]!=target["id"] or trace["basis"]!=_proposal(data,skill,target):
        return
    supplied = {key.split("/")[0] for key in trace["roles"]}
    use = skill["uses"][rec["folder"]]
    use["transfer"] = dict(basis=trace["basis"],complete=set(ROLES)<=supplied)


def summary(data,skill):
    """Same-target comparisons only. No causal inference from a clean first try."""
    counts = dict(applied=0,partial=0,compared=0,cleared=0,persisted=0,new=0,withdrawn=0)
    targets = {z["id"]:z for z in data.get("catalog",[])}
    for rec in data.get("finished",[]):
        use = skill["uses"].get(rec.get("folder"),{})
        trace = use.get("transfer")
        if not trace:
            continue
        target = targets.get(rec["id"])
        if (skill["state"] == "withdrawn" or not target or not _bound(data,skill,rec)
                or trace["basis"] != _proposal(data,skill,target)):
            counts["withdrawn"]+=1
            continue
        if not trace["complete"]:
            counts["partial"]+=1
            continue
        counts["applied"]+=1
        previous = next((r for r in reversed(data.get("superseded",())) if r["id"]==rec["id"]),None)
        if not previous or not _bound(data,skill,previous) or previous["sha256"]==rec["sha256"]:
            continue
        codes = set(trace["basis"]["codes"])
        before, after = _causes(previous) & codes, _causes(rec) & codes
        counts["compared"]+=1
        counts["cleared"]+=len(before-after)
        counts["persisted"]+=len(before & after)
        counts["new"]+=len(after-before)
    return counts
