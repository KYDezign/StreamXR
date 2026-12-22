"""Read-only planning catalog. Executor and bridge must recheck profiles and permissions."""
from collections.abc import Mapping

from . import assignment, roster, semantics, responsibility


_EDITORS = {
    "mcp.authenticated.read": "stream",
    "unreal.read": "unreal",
    "blender.read": "blender",
    "figma.read": "figma",
}


def _editor(capabilities):
    """Derive a single editor from verified read capabilities, never from goal text."""
    if not capabilities or any(not isinstance(c, str) or c not in _EDITORS for c in capabilities.values()):
        raise ValueError("Неизвестный доступ к инструменту чтения.")
    editors = {_EDITORS[cap] for cap in capabilities.values()}
    if len(editors) > 1:
        editors.discard("stream")
    if len(editors) != 1:
        raise ValueError("Нужны отдельные шаги для разных редакторов.")
    return editors.pop()


def options(enabled, preferences=None, *, disabled_skills=()):
    """One validated pair per work type. Preferences only rank existing candidates."""
    available = assignment.available_profiles(enabled) if enabled is not None else frozenset()
    preferred = preferences if isinstance(preferences, Mapping) else {}
    methods = {}
    if isinstance(disabled_skills, (str, bytes)):
        raise ValueError("Нужен список ключей отключённых методик.")
    disabled = frozenset(disabled_skills)
    for key, work in roster.WORK_TYPES.items():
        if work.skill in disabled:
            continue
        try:
            first, peer = assignment.select_pair(key, enabled=available, preferred_role=preferred.get(key))
        except ValueError:
            continue
        # A registered pair may have a read capability outside this planner's editors.
        # Keep the other candidates eligible without disabling a role as a reviewer.
        for role in dict.fromkeys((first, *work.roles)):
            if role not in available:
                continue
            try:
                reviewer = peer if role == first else assignment.reviewer(key, role, enabled=available)
                profile = roster.profile(role, key)
                skill, _, tools = semantics.binding(role, work.skill, reviewer, key)
                editor = _editor(tools)
            except ValueError:
                continue
            methods[key] = dict(
                role=role, reviewer=reviewer, responsibility=responsibility.for_profile(role),
                review_responsibility=responsibility.for_profile(reviewer), skill=skill["id"], skill_hash=skill["sha256"],
                tools=list(tools), capabilities=dict(tools), editor=editor,
                subject_type=work.subject_type, subject=work.subject, operations=list(work.operations),
                result_type=work.result_type, deliverable=work.deliverable,
                evidence=profile.evidence, restriction=work.restriction,
            )
            break
    return methods


def _focus(options, goal, remaining):
    """Only expand relevant entries. The planner still sees every available result and restriction."""
    from .semantic_core import rank_methods
    return rank_methods(options,goal,remaining)


def _focused_guide(options, heading, goal, remaining):
    lines = {k: f"{k} {v['subject']} → {v['deliverable']}. {v['restriction']}"
             for k, v in options.items()}
    cost = len(heading) + sum(len(line) + 1 for line in lines.values())
    if cost > 6000:
        raise ValueError("Справочник слишком велик. Ограничения шагов нельзя обрезать.")
    for key in _focus(options, goal, remaining):
        method = options[key]
        extra = (f" Операции — {', '.join(method['operations'])}. "
                 f"Проверка — {method['evidence']}.")
        if cost + len(extra) <= 3200:
            lines[key] += extra
            cost += len(extra)
    return "\n".join((heading, *lines.values()))


def guide(options, *, goal=None, remaining=""):
    """Prompt projection. Keep every available type and its restrictions together."""
    if not options:
        return ""
    heading = "Выбери тип по предмету, операции и результату. Назначение роли не даёт прав."
    if goal is not None:
        return _focused_guide(options, heading, goal, remaining)
    for full in (True, False):
        lines = [heading]
        for key, method in options.items():
            label = (f" [{method['editor']} · {method['role']} → {method['reviewer']} · {method['skill']}]"
                     if full else "")
            proof = f" Проверка — {method['evidence']}." if full else ""
            lines.append(f"{key}{label} {method['subject']} · {', '.join(method['operations'])} "
                         f"→ {method['deliverable']}. {method['restriction']}{proof}")
        text = "\n".join(lines)
        if len(text) <= 6000:
            return text
    raise ValueError("Справочник слишком велик. Ограничения шагов нельзя обрезать.")
