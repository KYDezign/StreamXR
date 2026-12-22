"""One local, read-only interpretation of the evidence for a single scene job.

Resolve concepts by exact name or declared synonym. A vocabulary entry is data,
never a query or a program. No cross-project lookups or model calls.
"""
from collections import Counter
import re
import unicodedata

from . import roster


_RULES = dict(catalog="unique_catalog", studies="latest_by_method",
              returned="rejected_or_return", review="review_with_receipt")


def _name(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().replace("ё","е").split())


def vocabulary(metrics):
    if set(metrics) != set(_RULES):
        raise ValueError("Неполный перечень показателей.")
    names = {}
    for key, spec in metrics.items():
        if (spec["rule"] != _RULES[key] or spec["unit"] != "объект"
                or (spec["subject"], spec["scope"], spec["key"]) != ("SceneCandidate","goal","id")
                or not spec["source"] or not spec["definition"]):
            raise ValueError("Неизвестный способ расчёта показателя.")
        for alias in (key, spec["title"], *spec["aliases"]):
            name = _name(alias)
            if not name or names.setdefault(name,key) != key:
                raise ValueError("Неоднозначное название показателя.")
    return names


_METRICS = roster._TEAM["metrics"]
_NAMES = vocabulary(_METRICS)


def explain(name):
    key = _NAMES.get(_name(name))
    if not key:
        raise ValueError("Нет такого показателя.")
    return dict(id=key, **{k:v for k,v in _METRICS[key].items() if k != "aliases"})


def _digest(value):
    return isinstance(value,str) and re.fullmatch("[0-9a-fA-F]{64}",value) is not None


def summarize(data):
    """Count once per identity. Keep exclusions visible, never promote review to acceptance."""
    team = data.get("team") or {}
    method = team["version"] if team else None
    ids = Counter(row.get("id") for row in data.get("catalog",[]))
    unique = {key for key, n in ids.items() if isinstance(key,str) and key.strip() and n == 1}
    latest = {}
    ignored = 0
    for row in data.get("finished",[]):
        if method is not None and row.get("method") != method:
            continue
        key = row.get("id")
        if key not in unique:
            ignored += 1
            continue
        latest.pop(key,None)
        latest[key] = row
    returned, review = [], []
    for row in latest.values():
        if row.get("rejected") or row.get("decision") == "return":
            returned.append(row)
        elif (row.get("decision") == "review" and _digest(row.get("receipt_sha256"))
              and _digest(row.get("sha256"))):
            review.append(row)
    counts = dict(catalog=len(unique),studies=len(latest),returned=len(returned),review=len(review))
    # Row identities are for the project-local evidence index only. The desktop receives counts.
    links = dict(catalog=sorted(unique),studies=list(latest),returned=[r["id"] for r in returned],
                 review=[r["id"] for r in review])
    lineage = {k:dict(**explain(k),value=v,objects=links[k]) for k,v in counts.items()}
    return dict(counts=counts,current=list(latest.values()),returned=returned,
                definitions={k:spec["definition"] for k,spec in lineage.items()},
                evidence=dict(method=method,metrics=lineage,excludedRows=sum(ids.values())-len(unique),
                              unlinkedResults=ignored,unverified=len(latest)-len(returned)-len(review)))


def lesson(data,labels):
    if not (data.get("team") or {}).get("skills"):
        return None
    from .scene_skills import overview
    item = overview(data)[-1]
    transfer = item["transfer"]
    return dict(state=item["state"],origin=labels.get(item["origin"],""),version=item["version"],
                applied=item["applied"],transferred=transfer["applied"],compared=transfer["compared"],
                cleared=transfer["cleared"],persisted=transfer["persisted"])
