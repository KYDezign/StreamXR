"""Transfer only independently reproduced corrections from the current workshop.

The local record contains digests. Only fixed advice reaches the next task.
The reviewer may nominate a module, but cannot certify the effect of an edit.
"""
import math
import time
import re

from . import workshop_code


_LESSONS = {
    "material": "Выбирай материал из палитры и проверяй его точное обозначение до сборки.",
    "axis": "Проверь длину каждой оси и последовательных отрезков после раскрытия повторов.",
    "path": "Проверь направление соседних отрезков, исключи разворот по той же оси.",
    "size": "Проверь размеры и допустимые диапазоны параметров каждого вызова после вычислений.",
    "envelope": "Сверяй крайние точки с границей задания с учётом радиусов и половины габаритов.",
    "arguments": "Сопоставь порядок, число и имена аргументов с сигнатурой выбранной функции.",
    "budget": "Посчитай суммарную сложность с учётом вложенных повторов и составных деталей.",
    "syntax": "До сборки проверь синтаксис функции, имена локальных переменных и арифметику.",
    "readback": "Проверь границы узла после открытия сцены. После локальной правки повтори измерение и сравни соседние узлы.",
}
_DIAGNOSTICS = {
    "неизвестный материал": "material",
    "нулевая или слишком короткая ось": "axis",
    "обратный ход трубы": "path",
    "нужно R > r": "size",
    "проверь границы X ±160, Y ±120, Z 0..140 с учётом размеров": "envelope",
    "лишние аргументы": "arguments",
    "неизвестный или повторный аргумент": "arguments",
    "нужна тройка чисел": "arguments",
    "вызов вне списка примитивов": "arguments",
    "превышен бюджет геометрии": "budget",
    "превышен лимит вычислений": "budget",
    "слишком много вызовов": "budget",
    "проверь синтаксис layout и арифметику": "syntax",
    "нужна одна def layout():": "syntax",
    "нужна def layout(): без параметров и декораторов": "syntax",
    "неизвестная локальная переменная": "syntax",
}
_VIEWS = {"top","front","right","iso"}


def _hash(value):
    return type(value) is str and re.fullmatch("[a-f0-9]{64}",value) is not None


def _signal(attempt):
    from .workshop import digest
    src = attempt.get("rejected")
    if type(src) is not str or len(src)>8000 or digest(src)!=attempt.get("sha"):
        return None
    try:
        workshop_code.compile_module(src)
    except ValueError as exc:
        reason = str(exc)
        if reason != attempt.get("problem"):
            return None
        if reason.startswith("не хватает аргументов "):
            return "arguments"
        if reason.startswith(("нужно число ","нужно целое число ")):
            return "size"
        return _DIAGNOSTICS.get(reason)
    return None


def _checked(b):
    """Validate the readback receipt already produced by workshop_blender.build."""
    g = b["geometry"]
    modules = g["modules"]
    if (not _hash(g["inputs"]) or not _hash(g["blend"]) or g["blend"]!=b["sha256"]
            or not modules or modules.keys()!=b["hashes"].keys()
            or not all(_hash(h) for h in b["hashes"].values())
            or set(b["views"])!=_VIEWS or not all(_hash(h) for h in b["views"].values())):
        return False
    for field in ("meshes","vertices","faces"):
        counts = [m[field] for m in modules.values()]
        if any(type(n) is not int or n<1 for n in counts) or sum(counts)!=g[field]:
            return False
    for m in modules.values():
        lo,hi = m["bounds"]
        if (not _hash(m["geometry_sha256"]) or len(lo)!=3 or len(hi)!=3
                or not all(type(v) in (float,int) and math.isfinite(v) for v in (*lo,*hi))
                or any(a>b for a,b in zip(lo,hi))):
            return False
    sheets = b["check_sheets"]
    if not all(s["checked"] is True and _hash(s["sha256"]) for s in sheets):
        return False
    labels = {label for s in sheets for label in s["labels"]}
    return {"new "+v for v in _VIEWS} <= labels and b["review"]["module"].strip() in {"NONE",*modules}


