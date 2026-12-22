"""Локальный клиент Роя. Не переключает проект, провайдера и права."""
from http.client import HTTPConnection, HTTPException
import hashlib
import json
import os
from pathlib import Path
import re
import time
from uuid import uuid4

from streamxr.memory.redact import clean
from streamxr.runtime.figma_mcp_auth import local_key


class CoreError(RuntimeError):
    """Сообщение без внутренней диагностики и содержимого запросов."""


_OFFLINE = "Нет связи со СТРИМом. Проверьте приложение и подключение MCP."
_CHANGED = "Не удалось подтвердить активный проект. Проверьте выбор в СТРИМе."
_INVALID = "СТРИМ не подтвердил результат операции."
_JOB = re.compile(r"[0-9a-f]{32}")
_PROJECT = re.compile(r"[\w.-]{1,128}")
_MAX_AGE = 15


def _object(raw):
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        raise CoreError(_INVALID) from None
    if not isinstance(data, dict):
        raise CoreError(_INVALID)
    return data


def _call(name, arguments=None):
    ref = uuid4().hex
    payload = {"jsonrpc": "2.0", "id": ref, "method": "tools/call",
               "params": {"name": name, "arguments": arguments or {}}}
    # HTTPConnection не использует настройки прокси, не следует перенаправлениям и не повторяет POST.
    # sx_editor ждёт квитанцию до 9,6 с. Долгое чтение проверяется по тому же ID.
    http = HTTPConnection("127.0.0.1", 8766, timeout=12 if name == "sx_editor" else 8)
    try:
        http.request("POST", "/mcp", json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                     {"Authorization": "Bearer " + local_key(), "Content-Type": "application/json",
                      "Accept": "application/json"})
        response = http.getresponse()
        if response.status != 200:
            raise CoreError(_OFFLINE)
        body = response.read(1_048_577)
        if len(body) > 1_048_576:
            raise CoreError(_INVALID)
    except (OSError, HTTPException, ValueError):
        raise CoreError(_OFFLINE) from None
    finally:
        http.close()
    reply = _object(body)
    result = reply.get("result")
    if (reply.get("jsonrpc") != "2.0" or reply.get("id") != ref or "error" in reply
            or not isinstance(result, dict) or result.get("isError")):
        raise CoreError(_INVALID)
    content = result.get("content")
    if not isinstance(content, list) or len(content) != 1 or not isinstance(content[0], dict):
        raise CoreError(_INVALID)
    text = content[0].get("text")
    if content[0].get("type") != "text" or not isinstance(text, str) or not text.strip() or text.startswith("Ошибка:"):
        raise CoreError(_INVALID)
    return text.strip()


def _id(value):
    if type(value) not in (int, str) or not _PROJECT.fullmatch(str(value)) or str(value) in (".", ".."):
        raise CoreError(_CHANGED)
    return str(value)


def _public(text):
    text = clean(text)
    text = re.sub(r"\b\d{6,}:[\w-]{25,}|\b[a-fA-F0-9]{64}\b", "[скрыто]", text)
    return text.strip()


def _heartbeat():
    # Только рабочий профиль установленного приложения. Пути из сообщений и поля карточек не используются.
    try:
        profile = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "StreamXR" / "data" / "profile"
        path = profile / "stream-core" / "mcp" / "desktop.json"
        if not profile.is_absolute() or path.resolve(strict=True) != path:
            raise CoreError(_OFFLINE)
        with path.open("rb") as stream:
            raw = stream.read(1_048_577)
    except (OSError, KeyError, RuntimeError):
        raise CoreError(_OFFLINE) from None
    if len(raw) > 1_048_576:
        raise CoreError(_INVALID)
    hb = _object(raw)
    ui = hb.get("interface")
    seen = hb.get("seen")
    if (not isinstance(ui, dict) or ui.get("app") != "StreamXR Desktop"
            or type(seen) not in (int, float) or not 0 <= time.time() - seen < _MAX_AGE):
        raise CoreError(_OFFLINE)
    if (type(hb.get("ready")) is not bool or type(hb.get("actionsReady")) is not bool
            or not isinstance(ui.get("projects"), list)):
        raise CoreError(_INVALID)
    projects = {}
    for row in ui["projects"]:
        if not isinstance(row, dict):
            raise CoreError(_INVALID)
        key = _id(row.get("id"))
        name = row.get("name")
        if (key in projects or not isinstance(name, str) or not name.strip() or not name.isprintable()
                or len(name) > 200 or "/" in name or "\\" in name):
            raise CoreError(_CHANGED)
        projects[key] = name
    active = _id(ui["projectId"]) if ui.get("projectId") is not None else ""
    if hb.get("project") != projects.get(active, "") or ui.get("project") != hb["project"]:
        raise CoreError(_CHANGED)
    return {"projectId": active, "projects": projects, "project": hb["project"], "version": hb.get("version"),
            "ready": hb["ready"], "actions": hb["actionsReady"], "model": ui.get("model") or "?",
            "provider": ui.get("provider") or "?", "providerId": ui.get("providerId"),
            "view": ui.get("view"), "mode": ui.get("modeId"), "session": ui.get("chatSession"), "selectedChat": ui.get("selectedChat")}


