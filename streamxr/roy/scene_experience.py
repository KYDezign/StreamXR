"""Cross-object inspection memory reduced from a single job's bound observations.

No inference, filesystem access or extra store. Rebuilding the projection invalidates
stale advice immediately. A repeated defect is a reason to check, never a diagnosis.
"""
from collections import Counter
import re

from . import scene_plan as plan, scene_skills as skills, scene_transfer as transfer


_VERSION = "inspection-memory-v1"
_GENERIC = {"angles", "sources", "views", "map"}
_LIMIT = 3  # Additional checks per stage, not additional model calls.


def _hash(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value) is not None


def _observations(data, skill):
    """Use at most one current receipt per object and the immediately preceding revision."""
    team = data.get("team") or {}
    if (not skill or skill.get("state") not in {"trial","active"}
            or skill.get("origin") != team.get("base_id") or not skill.get("replay",{}).get("passed")
            or not _hash(skill.get("sha256")) or skill["sha256"] != skills._identity(skill)):
        return []
    catalog = data.get("catalog",[])
    current = data.get("finished",[])
    families = {r["id"]:r.get("family") for r in catalog}
    keys = Counter(r["id"] for r in catalog)
    objects = Counter(r["id"] for r in current)
    receipts = Counter(r.get("receipt_sha256") for r in current)
    revisions = Counter(r.get("sha256") for r in current)
    previous = {r["id"]:r for r in data.get("superseded",[])}

    def usable(row):
        return (row.get("folder") and _hash(row.get("sha256")) and _hash(row.get("receipt_sha256"))
                and row.get("decision") in {"return","review"}
                and bool(row.get("rejected")) == (row["decision"] == "return")
                and transfer._bound(data,skill,row)
                and (row["decision"] == "return" or skill["uses"][row["folder"]].get("eligible") is True))

    result = []
    for row in current:
        key = row["id"]
        family = families.get(key)
        if (keys[key] != 1 or objects[key] != 1 or family not in plan.FAMILIES or not usable(row)
                or receipts[row["receipt_sha256"]] != 1 or revisions[row["sha256"]] != 1):
            continue
        prior = previous.get(key)
        if (not prior or not usable(prior) or prior["sha256"] == row["sha256"]
                or receipts[prior["receipt_sha256"]] or revisions[prior["sha256"]]):
            prior = None
        exposure = skill["uses"][row["folder"]].get("experience",{})
        if not exposure or exposure.get("studio") != row.get("studio_sha256") or not _hash(exposure.get("studio")):
            exposure = {}
        result.append(dict(key=key,family=family,receipt=row["receipt_sha256"],exposure=exposure,
                           now=transfer._causes(row),
                           before=transfer._causes(prior) if prior else None,
                           prior=prior["receipt_sha256"] if prior else None))
    return result


def _category(rows, code):
    seen = [r for r in rows if code in r["now"]]
    compared = [r for r in rows if r["before"] is not None]
    unchanged = sum(code in r["before"] and code in r["now"] for r in compared)
    cleared = sum(code in r["before"] and code not in r["now"] for r in compared)
    introduced = sum(code not in r["before"] and code in r["now"] for r in compared)
    families = Counter(r["family"] for r in seen)
    # A regression removes the extra advice for this population. The original
    # inspection checks always run, even while the optional priority is suspended.
    recurring = len(seen) >= 2 and (code in _GENERIC or any(n >= 2 for n in families.values()))
    state = ("withdrawn" if introduced else "recurring" if recurring else
             "watch" if seen else "resolved" if cleared else None)
    if state:
        return dict(code=code,observed=len(seen),unchanged=unchanged,cleared=cleared,
                    introduced=introduced,families=sorted(families),state=state)


def summary(data):
    """Read-only counts. No labels, paths, prompts, arbitrary strings or project IDs."""
    revisions = (data.get("team") or {}).get("skills",[])
    rows = _observations(data,revisions[-1]) if revisions else []
    categories = [item for k in transfer.CUES if (item := _category(rows,k))]
    return dict(objects=len(rows),compared=sum(r["before"] is not None for r in rows),
                advised=sum(r["exposure"].get("complete") is True for r in rows),
                partial=sum(r["exposure"].get("complete") is False for r in rows),
                recurring=sum(c["state"]=="recurring" for c in categories),
                withdrawn=sum(c["state"]=="withdrawn" for c in categories),categories=categories)


