"""Private, versioned Blender inspection skills. The model selects methods, never issues code."""
from . import roster, scene_plan as plan, scene_rows, scene_visual as vision

# One catalogue of deterministic checks. Only codes pass from the example into a different study.
RULES={
    "provenance":"Отделить исходные фотографии и кадры от макетов, проверить атрибуцию и повторы.",
    "angles":"Отметить пробел, если нет вида сверху и второго независимого ракурса объекта.",
    "supports":"Проверить опирание до земли, оторванные соединения вернуть на доработку.",
    "overlap":"Сверить пересечения и дубли между модулями до рендера.",
    "footprint":"Сверить общий габарит с заданием с учётом поворотов и всех экземпляров.",
    "round":"Проверить круговые сечения, которые при отрисовке могут потерять свой размер.",
    "views":"Открыть все шесть видов, исключить одинаковые снимки под разными названиями.",
}
PHASES=("evidence","geometry","render")
BY_PHASE={"evidence":("provenance","angles"),"geometry":("supports","overlap","footprint","round"),
          "render":("views",)}
VERSION="inspection-v1"


def digest(x):
    from .scene_team import digest as encode
    return encode(x)


def scope(cfg,data):
    work=roster.WORK_TYPES["blender_model"]
    return digest([VERSION,scene_rows.VERSION,vision.VERSION,cfg["project"],cfg["id"],data["team"]["base_id"],
                   plan.selection(cfg),work.skill,work.roles,work.other_reviewers,RULES])


def evidence(p):
    classes=p["visual"]["classification"]
    return [(r["sha256"],classes[r["id"]]["view"],bool(r.get("source")))
            for r in p["photos"]+p["video"]["frames"] if classes[r["id"]]["kind"]=="candidate"]


def diagnose(phase,sample,codes):
    """Pure checks on a copy or on decoded inputs. Never writes to an editor or alters evidence."""
    errors={}
    if phase=="evidence":
        if not sample or not all(a and c for a,b,c in sample) or len({a for a,b,c in sample})!=len(sample):
            errors["provenance"]="Не хватает атрибуции или есть дубли."
        if not any(a!=x and v=="top" and y!="top" and y in vision.ANGLES
                   for a,v,_ in sample for x,y,_ in sample):
            errors["angles"]="Не подтверждены два разных ракурса с видом сверху."
    elif phase=="geometry":
        from .scene_geometry_check import inspect_modules
        for issue in inspect_modules(sample):
            errors.setdefault("overlap" if "пересеч" in issue or "дубль" in issue else "supports",issue)
        for k,items in sample.items():
            for i,r in enumerate(items,1):
                tag=f"{k} #{i}"
                w,d,h=r["w"],r["d"],r["h"]
                if ((r["kind"] in ("tower","column","tank","stack","cooler") and abs(w-d)>.001)
                        or (r["kind"]=="pipe" and abs(d-h)>.001)):
                    errors.setdefault("round",tag+" — проверить соответствие сечения.")
                if r["yaw"]%180:w,d=d,w
                if abs(r["x"])+w/2>94 or abs(r["y"])+d/2>56 or r["z"]+h>140:
                    errors.setdefault("footprint",tag+" — выход за локальную рамку задания.")
    elif phase=="render":
        from .scene_acceptance import VIEWS
        if set(sample)!=set(VIEWS) or len(set(sample.values()))!=len(VIEWS):
            errors["views"]="Среди шести ракурсов есть пропуски или дубли."
    else:raise ValueError("unknown inspection phase")
    return {k:errors[k] for k in codes if k in errors}


def _fixtures():
    from .scene_acceptance import VIEWS
    row=dict(kind="box",x=0,y=0,z=0,w=1,d=1,h=2,yaw=0,material="steel")
    control=dict(evidence=[("A","top",True),("B","side",True)],geometry={"form":[row]},
                 render={v:str(i) for i,v in enumerate(VIEWS)})
    faults=dict(provenance=[("A","top",False),("B","side",True)],
                angles=[("A","side",True),("B","side",True)],
                supports={"form":[dict(row,z=3)]},overlap={"form":[row,dict(row)]},
                footprint={"form":[dict(row,x=94)]},round={"form":[dict(row,kind="tank",d=3)]},
                views={v:"same" for v in VIEWS})
    return control,faults


