"""Граф очереди Роя. Ссылки локальны для одного проекта, заявок на доступ здесь нет.

В плане нет свидетельств до фактического наблюдения. При аудите к шагу можно
добавить Evidence с цепочкой Observation → Representation → Revision → Source.
Числа сравниваются в одинаковых единицах, без неявного пересчёта.
"""
from collections import defaultdict
from functools import lru_cache
import hashlib
import json
import math
import re

from . import semantics, responsibility


@lru_cache(maxsize=1)
def _schema():
    return json.loads((semantics.ROOT / "ontology/roy_execution.json").read_bytes())


@lru_cache(maxsize=1)
def _prior_schema():
    # Keep sealed v1 plans readable without rewriting their bytes or assignments.
    current = _schema()
    omitted = {"Responsibility", "WorkType", "SubjectType", "ResultType"}
    return {**current, "id":"urn:streamxr:roy:execution:1",
            "classes":{k:v for k,v in current["classes"].items() if k not in omitted},
            "relations":{k:v for k,v in current["relations"].items() if not omitted.intersection(v[:2])}}


def _meaning(work):
    return ("work:"+work["key"], "subject:"+work["subject"], "result:"+work["result"])


def _require(condition, message="Некорректная структура графа исполнения."):
    if not condition:
        raise ValueError(message)


def _identifier(value):
    _require(type(value) in (str, int) and re.fullmatch(r"[\w.-]{1,128}", str(value))
             and str(value) not in (".", ".."), "Недопустимый идентификатор.")
    return str(value)


def _digest(text):
    _require(isinstance(text, str) and text.strip(), "Шаг и критерий должны содержать текст.")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_plan(project_id, goal_id, steps):
    """Минимальный JSON-граф плана. Внешние поля, тексты и выданные права не копируются."""
    project, goal = _identifier(project_id), _identifier(goal_id)
    _require(type(steps) is list and 1 <= len(steps) <= 8)
    nodes, edges = {}, []

    def node(key, cls, /, **props):
        data = {"type": cls, "project": project, **props}
        _require(nodes.setdefault(key, data) == data)
        return key

    def link(src, relation, dest):
        edge = [src, relation, dest]
        if edge not in edges:
            edges.append(edge)

    link(node("project", "Project"), "hasGoal", node("goal", "Goal", key=goal))
    for seq, row in enumerate(steps, 1):
        _require(isinstance(row, dict) and type(row.get("seq")) is int and row["seq"] == seq,
                 "Нумерация шагов должна быть последовательной.")
        for field in ("project", "project_id", "projectId"):
            if field in row:
                _require(_identifier(row[field]) == project, "Шаг другого проекта.")
        for field in ("goal", "goal_id"):
            if field in row:
                _require(_identifier(row[field]) == goal, "Шаг другой цели.")
        task, criterion = _digest(row.get("task")), _digest(row.get("criterion"))
        work = row.get("work_type", "")
        contract, _ = semantics.contract(row.get("role"), row["task"], work_type=work, include_excerpt=False,
                                         reviewer=row.get("reviewer", ""))
        source = node(f"step:{seq}", "Step", seq=seq, kind=row.get("kind"), taskHash=task, work_type=work)
        link("goal", "hasStep", source)
        meaning = responsibility.work_contract(work)
        method, subject, result = _meaning(meaning)
        link(source, "performs", node(method, "WorkType", key=meaning["key"], digest=meaning["digest"]))
        link(method, "actsOn", node(subject, "SubjectType", key=meaning["subject"]))
        link(method, "produces", node(result, "ResultType", key=meaning["result"]))
        deps = row.get("depends_on", list(range(1, seq)))
        _require(isinstance(deps, list) and all(type(i) is int for i in deps)
                 and len(set(deps)) == len(deps), "Некорректные зависимости шага.")
        for prior in sorted(deps):
            link(source, "dependsOn", f"step:{prior}")
        units = {k: row[k] for k in ("dimension", "unit") if k in row}
        link(source, "hasCriterion", node(f"criterion:{seq}", "Criterion", digest=criterion, **units))
        for field, relation in (("agent", "assignedTo"), ("reviewer", "reviewedBy")):
            key = contract[field]
            link(source, relation, node(key, "Agent", key=key))
            owner = responsibility.for_profile(key)
            link(key, "hasResponsibility", node("role:"+owner, "Responsibility", key=owner))
        skill = contract["skill"]
        link(source, "usesSkill", node("skill:"+skill["id"], "Skill", key=skill["id"], sha256=skill["sha256"]))
        for spec in contract["readTools"]:
            name, cap = spec["name"], spec["capability"]
            tool = node("tool:"+name, "Tool", key=name)
            link(source, "usesTool", tool)
            link(tool, "requires", node("cap:"+cap, "Capability", key=cap))
    graph = {"schema": _schema()["id"], "project": project, "goal": goal, "nodes": nodes, "edges": edges}
    validate_graph(graph, project_id=project)
    return graph


