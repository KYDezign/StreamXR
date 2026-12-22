"""Назначение по типу работы. Текст цели и команды пользователя сюда не поступают."""
from collections.abc import Iterable, Mapping

from . import roster, responsibility


def work_types() -> list[str]:
    """Отдельная копия списка значений для схемы ответа планировщика."""
    return list(roster.WORK_TYPES)


def catalog() -> str:
    """Проекция типов для локального планировщика, без пользовательского контекста."""
    return "\n".join(
        f"{key} [{','.join(work.roles)}] {work.subject} · {', '.join(work.operations)} "
        f"→ {work.deliverable} ({work.skill})"
        for key, work in roster.WORK_TYPES.items()
    )


def _work(key):
    if not isinstance(key, str) or key not in roster.WORK_TYPES:
        raise ValueError("Неизвестный тип работы.")
    return roster.WORK_TYPES[key]


def available_profiles(enabled):
    """Зафиксировать состав один раз, включая карты доступности и итераторы."""
    if enabled is None:
        return frozenset(roster.ROSTER)
    if isinstance(enabled, (str, bytes)) or not isinstance(enabled, Iterable):
        raise ValueError("Нужен список ключей включённых профилей.")
    # Словарь ролей планировщика содержит отображаемые имена. Для карты
    # доступности учитывается только явное логическое True.
    if isinstance(enabled, Mapping):
        if all(isinstance(v, bool) for v in enabled.values()):
            enabled = [key for key, value in enabled.items() if value]
        elif not all(isinstance(v, str) and v.strip() for v in enabled.values()):
            raise ValueError("Неоднородная карта доступности профилей.")
    result = set()
    for key in enabled:
        if not isinstance(key, str) or key not in roster.ROSTER:
            raise ValueError("Неизвестный профиль Роя.")
        result.add(key)
    return frozenset(result)


def valid_role(work_type: str, role: str) -> bool:
    """Проверяет совместимость с видом работы, независимо от текущей доступности."""
    if not isinstance(role, str):
        return False
    try:
        roster.profile(role, work_type)
    except ValueError:
        return False
    return True


def _reviewers(work_type, role):
    entry = roster.profile(role, work_type)
    return tuple(dict.fromkeys(
        key for key in (entry.reviewer, *roster.WORK_TYPES[work_type].other_reviewers)
        if key in roster.ROSTER and key != role
    ))


def valid_reviewer(work_type: str, role: str, reviewer: str) -> bool:
    """Допустим и резервный контролёр, если в графе явно предусмотрена такая связь."""
    return (valid_role(work_type, role) and isinstance(reviewer, str)
            and reviewer in _reviewers(work_type, role))


def select(work_type: str, proposed_role: str = "", *, enabled=None) -> str:
    """Предложение модели учитывается лишь среди компетентных доступных профилей."""
    work = _work(work_type)
    available = available_profiles(enabled)
    if not isinstance(proposed_role, str) or (proposed_role and proposed_role not in available):
        raise ValueError("Предложенный специалист неизвестен или отключён.")
    if proposed_role and valid_role(work_type, proposed_role):
        return proposed_role
    for role in work.roles:
        if role in available and valid_role(work_type, role):
            return role
    raise ValueError("Нет включённого специалиста с необходимой компетенцией.")


def reviewer(work_type: str, executor_role: str, *, enabled=None) -> str:
    """Контролёр выбирается отдельно, после назначения исполнителя."""
    available = available_profiles(enabled)
    if not valid_role(work_type, executor_role) or executor_role not in available:
        raise ValueError("Исполнитель недоступен или не соответствует типу работы.")
    # Prefer a separate area of responsibility for new assignments only.
    # Previous plans keep their pinned reviewer under valid_reviewer.
    primary = responsibility.for_profile(executor_role)
    eligible = [r for r in _reviewers(work_type, executor_role) if r in available]
    if eligible:
        return min(eligible, key=lambda r: responsibility.for_profile(r) == primary)
    raise ValueError("Нет доступного независимого проверяющего для этого шага.")


def select_pair(work_type: str, *, enabled, preferred_role="") -> tuple[str, str]:
    """Опыт меняет только порядок перебора пар из реестра, не правила допуска."""
    from . import semantics

    work = _work(work_type)
    available = available_profiles(enabled)
    roles = work.roles
    if isinstance(preferred_role, str) and preferred_role in roles:
        roles = (preferred_role, *(role for role in roles if role != preferred_role))
    for role in roles:
        if role not in available or not valid_role(work_type, role):
            continue
        try:
            peer = reviewer(work_type, role, enabled=available)
            # Проверяем ту же версию методики и те же инструменты чтения,
            # с которыми затем будет построен и проверен граф исполнения.
            semantics.binding(role, work.skill, peer, work_type)
        except ValueError:
            continue
        return role, peer
    raise ValueError("Нет доступной пары с проверенной методикой и инструментами.")
