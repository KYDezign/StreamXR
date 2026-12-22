"""Связь шага Роя с типами и проверенными справочниками ядра СТРИМа."""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re

from . import roster, responsibility

ROOT = Path(__file__).resolve().parents[2]
# Команды Figma объявлены в отдельном мосте. Тест сверяет их со шлюзом и реестром.
_FIGMA_READ = frozenset({"figma_tree", "figma_components", "figma_token_snapshot", "figma_shot", "figma_session"})


@lru_cache(maxsize=1)
def _registries():
    commands = json.loads((ROOT / "ontology/commands.json").read_bytes())
    seed = json.loads((ROOT / "frontend/src-tauri/src/knowledge_seed.tool.json").read_bytes())
    return commands, seed["files"]


def _capability(name, commands):
    if name in _FIGMA_READ:
        return "figma.read"
    spec = commands.get(name, {})
    if spec.get("write") is not False or not spec.get("capability"):
        raise ValueError("У роли отсутствует проверенный инструмент чтения.")
    return spec["capability"]


def _agent_id(role):
    return "roy" if role == "roy" else "roy-" + role


def _skill(key, files):
    path = f"skills/{key}/SKILL.md"
    source = files.get(path, {}).get("content")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Методика не найдена в инструментальной библиотеке.")
    return {"type": "Skill", "id": key, "source": path,
            "sha256": hashlib.sha256(source.encode()).hexdigest()}, source


def binding(role, skill, reviewer, work_type=""):
    """Сверяет назначение с допустимыми профилями, не выдавая прав."""
    if role not in roster.ROSTER or reviewer not in roster.ROSTER or reviewer == role:
        raise ValueError("Не определена отдельная проверяющая роль.")
    if work_type:
        from .assignment import valid_role, valid_reviewer
        if not valid_role(work_type, role) or not valid_reviewer(work_type, role, reviewer):
            raise ValueError("Роли не соответствуют типу работы.")
        profiles = [roster.assignment(role, "", work_type=work_type, reviewer=reviewer)]
    else:
        profiles = [roster.ROSTER[role], *(entry for _, entry in roster.SPECIALTIES.get(role, ()))]
        profiles = [entry for entry in profiles if entry.reviewer == reviewer]
    matches = [entry for entry in profiles if entry.skill == skill]
    if len(matches) != 1 or not matches[0].tools:
        raise ValueError("Методика не соответствует назначенной роли.")
    commands, files = _registries()
    resource, source = _skill(skill, files)
    tools = {name: _capability(name, commands) for name in matches[0].tools}
    return resource, source, tools


_ALIASES = {"бленд": "blender", "фигм": "figma", "фигма": "figma", "фигме": "figma",
            "фигмы": "figma", "анрил": "unreal", "ue": "unreal", "ue5": "unreal"}


def terms(text):
    """Только ранжирование справки. Текст задачи никогда не назначает роль и не открывает доступ."""
    result = set()
    for word in re.findall("[а-яa-z0-9]{2,}", text.casefold().replace("ё", "е")):
        if word in {"для", "как", "или", "что", "это", "при", "без", "есть", "надо", "нужно", "только"}:
            continue
        if word.isascii():
            result.add(_ALIASES.get(word, word))
        elif len(word) >= 3:
            # Короткая основа сопоставляет склонения. Повторы не усиливают подсказку.
            root = word[:6] if len(word) > 5 and word[5] not in "аеёиоуыэюя" else word[:5]
            result.add(_ALIASES.get(word[:5], root))
    return result


def _excerpt(source, task):
    # Разрешены строки методики из поставки. Ключевые слова могут изменить
    # только порядок отбора. Код, ссылки и метаданные не становятся подсказками.
    query = terms(task[:2000])
    candidates = []
    for line in source.split("~~~", 1)[0].split(chr(96)*3,1)[0].splitlines():
        line = line.strip()
        if (not 12 <= len(line) <= 620 or line.startswith(("#", "- ", "{", "[")) or
                re.search(r"(?i)^(?:автор|id|триггер|description|name):|https?://",line)):
            continue
        candidates.append((len(query.intersection(terms(line))), line))
    if sum(len(line) + 1 for _, line in candidates) <= 621:
        return "\n".join(line for _, line in candidates)
    # При отсутствии совпадений остаётся введение. Сохраняем исходный порядок шагов.
    selected = {}
    remaining = 621
    for i, (score, line) in sorted(enumerate(candidates), key=lambda row: -row[1][0]):
        if not score and selected:
            break
        if len(line) < remaining:
            selected[i] = line
            remaining -= len(line) + 1
    return "\n".join(selected[i] for i in sorted(selected))


def contract(role, task, *, include_skill=True, include_excerpt=True, work_type="", reviewer=""):
    """Имена выбираются по локальному реестру. Входной текст не задаёт путь и не попадает в граф."""
    if not all(isinstance(v, str) for v in (role, task, work_type, reviewer)):
        raise ValueError("Некорректное назначение.")
    key = role.removeprefix("roy-")
    check = reviewer.removeprefix("roy-")
    if reviewer and not check:
        raise ValueError("Неизвестный проверяющий.")
    if not check and work_type:
        from . import assignment
        check = assignment.reviewer(work_type, key)
    entry = (roster.assignment(key, task, work_type=work_type, reviewer=check) if work_type
             else roster.assignment(key, task))
    check = check or entry.reviewer
    resource, source, tools = binding(key, entry.skill, check, work_type)
    step = {"type": "Step", "agent": _agent_id(key), "reviewer": _agent_id(check),
            "responsibility":responsibility.for_profile(key), "reviewResponsibility":responsibility.for_profile(check),
            "criterion": {"type": "Criterion", "observable": entry.evidence},
            "readTools": [{"type": "Tool", "name": t, "capability": c} for t, c in tools.items()]}
    if work_type:
        step["work_type"] = work_type
    doc = ""
    if include_skill:
        step["skill"] = resource
        if include_excerpt:
            doc = _excerpt(source, task)
    return step, doc


def audit():
    entries = []
    for key in roster.ROSTER:
        step, _ = contract(key, "")
        entries.append(step)
    return {"responsibilities":len(responsibility.KEYS), "agents": len(entries), "readTools": len({t["name"] for s in entries for t in s["readTools"]}),
            "defaults": entries}