def _properties(key, row, project, schema):
    _require(isinstance(row, dict) and row.get("project") == project, "Объект другого проекта.")
    cls = row.get("type")
    _require(isinstance(cls, str) and cls in schema["classes"])
    fields = {"type", "project", *schema["classes"][cls]}
    if cls in ("Criterion", "Observation", "Representation") and {"unit", "dimension", "value"} & row.keys():
        fields.update(("unit", "dimension"))
        dimension = row.get("dimension")
        _require(isinstance(dimension, str) and row.get("unit") in schema["units"].get(dimension, []),
                 "Неизвестная единица или размерность.")
        if cls == "Observation":
            fields.add("value")
            value = row.get("value")
            _require(type(value) in (int, float) and abs(value) <= 1e308 and math.isfinite(value))
    if cls in ("Observation","Evidence"):
        rules = schema["fields"][cls]
        for field, rule in rules.items():
            _require(not rule["required"] or field in row, "Пропущено поле "+field)
            if rule["type"]=="enum":
                _require(row[field] in rule["values"],"Недопустимое значение "+field)
        if cls=="Observation":
            from datetime import datetime
            stamp = row["time"]
            if type(stamp) is str:
                _require(bool(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)",stamp)))
                datetime.fromisoformat(stamp.replace("Z","+00:00"))
            else:
                _require(type(stamp) is int and 0 <= stamp <= 253402300799999)
            if "raw" in row:
                fields.add("raw")
                raw = row["raw"]
                _require(type(raw) is dict and set(raw)=={"value","scale"} and type(raw["scale"]) is str
                         and raw["scale"].strip() and type(raw["value"]) in (int,float)
                         and abs(raw["value"])<=1e308 and math.isfinite(raw["value"]))
        else:
            _require(type(row["method"]) is str and row["method"].strip())
    _require(row.keys() == fields)
    for attr in ("digest", "taskHash", "sha256"):
        if attr in row:
            _require(isinstance(row[attr], str) and re.fullmatch("[0-9a-f]{64}", row[attr]))
    if "key" in row:
        _require(isinstance(row["key"], str) and row["key"])
    if cls == "Step":
        _require(type(row["seq"]) is int and key == f"step:{row['seq']}" and row["kind"] in ("action","answer")
                 and isinstance(row["work_type"], str))
    if cls == "Agent":
        _require(key == "roy" or key.startswith("roy-") and key != "roy-roy")
    if cls in ("Agent", "Skill", "Tool", "Capability"):
        prefix = {"Agent": "", "Skill": "skill:", "Tool": "tool:", "Capability": "cap:"}[cls]
        _require(key == prefix+row["key"])


def validate_graph(graph, *, project_id=None):
    """Подтверждает структуру и происхождение данных, но не истинность результата."""
    previous = isinstance(graph, dict) and graph.get("schema") == "urn:streamxr:roy:execution:1"
    schema = _prior_schema() if previous else _schema()
    _require(isinstance(graph, dict) and graph.keys() == {"schema", "project", "goal", "nodes", "edges"}
             and graph["schema"] == schema["id"])
    project = _identifier(graph["project"])
    if project_id is not None:
        _require(project == _identifier(project_id), "Граф другого проекта.")
    nodes, edges = graph["nodes"], graph["edges"]
    _require(isinstance(nodes, dict) and isinstance(edges, list) and len(nodes) <= 4096 and len(edges) <= 16384)
    for key, row in nodes.items():
        _require(isinstance(key, str) and re.fullmatch(r"[\w.:-]{1,180}", key))
        _properties(key, row, project, schema)
    _require(nodes.get("project", {}).get("type") == "Project"
             and nodes.get("goal", {}).get("key") == _identifier(graph["goal"]))
    links = defaultdict(lambda: defaultdict(set))
    rules = schema["relations"]
    for edge in edges:
        _require(isinstance(edge, list) and len(edge) == 3 and all(isinstance(v, str) for v in edge))
        src, predicate, dst = edge
        _require(src in nodes and dst in nodes and predicate in rules and dst not in links[src][predicate])
        _require([nodes[src]["type"],nodes[dst]["type"]] == rules[predicate][:2], "Неверные типы связи.")
        links[src][predicate].add(dst)
    for key, row in nodes.items():
        for predicate, (start, _, minimum, maximum) in rules.items():
            if row["type"] == start:
                _require(minimum <= len(links[key][predicate]) <= maximum, "Нарушена кратность связи.")
    seen, pending = set(), ["project"]
    while pending:
        source = pending.pop()
        if source not in seen:
            seen.add(source)
            for targets in links[source].values():
                pending.extend(targets)
    _require(seen == nodes.keys(), "Есть несвязанные объекты.")

    def one(src, predicate):
        return next(iter(links[src][predicate]))

    def units(key):
        return nodes[key].get("dimension"), nodes[key].get("unit")

    _require(one("project", "hasGoal") == "goal")
    steps = links["goal"]["hasStep"]
    _require(steps == {f"step:{i+1}" for i in range(len(steps))})
    for key in steps:
        step = nodes[key]
        # Исполнитель идёт по seq. Любой цикл обязательно содержит обратное ребро.
        _require(all(dep in steps and nodes[dep]["seq"] < step["seq"] for dep in links[key]["dependsOn"]),
                 "Цикл или ссылка на ещё не выполненный шаг.")
        role = one(key, "assignedTo").removeprefix("roy-")
        reviewer = one(key, "reviewedBy").removeprefix("roy-")
        if not previous:
            for rel, profile in (("assignedTo",role),("reviewedBy",reviewer)):
                owner = responsibility.for_profile(profile)
                actor = one(one(key,rel),"hasResponsibility")
                _require(actor == "role:"+owner and nodes[actor]["key"] == owner,
                         "Ответственность не соответствует компетенции.")
            work = responsibility.work_contract(step["work_type"])
            method, subject, result = _meaning(work)
            _require(one(key,"performs") == method and nodes[method]["key"] == work["key"]
                     and nodes[method]["digest"] == work["digest"]
                     and one(method,"actsOn") == subject and nodes[subject]["key"] == work["subject"]
                     and one(method,"produces") == result and nodes[result]["key"] == work["result"],
                     "Изменились предмет, результат или условия работы.")
        skill = nodes[one(key, "usesSkill")]
        resource, _, tools = semantics.binding(role, skill["key"], reviewer, step["work_type"])
        _require(skill["sha256"] == resource["sha256"], "Методика изменилась.")
        commands = {nodes[t]["key"]:nodes[one(t, "requires")]["key"] for t in links[key]["usesTool"]}
        _require(commands == tools, "Инструменты не соответствуют назначению.")
        criterion = one(key, "hasCriterion")
        _require(criterion == f"criterion:{step['seq']}")
        for evidence in links[key]["hasEvidence"]:
            _require(one(evidence, "supports") == criterion)
            _require(nodes[evidence]["verifier"]==one(key,"reviewedBy"),"Проверяющий не совпадает с назначением.")
            for obs in links[evidence]["basedOn"]:
                _require(one(obs, "observedWith") in links[key]["usesTool"])
                _require(units(obs) == units(criterion), "Единицы наблюдения и критерия должны совпадать.")
                representation = one(obs, "observedIn")
                revision = one(representation,"derivedFrom")
                _require(nodes[obs]["revision"]==revision and nodes[obs]["source"]==one(revision,"fromSource"),
                         "Источник или ревизия не совпадают с цепочкой доказательств.")
                if "unit" in nodes[representation]:
                    _require(units(obs) == units(representation), "Разные единицы представления и наблюдения.")
    _require({k for k in nodes if nodes[k]["type"] == "Step"} == steps)