def _snapshot():
    # sx_desktop не возвращает ID. Сверяем ответ с двумя снимками, включая ID, сессию и модель.
    first = _heartbeat()
    rows = _call("sx_desktop").splitlines()
    state = _heartbeat()
    if state != first:
        raise CoreError(_CHANGED)
    if len(rows) != 8:
        raise CoreError(_INVALID)
    age = re.fullmatch(r"heartbeat: (\d{1,3}) с назад", rows[4])
    if not age or int(age[1]) >= _MAX_AGE:
        raise CoreError(_OFFLINE)
    labels = [("проект", "project"), ("готов", "ready"), ("действия", "actions"),
              ("версия", "version"), ("вид", "view"), ("модель", "model"), ("провайдер", "provider")]
    for line, (label, key) in zip(rows[:4] + rows[5:], labels, strict=True):
        value = state[key]
        if type(value) is bool:
            value = str(value).lower()
        if not isinstance(value, str) or line != f"{label}: {value}":
            raise CoreError(_CHANGED)
    return state


def _active(state, project_id):
    if not project_id or state["projectId"] != project_id or project_id not in state["projects"]:
        raise CoreError(_CHANGED)
    if not state["actions"]:
        raise CoreError("СТРИМ пока не принимает команды.")


def _local(state):
    model = state["model"]
    return (state["providerId"] in ("local", "ollama") and model.strip() not in ("", "?")
            and "cloud" not in re.split(r"[/.:_-]", model.casefold()))


