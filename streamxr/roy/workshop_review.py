"""Main-window decisions on one sealed workshop receipt, never on a preview image."""
import re
import sqlite3

from . import brain, workshop_decision as review


def _candidate(data, draft, latest):
    """Cheap display filter only. decide rechecks every source, file and permission."""
    if (draft.get("repair") or not latest or set(latest) != set(range(len(draft["configurations"])))
            or any(b.get("unresolved") or b["review"]["module"].strip() != "NONE" for b in latest.values())):
        return False
    visual = data["part"]["visual"]
    if not review.vision.map_observed(visual["map"]):
        return False
    refs = draft["refs"]
    views = {k: visual["classification"][k].get("view") for k in refs}
    return any(a == "top" and b in review.vision.ANGLES - {"top"} and refs[i] != refs[j]
               for i, a in views.items() for j, b in views.items())


def choices_for(data):
    """For an already authorised paused goal. No files or model calls on the polling path."""
    try:
        w = data["workshop"]
        report = w["reports"][-1]
        subject, receipt = report["id"], report["receipt_sha256"]
        if (not re.fullmatch(r"part_[0-9]{3,5}", subject)
                or not re.fullmatch("[0-9a-f]{64}", receipt)
                or report.get("needs_review") is not True or w.get("pilot_wait") != receipt
                or receipt in w.get("decisions", {}) or w.get("accepted_receipt")
                or subject != review.atlas.current(data)["id"]):
            return None
        d = w.get("draft") or {}
        if d and d.get("id") != subject:
            return None
        complete = (not report.get("incomplete") and d.get("builds")
                    and not d.get("diagnostic") and not d.get("next"))
        choices = sorted(k for k in d.get("jobs", {})
                         if review._MODULE.fullmatch(k) and (complete or k == d.get("next")))
        choices.append("research")
        if complete:
            choices.append("replan")
            if d.get("configurations") and not d.get("redesign"):
                choices.append("redesign")
            if _candidate(data, d, {b["phase"]: b for b in d["builds"]}):
                choices.append("accept")
        return dict(subject=subject, receipt=receipt, choices=choices)
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return None


def request(db, req):
    if (set(req) != {"action", "project", "goal", "subject", "receipt", "decision", "comment", "confirm"}
            or req["action"] != "workshop_review" or req["confirm"] is not True
            or type(req["project"]) is not str or not re.fullmatch(r"[\w.-]{1,128}", req["project"])
            or type(req["goal"]) is not int or not 1 <= req["goal"] < 2**63 or db.in_transaction):
        raise brain.Unavailable("Нужно подтвердить решение по текущей версии объекта.")
    factory = db.row_factory
    try:
        # decide alone owns the transaction. It validates the paused goal, owner, project,
        # exact subject/receipt and model both before file I/O and under the write lock.
        db.row_factory = sqlite3.Row
        stage = review.decide(db, req["goal"], req["project"], req["subject"], req["receipt"],
                              req["decision"], req["comment"])
        return dict(ok=True, goal=req["goal"], stage=stage, decision=req["decision"])
    except PermissionError:
        raise brain.Unavailable("Проверьте доступ к проекту, выбранную модель и паузу в работе Роя.") from None
    except ValueError as exc:
        if str(exc) in ("short public observation required", "only public visual observations are allowed"):
            raise brain.Unavailable("Опишите замечание одной строкой до 480 знаков без ссылок и личных данных.") from None
        if str(exc) == "insufficient evidence or open corrections":
            raise brain.Unavailable("Принять нельзя. Остались замечания или не хватает подтверждённых видов.") from None
        raise brain.Unavailable("Проверьте последнюю сборку. Версия изменилась или действие недоступно.") from None
    except (OSError, KeyError, TypeError, IndexError, AttributeError, RecursionError):
        raise brain.Unavailable("Не удалось сверить файлы и отчёт этой сборки. Обновите журнал.") from None
    finally:
        db.row_factory = factory
