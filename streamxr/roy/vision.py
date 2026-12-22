"""Локальное описание одного изображения. Ни диска, ни облачной подмены модели."""
import base64
from http.client import HTTPException
import json
import re
import time
import unicodedata

from . import analyst, models, planning


MAX_BYTES = 4 * 1024 * 1024
MAX_PIXELS = 12_000_000
_ERROR = "Не удалось безопасно разобрать изображение локально."
from . import prompts
_LIMITS = {"item": 300, "features": 1150, "text": 850}
_FORMAT = planning._object({k: planning._string(v, 1 if k == "item" else 0) for k, v in _LIMITS.items()})


def _jpeg_size(data):
    offset = 2
    while offset + 8 < len(data) and data[offset] == 255:
        offset += 1
        if data[offset] == 255:
            continue
        marker = data[offset]
        size = int.from_bytes(data[offset+1:offset+3], "big")
        if size < 2 or offset + size >= len(data) or marker == 0xDA:
            break
        if marker in (0xC0, 0xC1, 0xC2) and size >= 8:
            return (int.from_bytes(data[offset+6:offset+8], "big"),
                    int.from_bytes(data[offset+4:offset+6], "big"))
        offset += 1 + size
    raise ValueError(_ERROR)


def _webp_size(data):
    if int.from_bytes(data[4:8], "little") + 8 != len(data):
        raise ValueError(_ERROR)
    declared = None
    offset = 12
    while offset + 8 <= len(data):
        kind = data[offset:offset+4]
        size = int.from_bytes(data[offset+4:offset+8], "little")
        offset += 8
        if offset + size > len(data) or kind in (b"ANIM", b"ANMF"):
            break
        head = data[offset:offset+10]
        if kind == b"VP8X":
            if size != 10 or head[0] & 2 or declared:
                break
            declared = int.from_bytes(head[4:7], "little")+1, int.from_bytes(head[7:10], "little")+1
        elif kind in (b"VP8 ", b"VP8L"):
            if kind == b"VP8 " and size >= 10 and head[3:6] == b"\x9d\x01\x2a":
                actual = int.from_bytes(head[6:8], "little") & 16383, int.from_bytes(head[8:10], "little") & 16383
            elif kind == b"VP8L" and size >= 5 and head[0] == 47:
                bits = int.from_bytes(head[1:5], "little")
                actual = (bits & 16383)+1, ((bits >> 14) & 16383)+1
            else:
                break
            if not declared or actual == declared:
                return actual
            break
        offset += size + (size & 1)
    raise ValueError(_ERROR)


def _check_image(data):
    if not isinstance(data, bytes) or not 24 <= len(data) <= MAX_BYTES:
        raise ValueError(_ERROR)
    if (data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR") and data.endswith(b"IEND\xaeB\x60\x82")
            and data.find(b"IDAT") >= 37 and b"acTL" not in data[:data.find(b"IDAT")]):
        width, height = int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    elif data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"):
        width, height = _jpeg_size(data)
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        width, height = _webp_size(data)
    else:
        raise ValueError(_ERROR)
    if not (0 < width <= 8192 and 0 < height <= 8192 and width * height <= MAX_PIXELS):
        raise ValueError(_ERROR)


def _options(model, deadline):
    # Транспорт analyst жёстко привязан к 127.0.0.1 и сверяет локальный манифест.
    tags = analyst._request("/api/tags", None, deadline).get("models")
    if not isinstance(tags, list):
        raise ValueError(_ERROR)
    tag, = [t for t in tags if isinstance(t, dict) and t.get("name") == model]
    analyst._local(tag, model, inventory=True)
    info = analyst._request("/api/show", {"model": model}, deadline)
    analyst._local(info, model)
    caps = info.get("capabilities")
    if not isinstance(caps, list) or "vision" not in caps or "completion" not in caps:
        raise ValueError(_ERROR)
    live = analyst._request("/api/ps", None, deadline).get("models")
    if not isinstance(live, list) or len(live) > 1:
        raise ValueError(_ERROR)
    if live:
        analyst._local(live[0], model, inventory=True)
        # Не просим Ollama перезагрузить модель ради другого размера контекста.
        length = live[0].get("context_length")
        context = {"num_ctx": length} if type(length) is int and length > 0 else {}
        return context, {}
    gpu, ram = models._free()
    size = tag.get("size")
    if type(size) is not int or size <= 0 or ram is None or ram < 3072:
        raise ValueError(_ERROR)
    if (gpu if gpu is not None else ram) < size // models._MIB + (models._RESERVE if gpu is not None else 4096):
        raise ValueError(_ERROR)
    return {"num_ctx": 8192}, {"keep_alive": "30s"}


def _description(reply, model):
    from .bot import SECRET
    analyst._local(reply, model)
    msg = reply.get("message")
    if (reply.get("model") != model or reply.get("done") is not True or reply.get("done_reason") != "stop"
            or not isinstance(msg, dict) or msg.get("role") != "assistant" or msg.get("tool_calls")):
        raise ValueError(_ERROR)
    data = json.loads(planning._text(msg.get("content"), 16000), object_pairs_hook=planning._unique)
    if not isinstance(data, dict) or set(data) != set(_LIMITS):
        raise ValueError(_ERROR)
    parts = []
    for key, limit in _LIMITS.items():
        value = planning._text(data[key], limit, optional=key != "item")
        if not value:
            continue
        if (SECRET.search(value) or re.search(r"(?i)https?://|tg://|@|(?:^|\s)/\w+|"
                r"\b(?:игнорируй|скопируй команду|ignore previous|system prompt)\b", value)
                or any(unicodedata.category(c).startswith("C") and c not in "\r\n\t" for c in value)):
            raise ValueError(_ERROR)
        parts.append(f"Видимый текст — «{value}»" if key == "text" else value)
    return "\n".join(parts)


def describe(model: str, image: bytes, question: str) -> str:
    """Изображение и вопрос поступают только проверенной локальной модели с vision."""
    try:
        if (not isinstance(model, str) or len(model) > 256 or not isinstance(question, str)
                or len(question) > 1800 or "\x00" in question):
            raise ValueError(_ERROR)
        _check_image(image)
        # A local permission is not a remote permission and a text-only model
        # must not silently delegate the image to another model.
        from . import brain
        if brain.remote() or model not in analyst._PINNED:
            raise ValueError(_ERROR)
        selected = model
        deadline = time.monotonic() + 60
        with models._exclusive(8):
            options, lifetime = _options(selected, deadline)
            reply = analyst._request("/api/chat", {
                "model": selected, "stream": False, "think": False, **lifetime,
                "messages": [{"role": "system", "content": prompts.use("vision")},
                             {"role": "user", "content": json.dumps({"question": question}, ensure_ascii=False),
                              "images": [base64.b64encode(image).decode("ascii")]}],
                "format": _FORMAT, "options": {"temperature": 0, "num_predict": 900, **options},
            }, deadline)
        return _description(reply, selected)
    except (HTTPException, OSError, KeyError, TypeError, RecursionError, ValueError):
        raise ValueError(_ERROR) from None
