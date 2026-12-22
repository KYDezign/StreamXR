"""Независимое повторное чтение. Доступ только через проверяющие проект методы Core."""
import hashlib
import json
import re
import time
from uuid import uuid4

from . import editor_readback
from .core import CoreError, _id, _JOB
from .executor import Executor, _BACKLOG, _STATE, _clean, _intent


_LIST = "list_tasks · открытые задачи, до восьми\n"
_EMPTY = "Открытых задач нет."
_ROW = re.compile(r"([\w.-]{1,128}) · (?:открыта|в работе|заблокирована) · (.{1,240})")
_TOKEN = re.compile(r"([#№]?[ \t]*)(\w+(?:[.-]\w+)*)")


def _hash(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _tasks(listing, answer):
    """ID берутся только из первого столбца. Названия задач не добавляют допустимых ID."""
    lines = [] if listing == _EMPTY else listing.splitlines()
    if not listing or len(lines) > 8:
        return None
    ids = set()
    for line in lines:
        match = _ROW.fullmatch(line)
        if not match or not match[2].strip() or _id(match[1]) in ids:
            return None
        ids.add(match[1])
    numeric = any(key.isdecimal() for key in ids)
    mentioned = set()
    for marker, token in _TOKEN.findall(answer):
        if token in ids:
            mentioned.add(token)
        elif (marker.strip() or (numeric and token.isdecimal())
              or (any(c.isdigit() for c in token) and any(c.isalpha() for c in token))):
            return None
    if ids and not mentioned:
        return None
    if not ids and not re.search(r"(?i)\b(?:нет|пуст\w*|отсутствуют|ноль|0)\b", answer):
        return None
    return len(ids)


def observe(core, project_id, step):
    """Сверяет исходные свидетельства и свежий снимок. Записи не подтверждает.

    revision — отпечаток наблюдаемого среза, а не версия хранилища. Счётчик задач
    ограничен срезом Core.backlog. Оценка полноты ответа остаётся за проверяющим.
    """
    try:
        if _id(project_id) != project_id or not isinstance(step, dict):
            return None
        if (step.get("kind") != "action" or not _JOB.fullmatch(step["job"])
                or any(step.get(field, project_id) != project_id for field in ("project", "projectId", "project_id"))):
            return None
        answer, first = step["answer"], step["evidence"]
        if isinstance(first, list):
            first = "\n".join(first)
        if (not isinstance(answer, str) or not answer.strip() or len(answer) > 7900
                or not isinstance(first, str) or not first or len(first) > 7900):
            return None
        if step.get("work_type") in editor_readback.TYPES:
            result = editor_readback.observe(core, project_id, step, first)
            if result is None:
                return None
            result.update(time=int(time.time()), quality="verified", unit="1", dimension="count")
            result["hash"] = _hash([result, project_id, step["job"], answer, first])
            return result
        if step.get("work_type", "") not in ("", "project_status", "backlog") or not Executor.safe_retry(step):
            return None
        text = _intent(step["task"])
        status = step.get("work_type") == "project_status" or _STATE.search(text)
        backlog = step.get("work_type") == "backlog" or _BACKLOG.search(text)
        facts = {}
        value = 1
        if status:
            state = core.status(project_id)
            if (not isinstance(state, dict) or state.get("projectId", project_id) != project_id
                    or state.get("ready") is not True or state.get("actions") is not True
                    or not all(isinstance(state[k], str) and state[k].strip() and state[k].isprintable()
                               for k in ("project", "version", "provider", "model"))):
                return None
            facts["sx_desktop"] = _clean(f"sx_desktop · проект {state['project']} · готов · версия {state['version']}"
                                          f" · {state['provider']} · модель {state['model']}")
        if backlog:
            listing = core.backlog(project_id)
            if not isinstance(listing, str) or not listing or len(listing) > 4096:
                return None
            listing = _clean(listing)
            value = _tasks(listing, answer)
            if value is None:
                return None
            facts["list_tasks"] = _LIST + listing
        if not facts or "\n".join(facts.values()) != first:
            return None
        result = {"id": uuid4().hex, "source": "+".join(facts), "time": int(time.time()),
                  "revision": _hash([project_id, facts]), "quality": "verified",
                  "metric": "visible_tasks" if backlog else "ready_projects",
                  "value": value, "unit": "1", "dimension": "count"}
        result["hash"] = _hash([result, project_id, step["job"], answer, first])
        return result
    except (CoreError, OSError, KeyError, TypeError, ValueError, RecursionError, OverflowError):
        return None