def _binding(project_id, operation_id, key):
    if (not isinstance(project_id, str) or _id(project_id) != project_id
            or not isinstance(operation_id, str) or not _JOB.fullmatch(operation_id)
            or not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{64}", key)):
        raise CoreError(_INVALID)
    return {"id": operation_id, "projectId": project_id,
            "keyHash": hashlib.sha256(key.encode("ascii")).hexdigest()}


def _claim(path, value):
    """Публикация целого файла без замены ранее принятого решения."""
    temp = path.with_name(uuid4().hex + ".tmp")
    with temp.open("xb") as stream:
        stream.write(json.dumps(value, separators=(",", ":")).encode())
        stream.flush()
        os.fsync(stream.fileno())
    try:
        try:
            os.link(temp, path)
        except FileExistsError:
            if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_size > 4096:
                return False
            return _object(path.read_bytes()) == value
        return True
    finally:
        temp.unlink(missing_ok=True)


class Core:
    supports_operation_id = True
    supports_goal_plans = True

    @staticmethod
    def cancel_submission(project_id: str, operation_id: str, idempotency_key: str) -> bool:
        """True подтверждает запрет публикации. Уже принятое поручение не удаляется."""
        owner = _binding(project_id, operation_id, idempotency_key)
        try:
            directory = (Path(os.environ["LOCALAPPDATA"]) / "Programs" / "StreamXR"
                         / "data" / "profile" / "stream-core" / "mcp")
            root = directory / "submissions"
            if not directory.is_absolute() or directory.resolve(strict=True) != directory:
                return False
            root.mkdir(mode=0o700, exist_ok=True)
            if root.resolve(strict=True) != root:
                return False
            if any((directory / sub / (operation_id + ".json")).exists() for sub in ("inbox", "active", "results")):
                return False
            decision = root / (operation_id + ".json")
            if decision.exists() and not (root / ("key-" + owner["keyHash"] + ".json")).is_file():
                return False
            if not _claim(root / ("key-" + owner["keyHash"] + ".json"), owner):
                return False
            return _claim(decision, {**owner, "status": "cancelled"})
        except (OSError, KeyError, RuntimeError, ValueError):
            return False

    def chat_model(self) -> str:
        """Для разговора без данных проекта достаточно выбранной локальной модели."""
        state = _snapshot()
        if not _local(state):
            raise CoreError("Выберите локальную модель в СТРИМе.")
        return state["model"]

    def status(self, project_id: str | None = None) -> dict:
        state = _snapshot()
        if project_id is not None:
            _active(state, project_id)
        ready = bool(state["ready"] and state["projectId"] and _local(state))
        workspace = state["view"] == "workspace"
        return {"ready": ready and workspace, **({} if workspace else {"textReady": ready}),
                "actions": state["actions"],
                **{field: _public(state[field]) for field in ("project", "version", "model", "provider")}}

    def ensure_workspace(self, project_id, title, root):
        """For an explicit owner order only. Verify a durable card by ID, never parse the description."""
        root=Path(root)
        if not root.is_absolute() or not root.is_dir() or root.resolve(strict=True)!=root:
            raise CoreError(_INVALID)

        def call(action,**args):
            line=_call('sx_action',{'action':action,'arguments':dict(id=project_id,**args)})
            match=re.fullmatch(r'действие поставлено: ([a-f0-9]{32}) \('+action+r'\)',line)
            if not match:
                raise CoreError(_INVALID)
            reply=_object(_call('sx_result',dict(id=match[1],wait_seconds=6)))
            card=reply.get("data")
            if (reply.get("action")!=action or reply.get("id")!=match[1] or reply.get("status")!="answered"
                    or not isinstance(card,dict) or card.get('id')!=project_id or card.get('name')!=title
                    or not isinstance(card.get('path'),str)):
                raise CoreError('СТРИМ не подтвердил папку проекта. Проверьте паспорт и права.')
            return card

        before=call("read_project")
        if not before["path"]:
            if self.status(project_id)['project']!=title:
                raise CoreError(_CHANGED)
            call("connect_project",path=root.as_posix())
        elif Path(before["path"])!=root:
            raise CoreError("Проект уже связан с другой папкой.")
        after=call("read_project")
        if (Path(after["path"])!=root or before.get('description')!=after.get('description')
                or self.status(project_id)['project']!=title):
            raise CoreError(_CHANGED)
        return True

    def projects(self) -> list[dict]:
        return [{"id": key, "name": _public(name)} for key, name in _snapshot()["projects"].items()]

    def jobs(self) -> str:
        # Идентификаторы и названия чужих поручений не передаём.
        lines = _call("sx_jobs").splitlines()
        counts = re.fullmatch(r"inbox: (\d+)\nactive: (\d+)\nresults: (\d+)", "\n".join(lines[:3]))
        if not counts:
            raise CoreError(_INVALID)
        running = re.fullmatch(r"выполняется: (\d+), без подтверждения: (\d+)", lines[3]) if len(lines) > 3 else None
        if not running:
            raise CoreError(_INVALID)
        return (f"В очереди {counts[1]} · выполняется {running[1]} · "
                f"без подтверждения {running[2]} · результатов {counts[3]}")

    def backlog(self, project_id: str) -> str:
        # sx_backlog привязан к одному фиксированному проекту. list_tasks возвращает фактический ID.
        before = _snapshot()
        _active(before, project_id)
        rows = []
        offset = 0
        total = None
        deadline = time.monotonic() + 16
        while len(rows) < 8:
            if time.monotonic() >= deadline:
                raise CoreError("СТРИМ не успел вернуть список задач.")
            receipt = _object(_call("sx_action", {"action": "list_tasks", "arguments": {"offset": offset}}))
            page = receipt.get("data")
            if receipt.get("status") != "answered" or not isinstance(page, dict):
                raise CoreError("СТРИМ не подтвердил список задач.")
            if _id(page.get("project")) != project_id:
                raise CoreError(_CHANGED)
            tasks = page.get("tasks")
            if not isinstance(tasks, list) or type(page.get("total")) is not int:
                raise CoreError(_INVALID)
            if total is not None and total != page["total"]:
                raise CoreError("Список задач изменился во время чтения.")
            total = page["total"]
            for row in tasks:
                if not isinstance(row, dict):
                    raise CoreError(_INVALID)
                title = row.get("title")
                status = row.get("status")
                if status not in ("doing", "todo", "blocked", "open") or not isinstance(title, str) or not title.strip():
                    continue
                number = _id(row.get("id"))
                label = {"doing": "в работе", "blocked": "заблокирована"}.get(status, "открыта")
                rows.append(f"{number} · {label} · " + " ".join(_public(title).split())[:240])
                if len(rows) == 8:
                    break
            offset += len(tasks)
            if offset == total and page.get("nextOffset") is None:
                break
            if (not tasks or offset >= total or type(page.get("nextOffset")) is not int
                    or page["nextOffset"] != offset):
                raise CoreError(_INVALID)
        after = _heartbeat()
        _active(after, project_id)
        if after["project"] != before["project"]:
            raise CoreError(_CHANGED)
        return "\n".join(rows) or "Открытых задач нет."

    def submit(self, project_id: str, request: str, *, operation_id=None, idempotency_key=None) -> str:
        keyed = operation_id is not None or idempotency_key is not None
        if keyed:
            _binding(project_id, operation_id, idempotency_key)
        if not isinstance(request, str) or not request.strip():
            raise CoreError("Нужен непустой текст поручения.")
        text = request.strip() + "\n\nТолько локально, без облака."
        if len(text.encode("utf-16-le", errors="surrogatepass")) > 24_000:
            raise CoreError("Сократите текст поручения.")
        state = _snapshot()
        _active(state, project_id)
        if not state["ready"] or state["view"] != "workspace":
            raise CoreError("Откройте чат выбранного проекта и дождитесь готовности СТРИМа.")
        if not _local(state):
            raise CoreError("Выберите локальную модель в СТРИМе.")
        # Сервер сверяет пару ID/имя, а редактор повторно проверяет ID перед началом работы.
        arguments = {"projectId": project_id, "project": state["project"]}
        if keyed:
            # Старый получатель отклонит отсутствие request до записи в очередь.
            arguments.update(operationRequest=text, operationId=operation_id, idempotencyKey=idempotency_key)
        else:
            arguments["request"] = text
        try:
            answer = _call("sx_submit", arguments)
        except CoreError:
            raise CoreError("Отправка не подтверждена. Проверьте очередь в СТРИМе перед повтором.") from None
        match = re.fullmatch(r"поручение поставлено: ([0-9a-f]{32})", answer.splitlines()[0])
        if not match or (keyed and match[1] != operation_id):
            raise CoreError("Нет номера поручения. Проверьте очередь в СТРИМе перед повтором.")
        return match[1]

    def editor_read(self, project_id, job_id, key, editor, turn, chat_session, *, figma=None):
        """Повтор только штатных чтений исходного хода. Аргументы редактора задаёт СТРИМ."""
        _binding(project_id, job_id, key)
        tool = {"unreal": "ue_session", "blender": "blender_stats"}.get(editor)
        if editor == "figma" and figma:
            file_key, tool = figma
            if tool not in ("figma_tree", "figma_token_snapshot") or not re.fullmatch(r"[a-zA-Z0-9_-]{8,100}", file_key):
                raise CoreError(_INVALID)
        state = _snapshot()
        _active(state, project_id)
        if (not tool or not state["ready"] or state["view"] != "workspace" or not _local(state)
                or not isinstance(chat_session, str) or not chat_session or state["session"] != chat_session
                or not isinstance(turn, str) or not re.fullmatch(r"t[a-z0-9-]{1,80}", turn)):
            raise CoreError(_CHANGED)
        challenge = uuid4().hex
        request = {"operationId": job_id, "idempotencyKey": key, "challenge": challenge}
        action = "editor_operation"
        if editor == "figma":
            action = "figma_read"
            request.update(projectId=project_id, model=state["model"])
            result = _object(_call("sx_action", {"action": action, "arguments": {
                "file": file_key, "tool": tool, "arguments": {"royReadback": request}}}))
        else:
            result = _object(_call("sx_editor", {"client": "roy-readback", "model": state["model"],
                "projectId": project_id, "editor": editor, "tool": tool, "arguments": request}))
        ref = result.get("id")
        if not isinstance(ref, str) or not _JOB.fullmatch(ref) or ref == job_id:
            raise CoreError(_INVALID)
        if result.get("status") == "pending" and result.get("next") == "sx_result":
            # Второй запуск редакторской операции запрещён.
            result = _object(_call("sx_result", {"id": ref, "wait_seconds": 6}))
            if result.get("action") != action:
                raise CoreError(_INVALID)
        data = result.get("data")
        if (result.get("status") != "answered" or result.get("id") != ref or not isinstance(data, dict)
                or data.get("operationId") != job_id or data.get("projectId") != project_id
                or data.get("operation") != tool or data.get("turnId") != turn
                or data.get("challenge") != challenge or type(data.get("count")) is not int
                or data["count"] < 0 or _snapshot() != state):
            raise CoreError(_CHANGED)
        return ref, data["count"], data.get("revision")

    def result(self, job_id: str, *, idempotency_key=None, project_id=None) -> dict:
        result = self.receipt(job_id, idempotency_key=idempotency_key, project_id=project_id)
        result.pop("turnId", None)
        return result

    def receipt(self, job_id: str, *, idempotency_key=None, project_id=None, require_editor=False) -> dict:
        """Для сверки с журналом нужен номер хода. Черновики шагов из ответа не используем."""
        if not isinstance(job_id, str) or not _JOB.fullmatch(job_id):
            raise CoreError("Неверный номер поручения.")
        args = {"id": job_id, "wait_seconds": 0}
        owner = None
        if idempotency_key is not None:
            owner = _binding(project_id, job_id, idempotency_key)
            args.update(projectId=project_id, idempotencyKey=idempotency_key)
        raw = _call("sx_result", args)
        if not owner and raw.startswith("результата пока нет:"):
            return {"status": "pending", "summary": "Результат пока не получен.", "projectId": ""}
        receipt = _object(raw)
        status = receipt.get("status")
        # Старый sx_editor сохранял произвольные arguments. Не передаём ему ключ операции.
        version = "figmaReadbackVersion" if require_editor == "figma" else "editorReadbackVersion"
        if require_editor and (not owner or type(receipt.get(version)) is not int or receipt[version] != 1):
            raise CoreError(_INVALID)
        if receipt.get("id") != job_id or "action" in receipt:
            raise CoreError(_INVALID)
        if owner:
            if receipt.get("keyHash") != owner["keyHash"]:
                raise CoreError(_INVALID)
            if status == "pending":
                state = receipt.get("state")
                expected = "" if state == "missing" else project_id
                if state not in ("missing", "accepted") or receipt.get("projectId") != expected:
                    raise CoreError(_INVALID)
                pending = {"status": status, "state": state, "summary": "Результат пока не получен.",
                           "projectId": expected}
                if state == "accepted" and receipt.get("progress") == "active":
                    pending["progress"] = "active"
                return pending
        elif "keyHash" in receipt or "submissionHash" in receipt:
            raise CoreError(_INVALID)
        project = _id(receipt.get("projectId"))
        if project_id is not None and project != project_id:
            raise CoreError(_CHANGED)
        if status == "cancelled" and owner:
            return {"status": status, "summary": "Поручение отменено до передачи.", "projectId": project}
        if status not in ("answered", "interrupted", "error", "blocked"):
            raise CoreError(_INVALID)
        text = receipt.get("summary")
        summary = _public(text) if isinstance(text, str) else ""
        status = {"blocked": "failed", "interrupted": "cancelled"}.get(status, status)
        if status == "answered" and not summary:
            status = "error"
            summary = "СТРИМ вернул пустой ответ. Проверьте поручение в приложении."
        return {"status": status, "summary": summary or "Поручение не выполнено.", "projectId": project,
                "turnId": receipt.get("turnId")}
