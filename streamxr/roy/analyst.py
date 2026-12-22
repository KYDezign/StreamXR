"""Ответ на вопрос по переданным строкам, без доступа к исполнителю и его инструментам."""

from contextlib import closing, nullcontext
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
import time


_UNAVAILABLE = "Не удалось получить ответ локальной модели. Проверьте её доступность в СТРИМе."
_MISSING = "В сводке нет ответа на этот вопрос."
_LIMIT = 2 * 1024 * 1024
from . import prompts


def _pins():
    rows = json.loads((Path(__file__).resolve().parents[2] / "ontology/roy_models.json").read_bytes())
    pins = {}
    for row in rows:
        name = row["name"]
        if (name not in ("qwen3.5:9b", "qwen2.5-coder:14b") or name in pins
                or not re.fullmatch(r"[a-f0-9]{64}", row["digest"]) or row["quantization"] != "Q4_K_M"):
            raise ValueError(_UNAVAILABLE)
        pins[name] = (row["digest"], row["quantization"])
    return pins


_PINNED = _pins()
_HOSTS = {f"{scheme}{host}{port}{suffix}"
          for scheme in ("", "http://") for host in ("127.0.0.1", "localhost", "[::1]")
          for port in ("", ":11434") for suffix in ("", "/")}


def _request(path: str, payload: dict | None, deadline: float) -> dict:
    # Не подставляем OLLAMA_HOST в адрес даже при локальном значении.
    host = os.environ.get("OLLAMA_HOST", "").strip().lower()
    if host and host not in _HOSTS:
        raise ValueError(_UNAVAILABLE)
    if payload is None:
        if path not in ("/api/tags", "/api/ps"):
            raise ValueError(_UNAVAILABLE)
    else:
        model = payload.get("model")
        if (path not in ("/api/show", "/api/chat", "/api/generate")
                or not isinstance(model, str) or model not in _PINNED):
            raise ValueError(_UNAVAILABLE)
        if path in ("/api/chat", "/api/generate"):
            # Повторный снимок под общим замком непосредственно перед использованием слота.
            live = _request("/api/ps", None, deadline).get("models")
            if not isinstance(live, list) or len(live) > 1:
                raise ValueError(_UNAVAILABLE)
            if live:
                _local(live[0], model, inventory=True)
            if path == "/api/generate" and (not live or payload != {"model": model, "keep_alive": 0, "stream": False}):
                raise ValueError(_UNAVAILABLE)
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ValueError(_UNAVAILABLE)
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    # Адрес задан здесь. HTTPConnection не читает настройки прокси и не следует редиректам.
    from . import activity
    context = activity.track("local",model,"") if path=="/api/chat" else nullcontext()
    with context:
        with closing(HTTPConnection("127.0.0.1", 11434, timeout=remaining)) as conn:
            conn.set_debuglevel(0)
            conn.request("GET" if body is None else "POST", path, body, {"Content-Type": "application/json"})
            with conn.getresponse() as response:
                if response.status != 200:
                    raise ValueError(_UNAVAILABLE)
                raw = response.read(_LIMIT + 1)
        if len(raw) > _LIMIT or time.monotonic() >= deadline:
            raise ValueError(_UNAVAILABLE)
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or "error" in data:
            raise ValueError(_UNAVAILABLE)
        return data


def _local(info: dict, model: str, *, inventory=False) -> None:
    if not isinstance(info, dict) or not isinstance(model, str) or model not in _PINNED:
        raise ValueError(_UNAVAILABLE)
    digest, quantization = _PINNED[model]
    for obj in (info, info.get("details", {}), info.get("model_info", {})):
        if not isinstance(obj, dict) or any(obj.get(k) not in (None, "") for k in ("remote_host", "remote_model")):
            raise ValueError(_UNAVAILABLE)
    if any(info.get(k, model) != model for k in ("model", "name")):
        raise ValueError(_UNAVAILABLE)
    # /api/tags и /api/ps возвращают digest манифеста, /api/show — только параметры.
    if inventory or "name" in info:
        if info.get("name") != model or info.get("digest") != digest:
            raise ValueError(_UNAVAILABLE)
    elif "digest" in info and info["digest"] != digest:
        raise ValueError(_UNAVAILABLE)
    if inventory or "name" in info or "capabilities" in info or "details" in info:
        if info.get("details", {}).get("quantization_level") != quantization:
            raise ValueError(_UNAVAILABLE)


