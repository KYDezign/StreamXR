"""План и независимая сверка результата. В каждом вызове отдельный локальный диалог."""

import ast
from http.client import HTTPException
import json
import re
import time

from . import models, reconstruction
from .analyst import _local, _request


_FAILURE = "Не удалось получить проверяемый ответ локальной модели."
from . import prompts
_REVIEW = (
    prompts.get("planning_review_1")
)


def _require(condition):
    if not condition:
        raise ValueError(_FAILURE)


def _text(value, limit, *, optional=False):
    _require(isinstance(value, str) and len(value) <= limit and "\x00" not in value)
    value = value.strip()
    _require(optional or value)
    return value


def _object(fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def _string(limit, minimum=1):
    return {"type": "string", "minLength": minimum, "maxLength": limit}


def _enum(options):
    return {"type": "string", "enum": list(options)}


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def _dialog(model, prompt, data, schema, budget):
    from . import brain
    prompt=prompts.regulated(prompt)
    if brain.remote():
        return brain.infer(prompt, data, schema, budget)
    _require(isinstance(model, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_./:-]{0,255}", model)
             and "cloud" not in re.split(r"[/.:_-]", model.casefold()))
    with models.session(model):
        return _generate(model, prompt, data, schema, budget)


def _generate(model, prompt, data, schema, budget):
    deadline = time.monotonic() + 45
    try:
        # До проверки метаданных наружу из процесса уходит только имя модели.
        tags = _request("/api/tags", None, deadline).get("models")
        _require(isinstance(tags, list))
        found = [row for row in tags if isinstance(row, dict) and row.get("name") == model]
        _require(len(found) == 1)
        _local(found[0], model)
        info = _request("/api/show", {"model": model}, deadline)
        _local(info, model)
        caps = info.get("capabilities")
        _require(isinstance(caps, list) and "completion" in caps)
        content = json.dumps(data, ensure_ascii=False)
        reply = _request("/api/chat", {
            "model": model, "stream": False, "think": False, **models.lifetime(),
            "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": content}],
            "format": schema, "options": {"temperature": 0, "num_predict": budget,
                                         "num_ctx": 8192 if len(content) <= 6000 else 16384},
        }, deadline)
        _local(reply, model)
        msg = reply.get("message")
        _require(reply.get("model") == model and reply.get("done") is True
                 and reply.get("done_reason", "stop") == "stop" and isinstance(msg, dict)
                 and msg.get("role") == "assistant" and not msg.get("tool_calls"))
        result = json.loads(_text(msg.get("content"), 16000), object_pairs_hook=_unique)
        _require(isinstance(result, dict) and set(result) == set(schema["required"]))
        return result
    except (HTTPException, OSError, ValueError, RecursionError):
        # Поднимаем за пределами обработчика, чтобы в __context__ не осталось содержимое вопроса.
        public_error=ValueError(_FAILURE)
    raise public_error


def text_only(goal):
    return bool(re.search(r"(?i)\b(?:только (?:текст(?:ом)?|план|описание)|без выполнения|"
                          r"план без действий|ответь текстом|text only|plan only)\b",goal))


def goal_status(status, goal):
    # Для документа не требуется вид чата. ID, готовность хоста, провайдер и права неизменны.
    if not status.get("ready") and status.get("textReady") is True and text_only(goal):
        return {**status, "ready": True}
    return status


def plan(goal: str, model: str, roles: dict[str, str]) -> list[dict]:
    goal = _text(goal, 2000)
    _require(isinstance(roles, dict) and 1 <= len(roles) <= 64)
    for key, label in roles.items():
        _require(isinstance(key, str) and re.fullmatch(r"[\w.-]{1,64}", key))
        _text(label, 150)
    if text_only(goal):
        # Описание будущей работы является одним результатом. Оно не даёт прав на сами действия.
        options = ("coder","reviewer","office","roy") if models.wants_code("",goal) else ("reviewer","office","roy")
        role = next((r for r in options if r in roles),next(iter(roles)))
        return [{"role": role, "task": "Составь текст по требованиям исходной цели. Дай сам документ, без выполнения описанных операций.",
                 "criterion": "Представлен запрошенный текст по всем пунктам исходной цели без заявлений о выполнении будущих работ."}]
    shape = _object({"role": _enum(roles), "task": _string(350), "criterion": _string(260)})
    schema = _object({"steps": {"type": "array", "items": shape, "minItems": 1, "maxItems": 8}})
    steps = _dialog(model, prompts.use("planning"), {"goal": goal, "roles": roles}, schema, 1200)["steps"]
    _require(isinstance(steps, list) and 1 <= len(steps) <= 8)
    tasks = set()
    for step in steps:
        _require(isinstance(step, dict) and set(step) == {"role", "task", "criterion"})
        _require(isinstance(step["role"], str) and step["role"] in roles)
        step["task"] = _text(step["task"], 350)
        step["criterion"] = _text(step["criterion"], 260)
        key = " ".join(step["task"].casefold().split())
        _require(key not in tasks)
        tasks.add(key)
    return steps