def priority(data,skill,target,channel):
    """Rank by same-family recurrence first. Only source checks may span families."""
    family = target.get("family")
    if (family not in plan.FAMILIES or
            sum(z.get("id")==target["id"] for z in data["catalog"]) != 1):
        return None
    rows = [r for r in _observations(data,skill) if r["key"]!=target["id"]]
    if len(rows)<2:
        return None
    local = [r for r in rows if r["family"]==family]
    candidates = []
    keys = transfer._SEARCH if channel=="search" else transfer._codes(list(transfer.CUES),channel)
    for code in keys:
        if any(r["before"] is not None and code in r["now"] - r["before"] for r in rows):
            continue
        pool = rows if code in _GENERIC else local
        stats = _category(pool,code)
        if not stats or stats["state"]!="recurring":
            continue
        local_count = sum(code in r["now"] for r in local)
        candidates.append((local_count,stats["observed"],stats["unchanged"],code))
    winners = sorted(candidates,reverse=True)[:_LIMIT]
    if not winners:
        return None
    codes = [item[-1] for item in winners]
    evidence = sorted((r["receipt"],r["prior"],r["family"],sorted(r["now"]),
                       sorted(r["before"]) if r["before"] is not None else None) for r in rows
                      if r["family"]==family or _GENERIC.intersection(codes))
    return dict(codes=codes,counts=[item[1] for item in winners],
                fingerprint=skills.digest([_VERSION,skill["sha256"],target["id"],family,channel,evidence]))


def advise(data,skill,target,channel,studio,base_codes=()):
    """Attach a bounded, typed intervention to an existing model request."""
    selection = priority(data,skill,target,channel)
    if not selection:
        return {}
    log = studio.setdefault("experience",dict(version=_VERSION,skill=skill["sha256"],
                                               target=target["id"],roles={}))
    if log["skill"]!=skill["sha256"] or log["target"]!=target["id"]:
        raise ValueError("experience scope")
    log["roles"][channel] = selection
    role = transfer.ROLES.index(channel.split("/")[0])
    # The source lesson may already cover some categories. Add each cue only once.
    return dict(experience=dict(
        instruction="Проверь повторяющиеся риски на текущем объекте. Числа отражают число других объектов с замечанием.",
        risks=dict(zip(selection["codes"],selection["counts"])),
        cues=[transfer.CUES[k][role] for k in selection["codes"] if k not in base_codes]))


def record(data,skill,rec,studio):
    """Count delivery only after independent verification and only for the observed revision."""
    if "experience" not in studio:
        return
    validate(studio)
    log = studio["experience"]
    target = data["catalog"][data["cursor"]]
    if (target["id"]!=rec["id"] or log["target"]!=target["id"] or log["skill"]!=skill["sha256"]
            or not _hash(studio.get("sha256")) or rec.get("studio_sha256")!=studio["sha256"]
            or not transfer._bound(data,skill,rec)):
        return
    channels = [k for k,item in log["roles"].items() if item==priority(data,skill,target,k)]
    if not channels:
        return
    roles = {k.split("/")[0] for k in channels}
    skill["uses"][rec["folder"]]["experience"] = dict(studio=studio["sha256"],
        complete=set(transfer.ROLES)<=roles,channels=sorted(channels))


def validate(studio):
    if "experience" not in studio:
        return
    log = studio["experience"]
    if (set(log)!={"version","skill","target","roles"} or log["version"]!=_VERSION
            or not _hash(log["skill"]) or log["skill"]!=studio.get("inspection",{}).get("sha256")
            or log["target"]!=studio["object"] or not isinstance(log["roles"],dict) or not log["roles"]):
        raise ValueError("experience binding")
    for channel,selection in log["roles"].items():
        codes,counts = selection["codes"],selection["counts"]
        if (set(selection)!={"codes","counts","fingerprint"} or not _hash(selection["fingerprint"])
                or not isinstance(codes,list) or not isinstance(counts,list)
                or not 1<=len(codes)<=_LIMIT or len(codes)!=len(counts)
                or len(set(codes))!=len(codes)
                or not set(codes)<=set(transfer._codes(list(transfer.CUES),channel))
                or not all(type(n) is int and n>=2 for n in counts)):
            raise ValueError("experience advice")