def _select(question: str, lines: list[str], model: str) -> str:
    from . import models
    deadline = time.monotonic() + 25
    tags = _request("/api/tags", None, deadline).get("models")
    if not isinstance(tags, list):
        raise ValueError(_UNAVAILABLE)
    matches = [t for t in tags if isinstance(t, dict) and t.get("name") == model]
    if len(matches) != 1:
        raise ValueError(_UNAVAILABLE)
    _local(matches[0], model)
    info = _request("/api/show", {"model": model}, deadline)
    _local(info, model)
    capabilities = info.get("capabilities")
    if not isinstance(capabilities, list) or "completion" not in capabilities:
        raise ValueError(_UNAVAILABLE)

    # Содержимое вопроса впервые передаётся только после обеих проверок.
    evidence = {"question": question, "overview": dict(enumerate(lines, start=1))}
    indices = {"type": "array", "maxItems": 5,
               "items": {"type": "integer", "minimum": 1, "maximum": len(lines)}}
    reply = _request("/api/chat", {
        "model": model, "stream": False, "think": False, **models.lifetime(),
        "messages": [{"role": "system", "content": prompts.use("analyst")},
                     {"role": "user", "content": json.dumps(evidence, ensure_ascii=False)}],
        "format": {"type": "object", "properties": {"lines": indices},
                   "required": ["lines"], "additionalProperties": False},
        "options": {"temperature": 0, "num_predict": 400, "num_ctx": 8192},
    }, deadline)
    _local(reply, model)
    message = reply.get("message")
    if (reply.get("model") != model or reply.get("done") is not True or reply.get("done_reason", "stop") != "stop"
            or not isinstance(message, dict) or message.get("role") != "assistant" or message.get("tool_calls")
            or not isinstance(message.get("content"), str)):
        raise ValueError(_UNAVAILABLE)
    selected = json.loads(message["content"])
    if not isinstance(selected, dict) or set(selected) != {"lines"}:
        raise ValueError(_UNAVAILABLE)
    numbers = selected["lines"]
    if (not isinstance(numbers, list) or len(numbers) > 5
            or any(type(i) is not int or not 1 <= i <= len(lines) for i in numbers)):
        raise ValueError(_UNAVAILABLE)
    # Не передаём наружу ни произвольный ответ модели, ни её рассуждения.
    return "\n".join(lines[i - 1] for i in sorted(set(numbers))) or _MISSING


def analyze(question: str, overview: str, model: str) -> str:
    """Выбрать факты из сводки. При недоступности модели облачная замена исключена."""
    from . import brain
    if (not isinstance(model, str) or (not brain.remote() and model not in _PINNED)
            or not isinstance(question, str) or not question.strip() or len(question) > 1800
            or not isinstance(overview, str) or len(overview) > 12000):
        raise ValueError(_UNAVAILABLE)
    lines = [line.strip() for line in overview.splitlines() if line.strip()]
    if not lines:
        return _MISSING
    try:
        if brain.remote():
            from . import planning
            shape=planning._object({"lines":{"type":"array","maxItems":5,
                       "items":{"type":"integer","minimum":1,"maximum":len(lines)}}})
            result=brain.infer(prompts.use("analyst"),{"question":question,"overview":dict(enumerate(lines,1))},shape,400)
            return "\n".join(lines[i-1] for i in sorted(set(result["lines"]))) or _MISSING
        from . import models
        with models.session(model, wait=0.1):
            return _select(question.strip(), lines, model)
    except (HTTPException, OSError, ValueError, RecursionError):
        failure = ValueError(_UNAVAILABLE)
    # Не сохраняем исключение транспорта с содержимым исходного запроса.
    raise failure
