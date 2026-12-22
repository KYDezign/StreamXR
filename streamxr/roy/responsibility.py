"""One assignment vocabulary for planners, execution, evidence and the project journal.

A responsibility describes what is expected. Only an enabled concrete profile with
the necessary grants may execute it. The model never receives the authority to
replace that profile or pick a new provider.
"""
from functools import lru_cache
import hashlib
import json

from . import roster


KEYS = ("coordinator", "analyst", "engineer", "expert")


def index(catalog):
    groups = catalog["responsibilities"]
    if set(groups) != set(KEYS):
        raise ValueError("Неполная команда Роя.")
    result = {}
    for key in KEYS:
        group = groups[key]
        if (not all(isinstance(group.get(k), str) and group[k].strip() for k in ("title", "mission"))
                or not isinstance(group.get("profiles"), list) or not group["profiles"]):
            raise ValueError("Не задана область ответственности.")
        for profile in group["profiles"]:
            if (not isinstance(profile, str) or profile in result or profile not in catalog["roles"]
                    or (profile == "roy") != (key == "coordinator")):
                raise ValueError("Профиль не определён однозначно.")
            result[profile] = key
    if result.keys() != catalog["roles"].keys():
        raise ValueError("Профиль без назначения.")
    return result


_OWNERS = index(roster._TEAM)


def for_profile(profile):
    if not isinstance(profile, str) or profile == "roy-roy":
        raise ValueError("Некорректный профиль.")
    profile = profile.removeprefix("roy-")
    if profile not in _OWNERS:
        raise ValueError("Профиль вне команды.")
    return _OWNERS[profile]


def describe(key):
    item = roster._TEAM["responsibilities"][key]
    return {"title":item["title"], "mission":item["mission"]}


def work_contract(work_type):
    """The graph pins meaning, not only the spelling of a work type."""
    if work_type:
        if work_type not in roster.WORK_TYPES:
            raise ValueError("Неизвестный вид работы.")
        work = roster.WORK_TYPES[work_type]
        subject, result = work.subject_type, work.result_type
        payload = vars(work)
    else:
        # Legacy untyped steps must never silently acquire a new meaning.
        subject = result = "Unspecified"
        payload = {}
    fingerprint = hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True,
                                             separators=(",",":")).encode()).hexdigest()
    return dict(key=work_type or "untyped", subject=subject, result=result, digest=fingerprint)


@lru_cache(maxsize=1)
def _stages():
    result = {}
    for entry in roster._TEAM["scene_contracts"]:
        if (entry["responsibility"] != for_profile(entry["profile"])
                or not all(isinstance(entry[k],str) and entry[k].strip() for k in ("input","output","criterion"))):
            raise ValueError("Нарушена семантика этапа сцены.")
        for stage in entry["stages"]:
            if stage in result:
                raise ValueError("У этапа несколько исполнителей.")
            result[stage] = {k:v for k,v in entry.items() if k != "stages"}
    return result


def stage(name):
    if name not in _stages():
        raise ValueError("Нет проверенной методики для этапа.")
    return dict(_stages()[name])


def stage_guide(name):
    record = stage(name)
    who = describe(record["responsibility"])["title"]
    return (f"Твоя роль в команде — {who}. Этап {record['input']} → {record['output']}. "
            f"{record['criterion']} ")