def replay(codes):
    """Paired dry replay measures the optional checker alone, never assumes a better model."""
    clean,faults=_fixtures()
    if (not 4<=len(codes)<=len(RULES) or len(set(codes))!=len(codes)
            or not set(codes)<=RULES.keys() or not {"views","angles"}<=set(codes)
            or not set(codes).intersection(BY_PHASE["geometry"])):raise ValueError("skill codes")
    baseline=detected=false_alarms=0
    for phase,options in BY_PHASE.items():
        false_alarms+=len(diagnose(phase,clean[phase],codes))
        for code in options:
            if code not in codes:continue
            baseline+=int(code in diagnose(phase,faults[code],()))
            detected+=int(code in diagnose(phase,faults[code],codes))
    return dict(control=baseline,detected=detected,total=len(codes),false_alarms=false_alarms,
                passed=detected==len(codes) and not false_alarms and detected>baseline)


def _identity(s):
    return digest({k:s[k] for k in ("scope","version","origin","codes","input","replay","sheets")})


def enabled(cfg,data):
    return bool(data.get("team",{}).get("base_id") and cfg.get("project") and cfg.get("id")
                and data["team"].get("codec")==scene_rows.VERSION and vision.enabled(cfg))


def current(cfg,data):
    if not enabled(cfg,data):return None
    team=data["team"]
    for s in reversed(team.get("skills",[])):
        if s["state"] not in ("trial","active"):continue
        if (s["scope"]!=scope(cfg,data) or s["sha256"]!=_identity(s)
                or s["replay"]!=replay(s["codes"]) or not s["replay"]["passed"]):
            s.update(state="withdrawn",reason="changed_contract")
            continue
        return s


def needs_lesson(cfg,data):
    if not enabled(cfg,data):return False
    return (data["catalog"][data["cursor"]]["id"]==data["team"]["base_id"] and
            current(cfg,data) is None and len(data["team"].get("skills",[]))<4)


def teach(cfg,data,check):
    """One owner-selected inference on the actual example. Ignore all free text outside this job."""
    from . import scene_team
    scene_team.require(cfg,data)
    if not needs_lesson(cfg,data):return "briefing"
    check()
    p=data["part"]
    z=data["catalog"][data["cursor"]]
    if p["visual"]["method"]!=vision.VERSION or not p["visual"]["sheets"]:raise ValueError("skill inputs")
    sheets=vision.sheets(cfg,data)
    revisions=data["team"].setdefault("skills",[])
    context=dict(object=z,observations=vision.findings(p),checks=RULES,prior_fault=data.get("correction",""),
                 history=[s.get("reason","") for s in revisions],quality=scene_team.acceptance.guidance(data,z["id"]))
    out=plan.request(
        "Ты методист Роя. Визуально сравни исходные материалы и предыдущие макеты. "
        "Составь переносимый навык проверки по этому примеру. В selection запиши 4–7 разных ключей checks "
        "в порядке важности через пробел. Обязательны angles, views и хотя бы один из supports, overlap, "
        "round, footprint. В why объясни по каким наблюдаемым ошибкам выбрал эти проверки. "
        "При недостатке данных явно укажи это. Запрещены команды, ссылки и утверждения о совпадении.",
        context,dict(selection=130,why=620),3600,images=sheets)
    check()
    codes=out["selection"].replace(","," ").split()
    tests=replay(codes)
    entry=dict(scope=scope(cfg,data),version=len(revisions)+1,origin=z["id"],input=digest(context),
               sheets=[s.receipt() for s in sheets],codes=codes,replay=tests,why=out["why"],
               state="trial" if tests["passed"] else "withdrawn",uses={})
    entry["sha256"]=_identity(entry)
    revisions.append(entry)
    data.pop("correction",None)
    return "briefing"