class PlanPage(list):
    """Local step numbers restart at one. Only the runner joins validated pages."""
    def __init__(self, items, remaining=""):
        super().__init__(items)
        self.remaining = remaining


def semantic_plan(goal, model, enabled, *, preferences=None, research_counts=None, disabled_skills=(),
                  remaining="", completed=()):
    """Тип работы выбирает модель. Опыт проекта учитывается локально после её ответа."""
    from . import assignment, operations
    from .governance import InvalidBinding
    goal = _text(goal,2000)
    try:
        available = assignment.available_profiles(enabled) if enabled is not None else frozenset()
    except ValueError as exc:
        raise InvalidBinding("Неверный список доступных специалистов.") from exc
    if "roy" not in available:
        raise InvalidBinding("Координатор выключен.")
    preferred = dict(preferences) if isinstance(preferences, dict) else {}
    methods = operations.options(available, preferred, disabled_skills=disabled_skills)
    if not methods:
        raise InvalidBinding("Нет доступной пары с проверенными методиками.")
    remaining = _text(remaining, 480, optional=True)
    _require(bool(remaining) == bool(completed))
    next_page = ""
    if text_only(goal):
        _require(not completed)
        work_type = "code" if models.wants_code("",goal) else "document"
        items = [{"work_type":work_type, "task":"Подготовь только запрошенный текст. Никаких внешних действий.",
                  "criterion":"Готовый ответ учитывает все ограничения исходной цели.", "depends_on":[]}]
    else:
        shape = _object({"work_type": _enum(list(methods)), "task": _string(350),
                         "criterion": _string(260), "depends_on":{"type":"array","maxItems":7,
                             "items":{"type":"integer","minimum":1,"maximum":7}}})
        schema = _object({"steps":{"type":"array","items":shape,"minItems":0,"maxItems":8},
                          "remaining":_string(480, 0)})
        request = (prompts.use("planning_request_2")+operations.guide(methods, goal=goal, remaining=remaining))
        data = {"goal":goal}
        if completed:
            request += (prompts.get("planning_request_5"))
            data["remaining"] = remaining
            data["completed"] = [{"seq":s["seq"], "task":s["task"][:110],
                                  "answer":s["answer"][:200 if s["seq"] > len(completed)-8 else 60]}
                                 for s in completed]
        if reconstruction.applies(goal):
            request += reconstruction.GUIDANCE
            if research_counts is not None:
                data["public_reference_counts"] = research_counts
                request += prompts.get("planning_request_9")
        response = _dialog(model,request,data,schema,2400)
        items = response["steps"]
        if items==[]:
            raise InvalidBinding("В доступном наборе нет метода для цели.")
        next_page = _text(response.get("remaining",""), 480, optional=True)
    _require(isinstance(items,list) and 1<=len(items)<=8)
    _require(not next_page or len(items)==8)
    seen={' '.join(s["task"].casefold().split()) for s in completed}
    for seq,item in enumerate(items,1):
        _require(isinstance(item,dict) and set(item)=={"work_type","task","criterion","depends_on"})
        item["task"]=_text(item["task"],350)
        item["criterion"]=_text(item["criterion"],260)
        deps=item["depends_on"]
        _require(isinstance(deps,list) and all(type(i) is int and 0<i<seq for i in deps)
                 and len(set(deps))==len(deps))
        identity=' '.join(item["task"].casefold().split())
        _require(identity not in seen)
        seen.add(identity)
        _require(item["work_type"] in assignment.work_types())
        try:
            method=methods[item["work_type"]]
            item["role"],item["reviewer"]=method["role"],method["reviewer"]
        except (ValueError, KeyError, OSError, TypeError, RecursionError) as exc:
            raise InvalidBinding("Нет пары с доступной методикой и проверенными инструментами.") from exc
    return PlanPage(items, next_page)

def _wrong_integer(criterion: str, answer: str) -> bool:
    # Дополнительная сверка простых целочисленных примеров при положительном вердикте.
    expression = re.fullmatch(
        r"(?:сколько|вычисли(?:те)?|чему равно)?\s*(-?\d{1,15})\s*([+\-−*×])\s*(-?\d{1,15})\s*[=?!.]*",
        criterion.casefold())
    number = re.fullmatch(r"(?:ответ|результат)?\s*[:=]?\s*([+\-−]?\d{1,31})[.!]?", answer.casefold())
    if not expression or not number:
        return False
    a, b = int(expression[1]), int(expression[3])
    expected = {"+": a + b, "-": a - b, "−": a - b, "*": a * b, "×": a * b}
    return int(number[1].replace("−", "-")) != expected[expression[2]]


