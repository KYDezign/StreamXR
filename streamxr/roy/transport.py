"""Клиент Telegram Bot API. Решения о доступе и повторе запросов принимает Рой."""

from contextlib import closing
from http.client import HTTPException, HTTPSConnection
import json
import re
import secrets
import ssl


_COMMANDS = {
    "start": "Открыть меню",
    "help": "Как пользоваться ботом",
    "goal": "Поставить автономную цель",
    "goals": "Цели и результаты",
    "team": "Кто в команде Роя",
    "models": "Модели и распределение задач",
    "lessons": "Чему научился Рой",
    "pause": "Приостановить цель",
    "resume": "Продолжить цель",
    "stop": "Остановить цель",
    "status": "Состояние СТРИМа",
    "projects": "Доступные проекты",
    "backlog": "Открытые задачи проекта",
    "tasks": "Посмотреть мои задачи",
    "ask": "Задать вопрос",
    "task": "Поставить задачу",
    "result": "Получить результат",
    "cancel": "Снять черновик",
}
_UPDATES = ("message", "callback_query", "my_chat_member", "edited_message")
_MAX_RESPONSE = 8 * 1024 * 1024
_MAX_PHOTO = 4 * 1024 * 1024
_MAX_ATTACHMENT = 18 * 1024 * 1024
_DOCUMENT_PATH = re.compile(r"documents/[\w-]{1,200}(?:\.(?:md|txt))?", re.I | re.ASCII)
_PHOTO_PATH = re.compile(r"(?:photos|documents)/[\w-]{1,200}\.(?:jpe?g|png|webp)", re.I | re.ASCII)
_DOCUMENTS = frozenset("pptx docx xlsx odt odp ods rtf txt md json xml csv log srt vtt html pdf tsv yaml yml htm markdown jsonl rst".split())
_AUDIO = frozenset("ogg oga mp3 wav m4a aac flac webm".split())
_VIDEO = frozenset("webm mp4 mov mkv".split())
_ATTACHMENTS = _DOCUMENTS | _AUDIO | _VIDEO


def _attachment_path(suffix: str) -> re.Pattern:
    if not isinstance(suffix, str) or len(suffix) > 9 or not suffix.isascii():
        raise TransportError(400)
    ext = suffix.removeprefix(".").lower()
    if ext not in _ATTACHMENTS:
        raise TransportError(400)
    folders = ["documents"]
    if ext in _AUDIO:
        folders.append("audio")
    if ext in {"ogg", "oga", "mp3", "m4a"}:
        folders.extend(("voice", "voice_notes"))
    if ext in _VIDEO:
        folders.extend(("video", "videos", "video_notes"))
    # У голосовых Ogg Telegram может заменить расширение .ogg на .oga.
    ending = "(?:ogg|oga)" if ext in {"ogg", "oga"} else ext
    return re.compile(r"(?:" + "|".join(folders) + r")/[\w-]{1,200}\." + ending, re.ASCII | re.I)


