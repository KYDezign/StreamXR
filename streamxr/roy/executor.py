"""Исполнитель Роя. Роль работает в отдельном локальном диалоге.

Права на действия остаются у СТРИМа. Модель не задаёт проект, текст команды,
идентификатор квитанции или свидетельства. Неподдержанные операции и неполный
журнал не дают свидетельств, даже если получен положительный ответ в чате.
"""
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
from uuid import uuid4

from . import roster, models, lessons, semantics
from .core import CoreError, _id, _JOB, _public
from .planning import goal_status, _dialog, _enum, _object, _string, text_only


_ERROR = "Не удалось подтвердить квитанцию шага."
_CHANGED = "Не удалось подтвердить проект и локальную модель. Проверьте СТРИМ."
_ROLE = "Профиль выбранной роли СТРИМа недоступен или отключён."
_STATE = re.compile(r"состояни|статус|готов(?:о|а|ность|ы)?\b|активн\w* проект|текущ\w* проект|"
                    r"провайдер|модел[ьи]|верси[юяи]|status|readiness|active project", re.I)
_BACKLOG = re.compile(r"б[еэ]клог|backlog|(?:открыт|актуальн|текущ|нереш[её]нн|список)\w* задач|open tasks", re.I)
_EXTERNAL = re.compile(r"файл|папк|диск|сцен|редактор|уровень|актор|unreal|blender|figma|блендер|фигм|"
                       r"репозитор|журнал|сайт|интернет|ссылк|скриншот|окно|сервис|сервер|тесты|"
                       r"\b(?:ue\d*|git|http|https|file|folder|editor|scene|server)\b|"
                       r"\b\w+\.(?:py|js|rs|md|txt|json|csv|docx|xlsx)\b", re.I)
_CHANGE = re.compile(r"\b(?:запис|запиш|сохран|созда|созд[аь]|измен|поменя|обнов|исправ|добав|удал|"
                     r"переимен|перемест|скопир|замен|отправ|передай|закрой|открой|запуст|запущ|загрузи|"
                     r"выполни|внес|размест|опублик|собер|установи|подключ|переключ|сделай|заполни|"
                     r"write|create|edit|delete|update|change|run|send|push|save|open\b(?! tasks))", re.I)
_ANSWER = re.compile(r"^(?:что такое|чем отлич|объясн|расскаж|ответь|сформулир|суммир|перевед|"
                     r"(?:дай|дать|вывед\w*|сформир\w*) (?:кратк\w* )?(?:вывод|итог|заключение|ответ)|"
                     r"состав\w* (?:текст|план|письмо|описание)|придума|напиш\w* (?:текст|стих|ответ)|"
                     r"вычисл|посчита|рассчита|определ\w* (?:разниц|отклонен)|расч[её]т|чему равно|"
                     r"сколько (?:будет|получится)|calculate|explain|translate|what is)", re.I)
_NUMBER = r"(-?\d{1,12}(?:[.,]\d{1,6})?)"
_EXPR = re.compile(r"(?<![\d.,])" + _NUMBER + r"\s*([+\-−*×/÷])\s*" + _NUMBER + r"(?!\d|[.,]\d)")
from . import prompts


def _clean(text):
    text = _public(text)
    text = re.sub(r"(?i)\b(?:bot)?\d{1,20}(?::|%3a)[\w-]{20,}|\bbearer\s+\S+|"
                  r"(?:token|password|api[_-]?key|пароль|secret|cookie|authorization)\s*[:=]\s*\S+", "[скрыто]", text)
    text = re.sub(r"(?i)\b[A-Z]:[\\/]users[\\/][^\\/\r\n]+", "%USERPROFILE%", text)
    return "".join(c for c in text if c.isprintable() or c in "\n\t").strip()


def _path(*parts):
    root = Path(os.environ["LOCALAPPDATA"])
    path = root.joinpath(*parts)
    if not root.is_absolute() or path.resolve() != path:
        raise CoreError(_ERROR)
    return path