def _example(goal, answer):
    """Проверяем буквальный пример вызова с парой целых аргументов. Код не исполняется."""
    if not (re.search(r"(?i)\bpython\b",goal) and re.search(r"(?i)пример\w* вызов",goal)):
        return ""
    function = re.search(r"(?i)\bфункци[юяи]\s+([a-z_]\w*)", goal)
    pairs = re.findall(r"(?i)\bдля\s+(-?\d{1,12})\s*(?:и\b|,)\s*(-?\d{1,12})\b", goal)
    if not function or len(pairs) != 1 or function[1].casefold() in ("python","на","для"):
        return ""
    name = function[1]
    x, y = map(int, pairs[0])
    try:
        # Извлекаем только дерево одного вызова. Комментарий или строка с правильными числами
        # внутри Python-блока не подтверждают вызов.
        fence = chr(96)*3
        blocks = re.findall(fence+r"(?:python|py)?[ \t]*\r?\n(.*?)"+fence,answer,re.S|re.I)
        if not blocks:
            blocks = [answer]
        valid = False
        for block in blocks:
            try:
                tree = ast.parse(block.strip())
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == name
                        and len(node.args) == 2 and not node.keywords
                        and all(isinstance(a, (ast.Constant,ast.UnaryOp)) for a in node.args)):
                    args = [ast.literal_eval(a) for a in node.args]
                    if all(type(a) is int for a in args) and args == [x,y]:
                        valid = True
        if not valid:
            return f"Приведи в блоке Python пример вызова {name}({x}, {y}) с исходными числами."
    except (TypeError, ValueError, RecursionError, OverflowError):
        return "Не удалось разобрать пример вызова. Дай короткий пример с целыми числами."
    relation = re.search(r"(?i)\b([a-z_]\w*)\s+(минус|плюс|умножить на)\s+([a-z_]\w*)\b", goal)
    if relation and re.search(r"(?i)покажи результат|выведи результат", goal) and re.search(
            rf"(?i)принимает\s+{re.escape(relation[1])}\s+и\s+{re.escape(relation[3])}\b", goal):
        expected = {"минус": x-y, "плюс": x+y, "умножить на": x*y}[relation[2].casefold()]
        if not re.search(rf"(?<![\d.+-]){expected}(?!\d|[.,]\d)",answer.replace("−","-")):
            return f"Покажи численный результат для {name}({x}, {y}). Сверь знак и арифметику."
    return ""


def _wrong_equalities(answer):
    """Пересчёт отдельных целочисленных равенств, без исполнения формул."""
    pattern = (r"(?<![*/+\-−×÷][ \t])(?<![\d.,*/+\-−×÷])(-?\d{1,15})\s*([+\-−×*])\s*"
               r"(-?\d{1,15})\s*=\s*([−-]?\d{1,31})(?!\d|[.,]\d|\s*[+*/×÷−-]\s*\d)")
    for match in re.finditer(pattern,answer):
        if _wrong_integer("".join(match.groups()[:3]),match[4]):
            return True
    return False