def _photo_header(path: str, raw: bytes) -> bool:
    """Сверить расширение и структуру контейнера без распаковки пикселей."""
    ext = path.rsplit(".", 1)[1].lower()
    if ext == "png":
        return (len(raw) >= 57 and raw.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
                and b"IDAT" in raw and raw.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82"))
    if ext == "webp":
        return (len(raw) >= 26 and raw.startswith(b"RIFF") and raw[8:12] == b"WEBP"
                and int.from_bytes(raw[4:8], "little") == len(raw) - 8
                and raw[12:16] in (b"VP8 ", b"VP8L", b"VP8X")
                and 5 <= int.from_bytes(raw[16:20], "little") <= len(raw) - 20)
    if ext in ("jpg", "jpeg"):
        return (len(raw) >= 32 and raw.startswith(b"\xff\xd8\xff") and raw.endswith(b"\xff\xd9")
                and b"\xff\xda" in raw and any(marker in raw for marker in (b"\xff\xc0", b"\xff\xc1", b"\xff\xc2")))
    return False


class TransportError(Exception):
    """Без URL, токена, текста ответа или исключения сетевой библиотеки."""

    def __init__(self, code: int = 0, retry_after: int = 0):
        self.code = code
        self.retry_after = retry_after
        super().__init__({
            0: "Нет защищённого соединения с Telegram.",
            400: "Недопустимый запрос к Telegram.",
            401: "Telegram отклонил авторизацию.",
            408: "Превышено время ожидания Telegram.",
            409: "Другой получатель уже получает обновления Telegram.",
            429: "Telegram ограничил частоту запросов.",
            502: "Некорректный ответ Telegram.",
        }.get(code, "Запрос к Telegram отклонён."))


class RenderDeliveryUnknown(TransportError):
    """Фото могло дойти. Не отправлять повторно без сверки."""

    def __init__(self):
        super().__init__(502)
        self.args = ("Доставка рендера не подтверждена. Требуется сверка.",)


class ReviewDeliveryUnknown(TransportError):
    """Отправка могла состояться. Повторять её без сверки нельзя."""

    def __init__(self):
        super().__init__(502)
        self.args = ("Доставка архива не подтверждена. Требуется сверка.",)


_REVIEW_NAME = re.compile(r"Roy-(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}-[0-9a-fA-F]{7,12}\.zip")
_REVIEW_RESPONSE = 64 * 1024


def _review_fields(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError()
    return row


def _review_receipt(raw, chat_id, filename, size, reply_to):
    if not isinstance(raw,bytes) or not 1 <= len(raw) <= _REVIEW_RESPONSE:
        return None
    body = json.loads(raw.decode("utf-8"), object_pairs_hook=_review_fields)
    if not isinstance(body,dict) or body.get("ok") is not True or "error_code" in body:
        return None
    result = body.get("result")
    if not isinstance(result,dict):
        return None
    chat, doc, mid = result.get("chat"), result.get("document"), result.get("message_id")
    if (not isinstance(chat,dict) or chat.get("type") not in ("group", "supergroup")
            or type(chat.get("id")) is not int or chat["id"] != chat_id
            or not isinstance(doc,dict) or doc.get("file_name") != filename
            or type(doc.get("file_size")) is not int or doc["file_size"] != size
            or type(mid) is not int or not 0 < mid < 2**31):
        return None
    if reply_to is not None and "reply_to_message" in result:
        parent = result.get("reply_to_message")
        if (not isinstance(parent,dict) or type(parent.get("message_id")) is not int
                or parent["message_id"] != reply_to or mid <= reply_to):
            return None
        if "chat" in parent and (not isinstance(parent["chat"],dict) or parent["chat"].get("id") != chat_id):
            return None
    return mid


def _decode(status: int, raw: bytes, retry: str):
    failure = status if 400 <= status <= 599 else 502
    try:
        body = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        body = None
    if isinstance(body, dict):
        if status == 200 and body.get("ok") is True and "result" in body:
            return body["result"]
        code = body.get("error_code")
        if status == 200 and type(code) is int and 400 <= code <= 599:
            failure = code
        params = body.get("parameters")
        if isinstance(params, dict):
            delay = params.get("retry_after")
            if type(delay) is int and delay > 0:
                raise TransportError(failure, delay)
    delay = int(retry) if failure == 429 and re.fullmatch(r"[0-9]{1,9}", retry) else 0
    raise TransportError(failure, delay)


def _message_id(value: int) -> int:
    if type(value) is not int or not 1 <= value < 2**31:
        raise TransportError(400)
    return value


def _destination(chat_id: int, thread_id: int | None) -> dict:
    if type(chat_id) is not int or chat_id == 0:
        raise TransportError(400)
    target = {"chat_id": chat_id}
    if thread_id is not None:
        target["message_thread_id"] = _message_id(thread_id)
    return target


class Telegram:
    def __init__(self, token: str):
        if not isinstance(token, str) or not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
            raise TransportError(401)
        self._token = token
        self._tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self._tls.load_default_certs()

    def seen(self,chat,mid):
        return self._call("setMessageReaction",{"chat_id":chat,"message_id":mid,
                          "reaction":[{"type":"emoji","emoji":"👀"}],"is_big":False})

    def answered(self,chat,mid):
        return self._call("setMessageReaction",{"chat_id":chat,"message_id":mid,
                          "reaction":[{"type":"emoji","emoji":"👍"}],"is_big":False})

    def send_render_photo(self, chat_id: int, data: bytes, caption: str) -> int:
        """Один PNG в проверенную группу. Право и фиксация попытки у вызывающего."""
        if (type(chat_id) is not int or not -(2**52) < chat_id < 0
                or type(data) is not bytes or len(data) > 9_900_000
                or not _photo_header("render.png", data)
                or type(caption) is not str or self._token in caption or not caption.strip()
                or len(caption) > 1024 or re.search(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\ud800-\udfff]", caption)
                or len(caption.encode("utf-16-le")) > 2048):
            raise TransportError(400)
        w, h = (int.from_bytes(data[i:i+4], "big") for i in (16, 20))
        if min(w, h) <= 0 or w + h > 10_000 or max(w, h) > 20 * min(w, h):
            raise TransportError(400)
        boundary = "Roy" + secrets.token_hex(24)
        if boundary in caption or boundary.encode("ascii") in data:
            raise TransportError(400)
        body = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{chat_id}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="caption"\r\n\r\n{caption}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="render.png"\r\n'
            'Content-Type: image/png\r\n\r\n'
        ).encode("utf-8") + data + f"\r\n--{boundary}--\r\n".encode("ascii")
        headers = {"Content-Type": f"multipart/form-data; boundary={boundary}",
                   "Content-Length": str(len(body))}
        try:
            with closing(HTTPSConnection("api.telegram.org", timeout=40, context=self._tls)) as conn:
                conn.set_debuglevel(0)
                conn.request("POST", f"/bot{self._token}/sendPhoto", body, headers)
                with conn.getresponse() as response:
                    if 400 <= response.status < 500:
                        raise TransportError(response.status)
                    raw = response.read(_REVIEW_RESPONSE + 1)
                    if 200 <= response.status < 300 and len(raw) <= _REVIEW_RESPONSE:
                        packet = json.loads(raw.decode("utf-8"), object_pairs_hook=_review_fields)
                        message = packet["result"]
                        dest, sender = message["chat"], message["from"]
                        mid, photos = message["message_id"], message["photo"]
                        if (packet["ok"] is True and "error_code" not in packet
                                and type(dest["id"]) is int and dest["id"] == chat_id
                                and dest["type"] in ("group", "supergroup")
                                and sender["is_bot"] is True and type(sender["id"]) is int
                                and str(sender["id"]) == self._token.partition(":")[0]
                                and type(mid) is int and 0 < mid < 2**31
                                and message["caption"] == caption
                                and isinstance(photos, list) and photos
                                and all(isinstance(p["file_id"], str) and p["file_id"]
                                        and type(p["width"]) is int and p["width"] > 0
                                        and type(p["height"]) is int and p["height"] > 0 for p in photos)):
                            return mid
        except (HTTPException, OSError, KeyError, ValueError, TypeError, OverflowError, RecursionError):
            pass
        raise RenderDeliveryUnknown()

    def send_review_document(self, chat_id: int, filename: str, data: bytes, caption: str,
                             *, reply_to: int | None = None) -> int:
        """Одна отправка. Привязку группы проверяет вызывающий код до вызова."""
        plan = filename=="plan.md" and reply_to is not None
        if (type(chat_id) is not int or not -(2**52) < chat_id < 0
                or type(filename) is not str or len(filename) > 80 or not (plan or _REVIEW_NAME.fullmatch(filename))
                or type(data) is not bytes or not 1 <= len(data) <= 18_000_000
                or (not data.startswith("# СТРИМ и Рой".encode()) or len(data)>256*1024 if plan else not data.startswith(b"PK\x03\x04"))
                or type(caption) is not str or len(caption) > 1024 or self._token in caption
                or re.search(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\ud800-\udfff]",caption)
                or len(caption.encode("utf-16-le")) > 2048):
            raise TransportError(400)
        boundary = "Roy" + secrets.token_hex(24)
        if boundary in caption or boundary.encode("ascii") in data:
            raise TransportError(400)
        fields = [("chat_id", str(chat_id)), ("caption", caption)]
        if reply_to is not None:
            fields.append(("reply_parameters", json.dumps({
                "message_id": _message_id(reply_to), "allow_sending_without_reply": False,
            })))
        prefix = "".join(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'
                         f'{value}\r\n' for name,value in fields)
        mime="text/markdown" if plan else "application/zip"
        prefix += (f'--{boundary}\r\nContent-Disposition: form-data; name="document"; '
                   f'filename="{filename}"\r\nContent-Type: {mime}\r\n\r\n')
        payload = b"".join((prefix.encode("utf-8"),data,f"\r\n--{boundary}--\r\n".encode("ascii")))
        headers = {"Content-Type": f"multipart/form-data; boundary={boundary}",
                   "Content-Length": str(len(payload))}
        try:
            with closing(HTTPSConnection("api.telegram.org", timeout=40, context=self._tls)) as conn:
                conn.set_debuglevel(0)
                conn.request("POST", f"/bot{self._token}/sendDocument", payload, headers)
                with conn.getresponse() as response:
                    if 400 <= response.status < 500:
                        raise TransportError(response.status)
                    if 200 <= response.status < 300:
                        mid = _review_receipt(response.read(_REVIEW_RESPONSE + 1), chat_id,
                                              filename, len(data), reply_to)
                        if mid is not None:
                            return mid
        except (HTTPException,OSError,ValueError,TypeError,OverflowError,RecursionError):
            # Выходим из обработчика до создания исключения без исходного URL и содержимого.
            mid = None
        raise ReviewDeliveryUnknown()

    def document(self, file_id: str) -> bytes:
        """Получить один небольшой текстовый документ Telegram без записи на диск."""
        return self._download(file_id, photo=False)

    def photo(self, file_id: str) -> bytes:
        """Получить JPEG, PNG или WebP из фотографии либо вложения Telegram."""
        return self._download(file_id, photo=True)

    def attachment(self, file_id: str, suffix: str) -> bytes:
        """Получить до 18 МиБ в память. Содержимое проверяет обработчик выбранного формата."""
        return self._download(file_id, photo=False, attachment=_attachment_path(suffix))

    def _download(self, file_id: str, *, photo: bool, attachment: re.Pattern | None = None) -> bytes:
        if attachment is not None:
            allowed, limit = attachment, _MAX_ATTACHMENT
        else:
            limit = _MAX_PHOTO if photo else 64 * 1024
            allowed = _PHOTO_PATH if photo else _DOCUMENT_PATH
        if not isinstance(file_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,512}", file_id):
            raise TransportError(400)
        info = self._call("getFile", {"file_id": file_id})
        if not isinstance(info, dict) or info.get("file_id", file_id) != file_id:
            raise TransportError(502)
        path, size = info.get("file_path"), info.get("file_size")
        if (not isinstance(path, str) or not allowed.fullmatch(path)
                or size is not None and (type(size) is not int or not 1 <= size <= limit)):
            raise TransportError(502)
        try:
            with closing(HTTPSConnection("api.telegram.org", timeout=8, context=self._tls)) as conn:
                conn.set_debuglevel(0)
                conn.request("GET", f"/file/bot{self._token}/{path}")
                with conn.getresponse() as response:
                    if response.status != 200:
                        raise TransportError(502)
                    if attachment is not None:
                        length = response.getheader("Content-Length", None)
                        if isinstance(length, str):
                            if (not re.fullmatch(r"[1-9][0-9]{0,7}", length) or int(length) > limit
                                    or size is not None and int(length) != size):
                                raise TransportError(502)
                            size = int(length)
                    raw = response.read(limit + 1)
        except TimeoutError:
            code = 408
        except (OSError, HTTPException, ValueError, OverflowError):
            code = 0
        else:
            if (not 1 <= len(raw) <= limit or size is not None and len(raw) != size
                    or photo and not _photo_header(path, raw)):
                raise TransportError(502)
            return raw
        raise TransportError(code)

    def typing(self, chat: int, *, thread_id: int | None = None):
        return self._call("sendChatAction", {**_destination(chat, thread_id), "action": "typing"})

    def _call(self, method: str, payload: dict, wait: int = 0):
        # HTTPSConnection не обрабатывает перенаправления и не повторяет POST.
        try:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            with closing(HTTPSConnection("api.telegram.org", timeout=wait + 10, context=self._tls)) as conn:
                conn.set_debuglevel(0)
                conn.request("POST", f"/bot{self._token}/{method}", data, {"Content-Type": "application/json"})
                with conn.getresponse() as response:
                    status = response.status
                    if 300 <= status < 400:
                        raise TransportError(status)
                    retry = response.getheader("Retry-After", "")
                    raw = response.read(_MAX_RESPONSE + 1)
        except TimeoutError:
            code = 408
        except (OSError, HTTPException, ValueError, OverflowError):
            code = 0
        else:
            if len(raw) > _MAX_RESPONSE:
                raise TransportError(502)
            return _decode(status, raw, retry)
        # Вне except исходное исключение с путём запроса не попадёт в цепочку.
        raise TransportError(code)

    def me(self) -> dict:
        result = self._call("getMe", {})
        if not isinstance(result, dict) or type(result.get("id")) is not int or result.get("is_bot") is not True:
            raise TransportError(502)
        return result

    def webhook(self) -> dict:
        result = self._call("getWebhookInfo", {})
        if not isinstance(result, dict) or not isinstance(result.get("url"), str):
            raise TransportError(502)
        # URL и last_error_message могут содержать секреты чужой интеграции.
        count = result.get("pending_update_count", 0)
        if type(count) is not int or count < 0:
            raise TransportError(502)
        return {"url": "[скрыт]" if result["url"] else "", "pending_update_count": count}

    def commands(self, *, owner_id: int | None = None) -> None:
        scope = {"type": "all_private_chats"}
        commands = dict(_COMMANDS)
        if owner_id is not None:
            if type(owner_id) is not int or not 1 <= owner_id < 2**52:
                raise TransportError(400)
            scope = {"type": "chat", "chat_id": owner_id}
            commands["reviews"] = "Заключения рецензента"
            commands["skills"] = "Навыки поиска"
            commands["brain"] = "Режим Роя, модель и мощность"
            commands["chats"] = "Подключённые чаты и разрешения"
        payload = {
            "scope": scope,
            "commands": [{"command": name, "description": desc} for name, desc in commands.items()],
        }
        if self._call("setMyCommands", payload) is not True:
            raise TransportError(502)

    def updates(self, offset: int, timeout: int = 20) -> list[dict]:
        # Отрицательный offset отбрасывает накопленные обновления.
        if type(offset) is not int or offset < 0 or type(timeout) is not int or timeout < 0:
            raise TransportError(400)
        payload = {"offset": offset, "timeout": timeout, "allowed_updates": list(_UPDATES)}
        result = self._call("getUpdates", payload, timeout)
        if not isinstance(result, list):
            raise TransportError(502)
        updates = []
        for item in result:
            if not isinstance(item, dict) or type(item.get("update_id")) is not int:
                raise TransportError(502)
            # У ранее накопленных событий других типов оставляем только ID для сдвига offset.
            update = {"update_id": item["update_id"]}
            for kind in _UPDATES:
                if isinstance(item.get(kind), dict):
                    update[kind] = item[kind]
            updates.append(update)
        return updates

    def send(self, chat_id: int, text: str, buttons: list[list[tuple[str, str]]] | None = None,
             *, thread_id: int | None = None, reply_to: int | None = None) -> int:
        if not isinstance(text, str) or not 1 <= len(text) <= 4096:
            raise TransportError(400)
        payload = {
            **_destination(chat_id, thread_id),
            "text": text,
            "protect_content": True,
            "link_preview_options": {"is_disabled": True},
        }
        if reply_to is not None:
            # Без отдельного chat_id ответ возможен только в чате назначения.
            # При удалении исходного сообщения Telegram должен отказать в отправке.
            payload["reply_parameters"] = {
                "message_id": _message_id(reply_to),
                "allow_sending_without_reply": False,
            }
        if buttons:
            keyboard = []
            for row in buttons:
                group = []
                for label, value in row:
                    if not label or not isinstance(value, str) or not 1 <= len(value.encode("utf-8")) <= 64:
                        raise TransportError(400)
                    group.append({"text": label, "callback_data": value})
                keyboard.append(group)
            payload["reply_markup"] = {"inline_keyboard": keyboard}
        result = self._call("sendMessage", payload)
        if not isinstance(result, dict) or type(result.get("message_id")) is not int:
            raise TransportError(502)
        return result["message_id"]

    def answer(self, callback_id: str, text: str = "") -> None:
        if not callback_id or not isinstance(text, str) or len(text) > 200:
            raise TransportError(400)
        payload = {"callback_query_id": callback_id}
        if text:
            payload["text"] = text
        if self._call("answerCallbackQuery", payload) is not True:
            raise TransportError(502)