def _profile(*parts):
    return _path("Programs", "StreamXR", "data", "profile", *parts)


def _read(path, limit):
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError
    return raw


def _agent(role):
    if not isinstance(role, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,40}", role):
        raise CoreError(_ROLE)
    name = "roy" if role == "roy" else "roy-" + role
    try:
        registry = json.loads(_read(_profile("stream-core", "agents.json"), 4_194_304))
        if not isinstance(registry, list):
            raise ValueError
        row, = (r for r in registry if isinstance(r, dict) and r.get("id") == name)
        text = row.get("instruction")
        if row.get("enabled") is True and isinstance(text, str) and 0 < len(text) <= 8000 and _clean(text):
            return name, _clean(text)
    except (OSError, KeyError, ValueError, RecursionError):
        raise CoreError(_ROLE) from None
    raise CoreError(_ROLE)


def _calculation(task):
    """Только явные операнды. Никаких формул или программ от модели."""
    if len(re.findall(r"\d+(?:[.,]\d+)?", task)) != 2:
        return None
    normalized=re.sub(r"(?<=\d)\s+(плюс|минус|умножить на|разделить на)\s+(?=-?\d)",
                      lambda m: {"плюс":"+","минус":"−","умножить на":"×","разделить на":"÷"}[m[1].casefold()],
                      task,flags=re.I)
    match = _EXPR.search(normalized)
    if match and (not task[:match.start()].strip() or _ANSWER.search(task) or re.search(r"сумм|разниц", task, re.I)):
        a, op, b = match.groups()
        x, y = Decimal(a.replace(",", ".")), Decimal(b.replace(",", "."))
        if op in ("/", "÷") and y == 0:
            return None
        if op == "+":
            value = x + y
        elif op in "-−":
            value = x - y
        elif op in "*×":
            value = x * y
        else:
            value = x / y
        return f"Расчёт · {x} {op} {y} = {value}"
    if re.search(r"отклонен|разниц|недобор|отставан", task, re.I):
        values = {}
        for label in ("факт", "план"):
            m = re.search(r"\b" + label + r"[а-яё]*\s*(?:[:=—]|в)?\s*" + _NUMBER +
                          r"\s*(тонн[а-яё]*|т|кг|шт|руб|км|м|%)?(?!\w)", task, re.I)
            if not m:
                return None
            unit = (m[2] or "").lower()
            values[label] = Decimal(m[1].replace(",", ".")), ("т" if unit.startswith("тонн") else unit)
        (actual, unit), (plan, other) = values.values()
        if unit == other:
            return f"Расчёт · факт {actual} − план {plan} = {actual - plan} {unit}".rstrip()
    return None


def _intent(text):
    text = re.sub(r"ничего не (?:меняй|изменяй|изменять)|без (?:изменений|записи)", "", text, flags=re.I)
    return re.sub(r"\b(?:сделай|сделать|выполни|выполнить)\s+(?:краткий\s+)?(вывод|расч[её]т)\b",
                  r"Сформулируй \1", text, flags=re.I)


