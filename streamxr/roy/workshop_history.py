"""Owner journal for one object. No free-form model responses or filesystem access."""
import re

from . import knowledge_graph, workshop_feedback


def _module(key):
    return key if isinstance(key,str) and re.fullmatch(r"m(?:0[1-9]|1[0-2])",key) else ""


# Names are composed from a closed vocabulary, never from free-form instructions.
_PARTS = (
    (r"боков\w* панел", "Боковые панели"), (r"панел", "Панели"),
    (r"колонн|башн", "Колонны"), (r"каркас|рам[аыоуе]|ферм", "Каркасы"),
    (r"охладител|вентилятор|аво\b", "Охлаждение"),
    (r"обвязк|трубопровод|труб[аыоуе]", "Трубопроводы"),
    (r"печ[иьеа]|нагревател", "Печи"), (r"насос", "Насосы"),
    (r"эстакад", "Эстакады"), (r"лестниц|марш[аи]", "Лестницы"),
    (r"огражден|перил", "Ограждения"), (r"настил|площадк", "Площадки"),
    (r"емкост|резервуар|сосуд", "Ёмкости"), (r"теплообмен", "Теплообменники"),
    (r"аппарат", "Аппараты"), (r"опор|стойк", "Опоры"),
    (r"фундамент|основани", "Основание"), (r"здани|корпус", "Корпуса"),
)


def _heading(task, key):
    heading = re.split(r"[.:;!?|\n]",task[:100].casefold().replace("ё","е"),maxsplit=1)[0]
    matches = sorted((m.start(),label) for word,label in _PARTS
                     if (m:=re.search(r"\b(?:"+word+")",heading)))
    if not matches:
        return key
    first = matches[0][1]
    second = next((name for _,name in matches[1:] if not (first=="Боковые панели" and name=="Панели")),"")
    return first+(" и "+second.lower() if second else "")


def _failures(draft):
    from .workshop import digest
    failed = draft.get("attempts",[])
    rows = []
    for item in reversed(failed[-12:]):
        problem = item.get("problem")
        if problem not in workshop_feedback._DIAGNOSTICS and problem!="изменение не затронуло геометрию":
            problem = "Код не прошёл проверку" if "rejected" in item else "Модуль возвращён при сборке"
        src = item.get("rejected")
        key = item.get("sha") if isinstance(src,str) and len(src)<=8000 and digest(src)==item.get("sha") else ""
        rows.append(dict(module=_module(item.get("module")),observation=problem,hash=key))
    return rows


def _stamps(db, goal, entries):
    # The scene worker names the build folder run-<token> and commits its .ok log
    # with that same token. Revisions cannot be dated by the newest event of the goal.
    if db is None or not entries:
        return {}
    tokens = [b["run"][4:] for _,b in entries]
    placeholders = ",".join("?" for _ in tokens)
    rows = db.execute(f"""SELECT job,MAX(stamp),MAX(rowid) FROM goal_log
        WHERE goal=? AND event='scene.integrate.ok' AND job IN ({placeholders})
        GROUP BY job HAVING COUNT(*)=1""", (goal,*tokens))
    return {"run-"+token:(stamp,n) for token,stamp,n in rows}


def _mesh_ids(b):
    modules = b.get("geometry",{}).get("modules",{})
    if not modules or any(not _module(k) or not knowledge_graph._digest(m.get("geometry_sha256"))
                          for k,m in modules.items()):
        return {}
    return {k:m["geometry_sha256"] for k,m in modules.items()}


def _observation(current, prior, meshes):
    parts = []
    modules = current.get("geometry",{}).get("modules",{})
    if modules:
        parts.append(f"Модулей в сцене · {len(modules)}")
    if prior and meshes and prior.keys()==meshes.keys():
        changed = sorted(k for k in meshes if meshes[k]!=prior[k])
        parts.append("Изменены " + ", ".join(changed) if changed else "Геометрия модулей без изменений")
    return ". ".join(parts) or "Сохранены четыре проекции"


def details(db, view, draft, entries, builds, archived):
    """Use exactly the versions in the preview selector, including archived drafts."""
    stamps = _stamps(db,view.get("id"),entries)
    indexed = {b["run"]:b for b in builds if b.get("run")}
    events = {event["id"]:event for event in view.get("events",[])}
    history, prior = [], {}
    for meta, drawing in reversed(entries):
        run, digest = drawing["run"], drawing["sha256"]
        if not knowledge_graph._digest(digest):
            continue
        row = indexed.get(run,{})
        if row.get("sha256") != digest:
            row = {}
        stamp, log_row = stamps.get(run,(0,0))
        phase = meta["phase"]
        target = drawing.get("review",{}).get("module","").strip()
        module = _module(target)
        verdict = ("На доработке" if meta["rework"] else
                   "Правка не назначена" if target=="NONE" else "Без рецензии")
        meshes = _mesh_ids(row)
        observation = _observation(row,prior.get(phase),meshes)
        prior[phase] = meshes
        history.append(dict(version=meta["version"],revision=meta["revision"],phase=phase,run=run,
                            verdict=verdict,module=module,observation=observation,hash=digest,
                            file="result.blend",stamp=stamp,logRow=log_row))
        if log_row in events:
            events[log_row].update(label=f'Сборка №{meta["version"]} · result.blend',detail="SHA-256 · "+digest[:12])
    view.update(history=history[::-1],buildCount=len(builds)+archived,
                failedAttempts=len(draft.get("attempts",[])),failures=_failures(draft))
    view["modulesInfo"] = [dict(id=key,name=_heading(job.get("task",""),key))
                           for key,job in draft.get("jobs",{}).items() if _module(key)]
    for key,number in (("history",view["buildCount"]),("previews",view["buildCount"]),
                       ("failures",view["failedAttempts"])):
        if number>len(view[key]):
            view.setdefault("omitted",{})[key] = number-len(view[key])
