"""Группы Роя. Все изменения выполняются в транзакции вызывающего кода."""
import hashlib
import hmac
import re
import secrets

from .core import CoreError
from . import dialogue, rooms, listening


_TTL = 600
_MAX_AGE = 120
_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{1,28}bot", re.ASCII | re.I)
_COMMAND = re.compile(r"/(bind|goal|goals|pause|resume|stop|status)@([a-z0-9_]+)", re.ASCII | re.I)
_NOTICE = "Рой получил обращение. Подробности доступны владельцу в личном чате."


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _clear(roy):
    for key in ("group_code", "group_title", "group_issued"):
        roy.put(key, "")


def expect(roy, title):
    """Точное название разрешается на десять минут только из локального интерфейса."""
    if not isinstance(title, str) or not title.strip() or len(title) > 128:
        raise ValueError("Укажите точное название группы Telegram.")
    if roy.get("group"):
        return False
    _clear(roy)
    roy.put("group_title", _digest(title))
    roy.put("group_issued", int(roy.now()))
    return True


def _username(roy):
    value = roy.get("username").removeprefix("@")
    return value if _NAME.fullmatch(value) else ""


def invite(roy):
    """В личный чат владельца уходит код. В метаданных остаётся только отпечаток."""
    if not roy.owner:
        return
    if roy.get("group"):
        roy.queue("Группа уже подключена. Для замены сначала отправьте /unbind в личном чате.")
        return
    name = _username(roy)
    if not name:
        roy.queue("Сначала проверьте имя бота на компьютере владельца.")
        return
    code = secrets.token_urlsafe(18)
    _clear(roy)
    roy.put("group_code", _digest(code))
    roy.put("group_issued", int(roy.now()))
    roy.queue("Отправьте в нужную группу эту команду со своего аккаунта в течение 10 минут.\n"
              f"/bind@{name} {code}")
    roy.event("group.invited")


def unbind(roy):
    """Отозвать действующую связь и любое неиспользованное приглашение."""
    _clear(roy)
    if roy.get("group"):
        rooms.revoke(roy,int(roy.get("group")))
    roy.put("group", "")
    roy.put("group_since", "")
    if roy.owner:
        roy.queue("Связь с группой отключена. Приглашения отозваны.")
        roy.event("group.unbound")


def _link(roy, chat_id, date, method, value):
    if roy.get("group") or not roy.owner or not isinstance(value, str) or not value:
        return
    issued = int(roy.get("group_issued") or 0)
    if not issued <= date < issued + _TTL or not issued <= roy.now() < issued + _TTL:
        return
    expected = roy.get(method)
    if not expected or not hmac.compare_digest(expected, _digest(value)):
        return
    if not rooms.legacy(roy,chat_id,confirmed=method=="group_code"):
        return
    _clear(roy)
    roy.put("group", chat_id)
    roy.put("group_since", date)
    roy.event("group.bound")
    roy.queue("Группа подключена. Подробности поручений останутся в личном чате. Для отключения отправьте /unbind.")
    roy.group_notice(chat_id, "Рой подключён. Команды доступны владельцу.")


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _is_bot(roy, user):
    person = _mapping(user)
    return (person.get("is_bot") is True and type(person.get("id")) is int
            and str(person["id"]) == str(roy.bot_id))


def _direct(event):
    return not any(key.startswith("forward") or key in {
        "sender_chat", "via_bot", "sender_business_bot", "business_connection_id",
        "is_automatic_forward", "edit_date",
    } for key in event)


def _membership(roy, event, chat_id, owner, bound, date):
    new = _mapping(event.get("new_chat_member"))
    if not _is_bot(roy, new.get("user")):
        return
    if new.get("status") in ("left", "kicked") and (bound or roy.db.execute(
            "SELECT 1 FROM roy_rooms WHERE chat=? AND mode='pending'",(chat_id,)).fetchone()):
        # Удалить бота мог другой администратор. Это событие только отзывает доступ.
        if str(chat_id)==roy.get("group"):unbind(roy)
        else:rooms.revoke(roy,chat_id)
        return
    old = _mapping(event.get("old_chat_member"))
    if (owner and not bound and _is_bot(roy, old.get("user"))
            and old.get("status") in ("left", "kicked")
            and new.get("status") in ("member", "administrator")):
        _link(roy, chat_id, date, "group_title", event["chat"].get("title"))