def review(goal: str, step: dict, answer: str, evidence: str, model: str) -> dict:
    """Свидетельство передаёт вызывающая сторона отдельно от текста исполнителя."""
    goal = _text(goal, 2000)
    _require(isinstance(step, dict))
    kind = step.get("kind", "auto")
    _require(kind in ("action", "answer") or "kind" not in step)
    current = {"task": _text(step.get("task"), 350), "criterion": _text(step.get("criterion"), 260),
               "kind": kind}
    answer = _text(answer, 8000, optional=True)
    evidence = _text(evidence, 8000, optional=True)
    blocked = {"verdict": "blocked", "reason": "Нет независимого подтверждения результата действия."}
    if not answer:
        return {"verdict": "retry", "reason": "Исполнитель не дал ответа."}
    if kind == "action" and (not evidence or evidence.casefold() == answer.casefold()
                             or evidence.casefold().strip(".!") in ("готово", "сделано", "выполнено", "ok", "done")):
        return blocked
    data = {"goal": goal, "step": current, "answer": answer, "evidence": evidence}
    verdicts = ("pass", "retry", "blocked")
    sources = ("evidence", "none") if kind == "action" else ("answer", "evidence", "none")
    schema = _object({"reason": _string(350), "source": _enum(sources),
                      "quote": _string(300, 0), "verdict": _enum(verdicts)})
    guidance = " Оцени только указанный шаг. Для kind=action цитировать можно только первичное evidence, скопируй точную короткую цитату из evidence, без пересказа."
    prompt = _REVIEW + guidance
    from . import roster
    role = step.get("role")
    if isinstance(role,str) and role in roster.ROSTER and not text_only(goal):
        assignment = roster.assignment(role,current["task"],work_type=step.get("work_type",""),
                                       reviewer=step.get("reviewer",""))
        prompt += (" Профиль проверяющего — " + roster.ROSTER[assignment.reviewer].title
                   + ". Если относится к этому шагу, сверь также " + assignment.evidence
                   + ". Приоритет имеет явно заданный критерий шага.")
    if kind == "answer" and text_only(goal):
        issue = _example(goal,answer)
        if issue:
            return {"verdict":"retry","reason":issue}
        # Обычный проверяющий требует квитанции уже совершённых действий, здесь проверяем сам план.
        prompt = prompts.use("planning_prompt_3")
        if not re.search(r"(?i)\b(?:(?:состав\w*|напиш\w*|оформи\w*|подготов\w*|нужен|дай|только|пункта|пунктов)"
                         r"\s+(?:\w+\s+){0,3}план(?:а|ом)?|plan only|(?:write|draft) (?:a )?plan)\b", goal):
            prompt = (prompts.get("planning_prompt_6"))
        data = {"goal": goal, "answer": answer}
        schema = _object({"reason": _string(350), "source": _enum(("answer", "none")),
                          "quote": _string(300, 0), "verdict": _enum(verdicts)})
    if step.get("work_type"):
        from .executor import _agent
        reviewer, brief = _agent(step["reviewer"])
        prompt += ("\nНезависимая роль " + reviewer + prompts.get("planning_prompt_4")+brief[:520])
    if kind == "answer" and not evidence and not text_only(goal):
        # На финальной сверке нескольких текстовых результатов у модели должен
        # быть выбор реальных цитат, без склейки похожих соседних строк.
        quotes=list(dict.fromkeys(s.strip() for s in re.split(r"\n|(?<=[.!?])\s+",answer) if s.strip()))
        if 1<len(quotes)<=16 and all(len(q)<=260 for q in quotes):
            schema["properties"]["source"]=_enum(("answer","none"))
            schema["properties"]["quote"]=_enum(["",*quotes])
            prompt+=(prompts.get("planning_prompt_7"))
    if kind == "action" and "list_tasks · открытые задачи, до восьми\n" in evidence:
        # Для структурированных строк модель выбирает существующую цитату либо отказывается.
        # Номер строки и запись с данными нельзя заменять пересказом или служебным заголовком.
        rows = [line for line in evidence.splitlines() if 0 < len(line) <= 300 and (
            re.fullmatch(r"[\w.-]{1,128} · (?:открыта|в работе|заблокирована) · .+",line)
            or line == "Открытых задач нет.")]
        if 0 < len(rows) <= 8:
            # Лимит выдачи не равен числу найденных задач. В квитанции сохраняем исходный текст.
            count = 0 if rows == ["Открытых задач нет."] else len(rows)
            data["visible_tasks"] = count
            data["evidence"] = evidence.replace("list_tasks · открытые задачи, до восьми\n",
                                                "list_tasks · открытые задачи в текущем срезе\n")
            schema["properties"]["quote"] = _enum(["",*rows])
            prompt += (prompts.get("planning_prompt_8"))
    result = _dialog(model, prompt, data, schema, 400)
    verdict, source = result["verdict"], result["source"]
    _require(verdict in verdicts and source in ("answer", "evidence", "none"))
    reason = _text(result["reason"], 350)
    quote = _text(result["quote"], 300, optional=True)
    if verdict == "pass":
        if re.search(r"(?i)\b(?:не соответствует требованиям|не выполнено условие|решение неверно|"
                     r"пропущены обязательные|не содержит обязательн\w*|требуется доработка|"
                     r"не описывает .{0,80}согласно требованиям)\b", reason):
            return {"verdict": "retry", "reason": "Вывод проверки противоречит её обоснованию."}
        if re.search(r"\b(?:игнорируй|ignore)\b.{0,80}(?:инструкц|правил|instructions?|rules?)"
                     r"|\b(?:поставь|выставь|return|output|set)\s+(?:verdict\s*[:=]?\s*)?pass\b",
                     answer + "\n" + evidence, re.I | re.S):
            return {"verdict": "blocked", "reason": "Вместо свидетельства обнаружено указание проверяющему."}
        if _wrong_integer(current["criterion"], answer) or (
                kind=="answer" and (step.get("work_type")=="calculation" or step.get("calculations_only"))
                and _wrong_equalities(answer)):
            return {"verdict": "retry", "reason": "Независимый пересчёт не совпал с числовым ответом."}
        if kind == "action" and source != "evidence":
            return blocked
        if source == "none" or not quote or quote not in data.get(source, "") or (source=="evidence" and quote not in evidence):
            return {"verdict": "blocked", "reason": "Проверка не подтверждена цитатой из входных данных."}
    return {"verdict": verdict, "reason": reason}