def _remember(project_id, name, model, answer, facts, blocked, contract=None):
    # Номер связан с содержимым. Замена локальной квитанции при восстановлении обнаруживается.
    record = {"nonce": uuid4().hex, "projectId": project_id, "agent": name, "model": model,
              "summary": answer, "evidence": facts, "status": "failed" if blocked else "answered"}
    if contract:
        record["contract"] = contract
    raw = json.dumps(record, ensure_ascii=False).encode("utf-8")
    job = hashlib.sha256(raw).hexdigest()[:32]
    path = _path("StreamXR", "Roy", "receipts", job + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    return job


def _local_result(job):
    try:
        raw = _read(_path("StreamXR", "Roy", "receipts", job + ".json"), 131072)
    except FileNotFoundError:
        return None
    if hashlib.sha256(raw).hexdigest()[:32] != job:
        raise CoreError(_ERROR)
    record = json.loads(raw)
    return {key: record[key] for key in ("projectId", "status", "summary", "evidence")}


def _journal(turn):
    # Читаем ограниченный хвост и разбираем только события искомого хода.
    with _profile("journal.jsonl").open("rb") as stream:
        end = stream.seek(0, 2)
        start = max(0, end - 8_388_608)
        stream.seek(start)
        lines = stream.read(end - start).splitlines()
    marker = turn.encode("ascii")
    for line in (lines[1:] if start else lines):
        if marker in line:
            row = json.loads(line)
            if isinstance(row, dict) and row.get("taskId") == turn:
                yield row


def _observation(root, start, finish, event):
    """Подтверждённое чтение сессии UE либо запись, которую СТРИМ сам перечитал."""
    tool = start.get("tool")
    target = start.get("target")
    raw = finish.get("result")
    if (event.get("status") != "ok" or not isinstance(raw, str) or not isinstance(target, dict)
            or not isinstance(root, str) or not PureWindowsPath(root).is_absolute()):
        return None
    if start.get("connector") == "figma_bridge" and tool in ("figma_tree", "figma_token_snapshot") and "figmaProof" in finish:
        from .editor_readback import figma_measure
        return figma_measure(start, finish, event)
    if (start.get("connector") == "editors" and tool == "editor_call"
            and target.get("tool") in ("blender_session", "blender_stats")
            and start.get("actor") == "app-agent" and start.get("session") == finish.get("session")
            and start.get("session") and finish.get("actor") == "app-agent" and finish.get("status") == "ok"
            and start.get("policyRevision") and start.get("policyRevision") == finish.get("policyRevision")
            and event.get("operation", target["tool"]) == target["tool"]
            and event.get("changed") is False and event.get("risk") == "read"):
        from .editor_readback import measure
        return measure(root, target["tool"], json.loads(raw))
    if (start.get("connector") == "editors" and tool == "editor_call" and target.get("tool") == "ue_session"
            and start.get("actor") == "app-agent" and start.get("session") == finish.get("session")
            and start.get("session") and finish.get("status") == "ok"
            and (event.get("operation") == "ue_session" or ("operation" not in event
                 and finish.get("actor") == "app-agent" and start.get("policyRevision")
                 and start.get("policyRevision") == finish.get("policyRevision")))
            and event.get("changed") is False and event.get("risk") == "read"):
        data = json.loads(raw)
        if not isinstance(data, dict):
            return None
        project = PureWindowsPath(data.get("project", ""))
        actors, level = data.get("actors"), data.get("level")
        if (data.get("tool") == "ue_session" and data.get("write") is False
                and project.suffix.lower() == ".uproject" and ".." not in project.parts
                and PureWindowsPath(root) in (project, project.parent)
                and isinstance(level, str) and re.fullmatch(r"/[\w./-]{1,300}", level)
                and type(actors) is int and actors >= 0 and data.get("engine")):
            return f"ue_session · {project.name} · уровень {level} · объектов {actors}"
    if (start.get("connector") == "files" and tool in ("fs_edit", "fs_write")
            and finish.get("status") == "verified" and event.get("changed") is True
            and isinstance(target.get("path"), str)):
        pattern = (r"(Изменён) (.+)\. Копия сохранена\." if tool == "fs_edit" else
                   r"(Создан|Перезаписан) (.+) \([^)]+\)\.")
        match = re.fullmatch(pattern, raw)
        if match:
            path = PureWindowsPath(match[2])
            base = PureWindowsPath(root)
            if (".." not in path.parts and path.is_relative_to(base) and path != base
                    and base / target["path"] == path):
                return f"{tool} · {match[1]} {path.relative_to(base).as_posix()} · запись сверена чтением"
    return None


def _evidence(project_id, job, turn):
    if not isinstance(turn, str) or not re.fullmatch(r"t[a-z0-9-]{1,80}", turn):
        return []
    try:
        events = list(_journal(turn))
        request, = (r for r in events if r.get("type") == "request")
        origin = request.get("origin")
        if (not isinstance(origin, dict) or origin.get("channel") != "mcp" or origin.get("reference") != job
                or str(request.get("projectId", "")) != project_id or request.get("localExecution") is not True):
            return []
        calls = {}
        for row in events[events.index(request) + 1:]:
            ref = row.get("callId")
            if row.get("type") in ("work_call_start", "work_call_finish", "exec") and isinstance(ref, str) and ref:
                calls.setdefault(ref, []).append(row)
        facts = []
        for ref, rows in calls.items():
            if any(str(row.get("projectId", project_id)) != project_id for row in rows):
                continue
            if [r["type"] for r in rows] != ["work_call_start", "work_call_finish", "exec"]:
                continue
            if len({(r.get("connector"), r.get("tool")) for r in rows}) != 1 or rows[0].get("status") != "running":
                continue
            if not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", ref):
                continue
            fact = _observation(request.get("projectPath"), *rows)
            if fact:
                facts.append(_clean(f"{ref} · {fact}")[:800])
        return facts[-8:]
    except (OSError, ValueError, TypeError, RecursionError, KeyError, CoreError):
        return []


def _pure_calculation(step, text):
    # The calculation skill has no editor, storage or delivery capability.
    # Action verbs such as "add" and "perform" also describe arithmetic.
    return (step.get("work_type")=="calculation" and step.get("kind")!="action"
            and not (_EXTERNAL.search(text) or _STATE.search(text) or _BACKLOG.search(text))
            and not re.search(r"(?i)\b(?:запис|запиш|сохран|переимен|опублик|отправ|передай|удал|"
                              r"выгруз|запуст|загрузи|установи|подключ|write|send|push|save|delete)",text))


class DispatchCancelled(CoreError):
    """Проверка допуска остановила действие до его передачи приложению."""


class Executor:
    def __init__(self, core):
        self.core = core

    @staticmethod
    def enabled_roles():
        available=set()
        for key in roster.ROSTER:
            try:
                _agent(key)
            except CoreError:
                continue
            available.add(key)
        return available

    @staticmethod
    def disabled_skills():
        from .governance import InvalidBinding
        try:
            rows=json.loads(_read(_profile("stream-core","skills.json"),4_194_304))
            if not isinstance(rows,list) or any(not isinstance(item,dict) or
                    not isinstance(item.get("id"),str) for item in rows):
                raise ValueError()
            return {item["id"] for item in rows if item.get("enabled") is False}
        except FileNotFoundError:
            return set()
        except (CoreError, ValueError, OSError, RecursionError) as exc:
            raise InvalidBinding("Реестр методик недоступен.") from exc

    @staticmethod
    def kind(step) -> str:
        if step.get("work_type") in {"unreal_scene","unreal_blueprint","unreal_map","blender_model",
                                      "figma_layout","figma_tokens","project_status","backlog","build","release"}:
            return "action"
        task = _intent(str(step.get("task") or "").strip())
        text = task + "\n" + _intent(str(step.get("criterion") or ""))
        if task and _pure_calculation(step,text):
            return "answer"
        if (step.get("kind") == "action" or not task or _EXTERNAL.search(text) or _STATE.search(text)
                or _BACKLOG.search(text) or _CHANGE.search(text)):
            return "action"
        if step.get("work_type") in {"calculation","document","planning"}:
            return "answer"
        if _ANSWER.search(task) or _calculation(task):
            return "answer"
        return "action"

    @staticmethod
    def safe_retry(step) -> bool:
        """Тот же выбор маршрута, что и при отправке. Desktop повторять нельзя."""
        task = step.get("task")
        if not isinstance(task, str) or not task.strip() or len(task) > 350:
            return False
        text = _intent(task)
        if step.get("work_type") in {"unreal_scene","unreal_blueprint","unreal_map","blender_model",
                                    "figma_layout","figma_tokens","build","release"}:
            return False
        if _pure_calculation(step,text+"\n"+_intent(str(step.get("criterion") or ""))):
            return True
        if _CHANGE.search(text) or _EXTERNAL.search(text):
            return False
        return bool(step.get("work_type") in {"project_status", "backlog"} or _STATE.search(text) or _BACKLOG.search(text) or _calculation(task)
                    or Executor.kind(step) == "answer")

    def _state(self, project_id, goal):
        state = goal_status(self.core.status(project_id), goal)
        if state.get("ready") is not True or state.get("actions") is not True:
            raise CoreError(_CHANGED)
        return state

    def submit(self, project_id: str, goal: str, step: dict, context: str, *, can_submit=None) -> str:
        if not isinstance(step, dict) or _id(project_id) != project_id:
            raise CoreError(_CHANGED)
        try:
            task, criterion, role = step["task"], step["criterion"], step["role"]
            if (not all(isinstance(s, str) and s.strip() for s in (task, criterion, goal))
                    or not isinstance(context, str) or len(task) > 350 or len(criterion) > 260
                    or len(goal) > 2000 or len(context) > 8000):
                raise ValueError
            state = self._state(project_id, goal)
            name, instruction = _agent(role)
            facts = []
            text = _intent(task)
            writing = text_only(goal)
            binding={"work_type":step.get("work_type",""),"reviewer":step.get("reviewer","")}
            if binding["work_type"]:
                from .governance import require_profiles
                require_profiles(step)
            route = "answer" if writing or self.safe_retry(step) else "desktop"
            # Текстовая методика, план и вычисление сами по себе не дают
            # права запустить действие в редакторе, даже при неудачном плане.
            if route=="desktop" and binding["work_type"] in {"calculation","document","planning"}:
                raise ValueError("Шаг требует другой методики.")
            if route == "answer" and not writing:
                if step.get("work_type")=="project_status" or _STATE.search(text):
                    facts.append(_clean(f"sx_desktop · проект {state['project']} · готов · версия {state['version']}"
                                        f" · {state['provider']} · модель {state['model']}"))
                if step.get("work_type")=="backlog" or _BACKLOG.search(text):
                    listing = _clean(self.core.backlog(project_id))
                    if not listing:
                        raise ValueError
                    facts.append("list_tasks · открытые задачи, до восьми\n" + listing)
                calc = _calculation(task)
                if calc:
                    facts.append(calc)
            packet = {"goal": _clean(task if facts else goal), "task": _clean(task), "criterion": _clean(criterion),
                      "context": _clean(context), "route": route, "facts": facts}
            shape = _object({"decision": _enum((route, "blocked")), "answer": _string(4000)})
            from . import prompts
            prompt = prompts.use("executor").format(role=name, instruction=instruction)
            if writing:
                prompt = (prompts.use("executor_prompt_1")
                          + " Профиль автора: " + name + ". " + instruction
                          + prompts.get("executor_prompt_2"))
                packet = {"goal": _clean(goal), "context": _clean(context)}
                shape = _object({"answer": _string(4000)})
            subject = goal if writing else task
            # Только локальные подсказки. Внешняя команда остаётся исходным шагом.
            contract, method = semantics.contract(role, subject, include_skill=not facts and not writing, **binding)
            if not facts:
                prompt += "\nСправка по роли в пределах задания.\n" + roster.brief(role, subject, **binding)
                if method:
                    prompt += prompts.get("executor_prompt_3") + method
                methods = lessons.brief(role, subject, project_id)
                if methods:
                    prompt += prompts.get("executor_prompt_4") + methods
            if step.get('guidance'):
                prompt += "\nПрименимость методики по локальной приёмке.\n" + step['guidance'][:440]
            use_coder = not facts and models.wants_code(role, subject)
            with models.session(state["model"], code=use_coder) as selected:
                reply = _dialog(selected, prompt, packet, shape, 1000)
            if writing and set(reply) != {"answer"}:
                raise ValueError
            decision, answer = ("answer" if writing else reply["decision"]), reply["answer"]
            if (decision not in (route, "blocked") or not isinstance(answer, str) or len(answer) > 4000
                    or not _clean(answer)):
                raise ValueError
            if self._state(project_id, goal) != state or _agent(role) != (name, instruction):
                raise CoreError(_CHANGED)
            if decision == "desktop" and not writing:
                # Единственная отправка. Никакой сгенерированный моделью текст не исполняется.
                request = f"Роль {name}. Только этот шаг в пределах прав проекта.\n" + packet["task"]
                if binding["work_type"]:
                    require_profiles(step)
                    request += "\nКритерий шага · " + packet['criterion']
                    if binding["work_type"] in ("blender_model", "unreal_scene"):
                        tools = "blender_session и затем blender_stats" if role == "blender" else "ue_session"
                        request += (f"\nТолько чтение. Вызови {tools} через editor_call с пустыми аргументами "
                                    "по одному разу, без изменений. Если замера не хватает, сообщи ограничение.")
                    elif binding["work_type"] in ("figma_layout", "figma_tokens"):
                        details = ("figma_tree с явным node_id и depth 1" if binding["work_type"] == "figma_layout"
                                   else "figma_token_snapshot с limit 100, без смещения и фильтра по тексту")
                        request += (f"\nFigma. Только чтение в подтверждённой сессии. Один раз вызови {details}."
                                    " Укажи только факты этого среза. Если данных недостаточно, сообщи ограничение.")
                    else:
                        request += "\nПосле действия перечитай результат. Ожидается " + contract["criterion"]["observable"]
                if can_submit is not None and not can_submit():
                    raise DispatchCancelled("Передача остановлена.")
                if 'operation_id' in step or 'idempotency_key' in step:
                    operation=step['operation_id']
                    key=step['idempotency_key']
                    if (not _JOB.fullmatch(operation) or not re.fullmatch('[0-9a-f]{64}',key)
                            or can_submit is None or not can_submit.begin_publish()):
                        raise DispatchCancelled("Передача остановлена.")
                    return self.core.submit(project_id,request,operation_id=operation,idempotency_key=key)
                return self.core.submit(project_id, request)
            if can_submit is not None and not can_submit():
                raise DispatchCancelled("Передача остановлена.")
            return _remember(project_id, name, selected, _clean(answer), facts, decision == "blocked", contract)
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            raise CoreError("Роль не завершила локальный шаг. Проверьте модель и профиль СТРИМа.") from None

    def result(self, project_id: str, job_id: str, *, idempotency_key=None) -> dict:
        if _id(project_id) != project_id or not isinstance(job_id, str) or not _JOB.fullmatch(job_id):
            raise CoreError(_ERROR)
        try:
            result = _local_result(job_id) if idempotency_key is None else None
            if result is None:
                receipt = (self.core.receipt(job_id,project_id=project_id,idempotency_key=idempotency_key)
                           if idempotency_key is not None else self.core.receipt(job_id))
                result = {k: receipt[k] for k in ("projectId", "status", "summary")}
                result["evidence"] = []
                if idempotency_key is not None and receipt.get("state")=="accepted":
                    result["state"]="accepted"
                if result["status"] == "pending" and result["projectId"] == "":
                    return result
                if result["projectId"] == project_id and result["status"] == "answered":
                    result["evidence"] = _evidence(project_id, job_id, receipt.get("turnId"))
            if result["projectId"] != project_id:
                raise CoreError(_CHANGED)
            result["summary"] = _clean(result["summary"])
            return result
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            raise CoreError(_ERROR) from None
