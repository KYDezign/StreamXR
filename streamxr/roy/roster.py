"""Справочник назначений. Рекомендации к шагу не выдают прав на вызовы."""
from dataclasses import dataclass, replace
import json
from pathlib import Path
import re


@dataclass(frozen=True)
class Assignment:
    title: str
    result: str
    evidence: str
    skill: str
    tools: tuple[str, ...]
    reviewer: str


def _entry(raw):
    return Assignment(raw["title"], raw["result"], raw["evidence"], raw["skill"],
                      tuple(raw["tools"]), raw["reviewer"])


# Один справочник с десктопным клиентом. Выбор профиля не зависит от названия,
# введённого пользователем, или порядка выдачи реестра.
_TEAM = json.loads((Path(__file__).resolve().parents[2] / "ontology/roy_team.json").read_bytes())
if _TEAM["schema"] != 1:
    raise ValueError("Неизвестный формат справочника Роя.")

ROSTER = {key: _entry(row) for key, row in _TEAM["roles"].items()}
SPECIALTIES = {
    key: tuple((s["legacy_pattern"], _entry(s)) for s in row["specialties"])
    for key, row in _TEAM["roles"].items() if row.get("specialties")
}
GROUPS = tuple((group["title"], tuple(group["members"])) for group in _TEAM["groups"])


@dataclass(frozen=True)
class WorkType:
    """Предмет и результат имеют типы из core_ontology.rs, навык относится к Agent."""

    subject_type: str
    subject: str
    operations: tuple[str, ...]
    result_type: str
    deliverable: str
    skill: str
    roles: tuple[str, ...]
    restriction: str
    other_reviewers: tuple[str, ...]
    instruction: str = ""
    evidence: str = ""
    tools: tuple[str, ...] = ()

    @property
    def group(self) -> str:
        return group_for(self.roles[0])


def group_for(role: str) -> str:
    if role == "roy":
        return _TEAM["coordinator_group"]
    for title, members in GROUPS:
        if role in members:
            return title
    raise ValueError("Неизвестная роль Роя.")


# Операции описывают задачу. Они не являются разрешениями или командами моста.
# Порядок ролей задаёт предпочтение при равной компетенции. Основной проверяющий
# задан в профиле, дополнительные перечислены отдельно для каждого типа работы.
WORK_TYPES = {
    key: WorkType(
        row["subject_type"], row["subject"], tuple(row["operations"]),
        row["result_type"], row["deliverable"], row["skill"], tuple(row["roles"]),
        row["restriction"], tuple(row["other_reviewers"]),
        row.get("instruction", ""), row.get("evidence", ""), tuple(row.get("tools", ())),
    )
    for key, row in _TEAM["work_types"].items()
}


def profile(role: str, work_type: str) -> Assignment:
    """Связь Agent → Skill допускается только для профиля нужной предметной области."""
    if not isinstance(work_type, str) or work_type not in WORK_TYPES:
        raise ValueError("Неизвестный тип работы.")
    work = WORK_TYPES[work_type]
    if role not in work.roles or role not in ROSTER:
        raise ValueError("Роль не назначается на этот тип работы.")
    entry = ROSTER[role]
    if entry.skill != work.skill:
        for _, variant in SPECIALTIES.get(role, ()):
            if variant.skill == work.skill:
                return variant
        raise ValueError("У роли отсутствует требуемая компетенция.")
    return replace(entry, result=work.instruction or entry.result,
                   evidence=work.evidence or entry.evidence, tools=work.tools or entry.tools)


def assignment(role: str, task: str = "", *, work_type: str = "", reviewer: str = "") -> Assignment:
    """Для типизированных шагов входной текст не определяет ни роль, ни методику."""
    if not isinstance(role, str):
        raise ValueError("Неизвестная роль Роя.")
    key = role.removeprefix("roy-")
    if work_type != "":
        entry = profile(key, work_type)
        if reviewer == "":
            from .assignment import reviewer as select_reviewer
            return replace(entry, reviewer=select_reviewer(work_type,key))
        from .assignment import valid_reviewer
        if not valid_reviewer(work_type, key, reviewer):
            raise ValueError("Нужен независимый проверяющий для этого типа работы.")
        return replace(entry, reviewer=reviewer)
    if reviewer != "":
        raise ValueError("Для назначения проверяющего нужен тип работы.")
    # Совместимость со старыми карточками. Уточняется только справка уже выбранной роли.
    entry = ROSTER.get(key)
    if entry is None:
        raise ValueError("Неизвестная роль Роя.")
    for pattern, variant in SPECIALTIES.get(key, ()):
        if re.search(pattern, task, re.I):
            entry = variant
            break
    return entry


def brief(role: str, task: str = "", *, work_type: str = "", reviewer: str = "") -> str:
    entry = assignment(role, task, work_type=work_type, reviewer=reviewer)
    limit = WORK_TYPES[work_type].restriction + " " if work_type else ""
    from . import responsibility
    owner = responsibility.describe(responsibility.for_profile(role))
    return (f"{owner['title']} · {entry.title} · {entry.result}.\n"
            f"Доказательства · {entry.evidence}.\n"
            f"Навык {entry.skill}. Для чтения в СТРИМе при наличии доступа · {', '.join(entry.tools)}.\n"
            f"Проверка → {ROSTER[entry.reviewer].title} ({entry.reviewer}). "
            f"{limit}"
            "Только в рамках шага, проекта и выданных прав. Не вызывай инструменты из локального ответа. "
            "Без внешнего подтверждения не заявляй об изменениях.")


def team() -> str:
    from . import responsibility
    blocks = ["Команда Роя · четыре роли\nДля каждого результата выбираю нужные компетенции."]
    for key in responsibility.KEYS:
        role = responsibility.describe(key)
        profiles = _TEAM["responsibilities"][key]["profiles"]
        labels = [ROSTER[p].title for p in profiles if p != "roy"]
        detail = "\n" + ", ".join(labels) if labels else ""
        blocks.append(role["title"]+" · "+role["mission"]+detail)
    blocks.append(f"В справочнике {len(ROSTER)-1} профильных компетенций. "
                  "Модель определяется настройкой поручения.")
    blocks.append("Напишите «Рой, цель: …» и укажите, как проверить результат. "
                  "Для изменений нужна квитанция СТРИМа. Права определяет владелец.")
    return "\n\n".join(blocks)