def route(roy, update, *, review=False) -> bool:
    """Вызывается после учёта update_id. Остальные личные команды обрабатывает Roy.handle."""
    update = _mapping(update)
    membership = "my_chat_member" in update
    event = _mapping(update.get("my_chat_member" if membership else "message"))
    chat = _mapping(event.get("chat"))
    chat_id = chat.get("id")
    actor = _mapping(event.get("from"))
    text = event.get("text")
    parts = text.strip().split(maxsplit=1) if isinstance(text, str) else []
    first = parts[0] if parts else ""
    private = chat.get("type") == "private"
    if private:
        if membership or first.lower().partition("@")[0] not in ("/bind", "/unbind"):
            return False
    elif chat.get("type") not in ("group", "supergroup"):
        return False
    if type(chat_id) is not int or not _direct(event):
        return True
    owner = (type(actor.get("id")) is int and actor["id"] > 0 and actor["id"] == roy.owner
             and actor.get("is_bot") is False)
    date = event.get("date")
    if type(date) is not int or not 0 <= roy.now() - date < _MAX_AGE:
        return True
    name = _username(roy)
    if private:
        cmd, marker, target = first.lower().partition("@")
        if owner and chat_id == roy.owner and len(parts) == 1 and (not marker or (target and target == name.lower())):
            if cmd == "/bind":
                invite(roy)
            else:
                unbind(roy)
        return True
    if chat_id >= 0:
        return True
    bound = rooms.allowed(roy.db,chat_id)
    if bound and date < rooms.since(roy.db,chat_id):
        return True
    if membership:
        _membership(roy, event, chat_id, owner, bound, date)
        return True
    moved = event.get("migrate_to_chat_id")
    if (bound and chat.get("type") == "group" and type(moved) is int and moved < 0 and not text
            and not event.get("caption") and "reply_to_message" not in event):
        # Служебное событие Telegram, пересланные сообщения уже отброшены.
        if not rooms.migrate(roy,chat_id,moved):return True
        roy.event("group.migrated")
        return True
    if bound and _is_bot(roy, event.get("left_chat_member")):
        if str(chat_id)==roy.get("group"):unbind(roy)
        else:rooms.revoke(roy,chat_id)
        return True
    if rooms.connect(roy,event):return True
    if bound and name:
        if listening.topic(event) is None:return True
        rooms.remember_title(roy,event)
        if isinstance(text,str) and type(event.get("message_id")) is int and (owner or (actor and rooms.public(roy.db,chat_id))):
            if listening.silence(roy,event):return True
        try:
            if dialogue.accept(roy, event, owner=owner, private=False, review=review):
                return True
            if not first.startswith("/"):listening.hear(roy,event)
        except CoreError:
            if owner:
                roy.queue("Проверьте доступ к активному проекту и локальной модели в СТРИМе.")
            return True
    if not owner or not name:
        if bound and name and (first.startswith("/") or first.casefold() == "@" + name.casefold()):
            roy.event("access.denied.group")
        return True
    arg = parts[1] if len(parts) == 2 else ""
    command = _COMMAND.fullmatch(first)
    if command and command[2].lower() == name.lower():
        action = command[1].lower()
        if action == "bind":
            if re.fullmatch(r"[a-zA-Z0-9_-]{24}", arg):
                _link(roy, chat_id, date, "group_code", arg)
            return True
    elif not rooms.public(roy.db,chat_id) and first.isascii() and first.lower() == "@" + name.lower() and arg:
        action = "goal"
    else:
        return True
    if not bound:
        return True
    try:
        roy.route("/" + action + (" " + arg if arg else ""))
    except CoreError:
        roy.queue("Не удалось выполнить команду группы. Проверьте проект и права в СТРИМе.")
    roy.group_notice(chat_id, _NOTICE)
    return True