def _inside(module):
    # The local design brief in workshop._brief is stricter than the compiler envelope.
    lo,hi = module["bounds"]
    return all(a>=low-.0001 and b<=high+.0001
               for a,b,low,high in zip(lo,hi,(-100,-80,0),(100,80,100)))


def _geometry_fix(before,after,key):
    if (before.get("phase")!=after.get("phase") or before["review"]["module"].strip()!=key
            or before["hashes"].keys()!=after["hashes"].keys()
            or before["sha256"]==after["sha256"]
            or before["geometry"]["inputs"]==after["geometry"]["inputs"]
            or not _checked(before)):
        return False
    labels = {label for s in after["check_sheets"] for label in s["labels"]}
    if not {"old "+v for v in _VIEWS} <= labels:
        return False
    old,new = before["geometry"]["modules"],after["geometry"]["modules"]
    changed = {k for k in old if old[k]["geometry_sha256"]!=new[k]["geometry_sha256"]}
    edited = {k for k in old if before["hashes"][k]!=after["hashes"][k]}
    return changed==edited=={key} and not _inside(old[key]) and _inside(new[key])


def _candidates(w,d):
    from .workshop import digest
    builds = d["builds"]
    if (not builds or d.get("diagnostic") or d.get("repair") or d.get("next")
            or not _hash(w["history"]) or not _checked(builds[-1])):
        return
    latest = {b.get("phase",0):i for i,b in enumerate(builds)}
    for phase,index in latest.items():
        b = builds[index]
        keys = d["configurations"][phase]["modules"] if d.get("configurations") else b["hashes"]
        if (not _checked(b) or b["hashes"]!={k:d["code"][k]["hash"] for k in keys}
                or b["signature"]!=workshop_code.model_structure({k:d["code"][k]["code"] for k in keys})):
            return
    if d.get("configurations") and set(latest)!=set(range(len(d["configurations"]))):
        return
    for key,item in d["code"].items():
        # A phase can cover only a subset. Check every phase that still uses this
        # module and compare revisions only with their own previous assembly.
        indices = [i for i in latest.values() if key in builds[i]["hashes"]]
        if not indices or any(builds[i]["review"]["module"].strip()==key for i in indices):
            continue
        b = builds[max(indices)]
        normalized = workshop_code.compile_module(item["code"])
        if (digest(normalized)!=item["hash"] or item["hash"]!=b["hashes"][key]
                or workshop_code.structure(normalized)!=item["signature"]):
            continue
        proof = dict(scope=digest([w["history"],item.get("profile",d["profile"]),d["id"],key]),after=item["hash"],
                     inputs=b["geometry"]["inputs"],blend=b["sha256"],
                     mesh=b["geometry"]["modules"][key]["geometry_sha256"])
        for attempt in d.get("attempts",()):
            if attempt.get("module")!=key or attempt.get("sha")==item["hash"]:
                continue
            signal = _signal(attempt)
            if signal:
                yield dict(signal=signal,before=attempt["sha"],**proof)
        for i in indices:
            current = builds[i]
            prior = next((x for x in reversed(builds[:i]) if x.get("phase")==current.get("phase")),None)
            if prior and _geometry_fix(prior,current,key):
                yield dict(proof,signal="readback",before=prior["sha256"],
                           inputs=current["geometry"]["inputs"],blend=current["sha256"],
                           mesh=current["geometry"]["modules"][key]["geometry_sha256"])


def learn(w: dict,d: dict):
    """Record the first verified example per rule. Missing proof yields no advice."""
    try:
        candidates = list(_candidates(w,d))
        existing = w.get("verified_lessons",[])
        seen = {row["signal"] for row in existing}
        if type(existing) is not list or type(w["lessons"]) is not list:
            return 0
    except (ValueError,TypeError,AttributeError,KeyError,OverflowError,IndexError):
        return 0
    added = 0
    for proof in candidates:
        signal = proof["signal"]
        if signal in seen or len(existing)>=len(_LESSONS):
            continue
        seen.add(signal)
        existing.append(dict(proof,stamp=int(time.time())))
        w["verified_lessons"] = existing
        advice = _LESSONS[signal]
        if advice not in w["lessons"]:
            w["lessons"].append(advice)
        added += 1
    return added