def brief(cfg,data):
    skill=current(cfg,data)
    if not skill:return {}
    return {"method":[RULES[k] for k in skill["codes"]],
            "gaps":diagnose("evidence",evidence(data["part"]),skill["codes"])}


def check_phase(cfg,data,phase,sample):
    skill=current(cfg,data)
    if not skill:return {}
    p=data["part"]
    proof=p["studio"].setdefault("inspection",dict(version=skill["version"],
        sha256=skill["sha256"],codes=skill["codes"],checks={}))
    if proof["sha256"]!=skill["sha256"]:raise ValueError("inspection changed during study")
    issues=diagnose(phase,sample,proof["codes"])
    proof["checks"][phase]={"input":digest(sample),"issues":issues}
    return issues


def rendered(hashes):
    from .scene_acceptance import VIEWS
    return {k:hashes[k+".png"] for k in VIEWS}


def validate(doc,groups):
    proof=doc["studio"].get("inspection")
    if not proof:return
    if not replay(proof["codes"])["passed"]:raise ValueError("skill control failed")
    samples={"evidence":evidence(doc),"geometry":groups,"render":rendered(doc["hashes"])}
    expected={k:dict(input=digest(x),issues=diagnose(k,x,proof["codes"])) for k,x in samples.items()}
    if expected!=proof["checks"]:raise ValueError("skill observation differs")


def record(cfg,data,p):
    """Measure only a reopened revision, never promote art or publish a study."""
    skill=current(cfg,data)
    proof=p["studio"].get("inspection")
    if not proof or not skill:return
    r=data["finished"][-1]
    if proof["sha256"]!=skill["sha256"] or not r.get("receipt_sha256"):
        raise ValueError("missing inspection receipt")
    codes=proof["codes"]
    passed=not r.get("rejected") and r.get("decision")=="review"
    issues=sorted({code for sample in proof["checks"].values() for code in sample["issues"]})
    r["skill_revision"]=skill["version"]
    r["skill_findings"]=issues
    s=skill["uses"]
    s[r["folder"]]=dict(object=r["id"],receipt=r["receipt_sha256"],issues=issues,
                         checks=len(codes),eligible=passed,repairs=len(p["studio"]["history"]))
    from . import scene_transfer, scene_experience
    scene_transfer.record(data,skill,r,p["studio"])
    scene_experience.record(data,skill,r,p["studio"])
    # Authorisation to *advise*, never to accept a model. Require a second distinct study.
    eligible={row["id"] for row in data["finished"] if row.get("decision")=="review"
        and not row.get("rejected") and s.get(row["folder"],{}).get("receipt")==row.get("receipt_sha256")
        and s.get(row["folder"],{}).get("eligible") and not row.get("skill_findings")}
    if skill["origin"] in eligible and len(eligible)>1:
        skill["state"]="active"
    elif skill["state"]=="active":
        skill.update(state="withdrawn",reason="evidence_revoked")


def feedback(data):
    """Human returns invalidate previous qualifications even after the initial replay."""
    for s in data.get("team",{}).get("skills",[]):
        if s["state"]!="active":continue
        samples={r["id"] for r in data["finished"] if not r.get("rejected") and not r.get("skill_findings")
                 and r.get("decision")=="review" and r.get("receipt_sha256")
                 and s["uses"].get(r["folder"],{}).get("receipt")==r["receipt_sha256"]}
        if s["origin"] not in samples or len(samples)<2:
            s.update(state="withdrawn",reason="evidence_revoked")


def overview(data):
    from . import scene_transfer
    return [dict(transfer=scene_transfer.summary(data,s),version=s["version"],origin=s["origin"],sha256=s["sha256"],state=s["state"],
                 methods=[RULES[k] for k in s["codes"] if k in RULES],test=s["replay"],
                 applied=len({u["object"] for u in s["uses"].values()}),
                 reason=s.get("reason","")) for s in data["team"].get("skills",[])]
