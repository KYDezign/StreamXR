"""Подтверждения sendMessage без текста. Транзакцией отправки управляет Roy.flush."""
from hashlib import sha256
from typing import NamedTuple

from . import rooms


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS roy_delivery_receipts(
        id INTEGER PRIMARY KEY, owner INTEGER NOT NULL, chat INTEGER NOT NULL,
        topic INTEGER NOT NULL, parent INTEGER NOT NULL, binding TEXT NOT NULL,
        answer_mid INTEGER, stamp INTEGER NOT NULL, message_id INTEGER, error_code INTEGER,
        status TEXT NOT NULL CHECK(status IN ('sent','failed','unknown')),
        CHECK((status='sent' AND message_id IS NOT NULL AND message_id>0)
              OR (status<>'sent' AND message_id IS NULL)))""")
    db.execute("""CREATE INDEX IF NOT EXISTS roy_receipt_parent ON roy_delivery_receipts
                  (owner,chat,topic,parent,binding,id)""")
    db.execute("""CREATE INDEX IF NOT EXISTS roy_receipt_sent ON roy_delivery_receipts
                  (owner,id) WHERE status='sent'""")


class Attempt(NamedTuple):
    owner: int
    chat: int
    topic: int
    parent: int
    binding: str
    answer_mid: int | None


def _owner(db):
    if not rooms._exists(db, "meta"):
        return None
    meta = db.execute("SELECT v FROM meta WHERE k='owner'").fetchone()
    value = str(meta[0]) if meta else ""
    if value.isdecimal() and len(value) <= 16 and 0 < int(value) < 2**52:
        return int(value)
    return None


def _binding(db, owner, chat):
    if chat == owner:
        return ""
    if not rooms._exists(db, "roy_rooms"):
        return None
    room = chat
    if chat > 0:
        meta = dict(db.execute("SELECT k,v FROM meta WHERE k IN ('peer','peer_group','group')"))
        room = meta.get("peer_group")
        if str(chat) != meta.get("peer") or not room or room != meta.get("group"):
            return None
    row = db.execute("""SELECT nonce FROM roy_rooms WHERE chat=? AND owner=?
                        AND mode IN ('owner','name','talk') AND nonce<>''""", (room, owner)).fetchone()
    return sha256(row[0].encode()).hexdigest() if row else None


def current(db, attempt):
    """История должна принадлежать той же группе, что и при начале отправки."""
    return (_owner(db) == attempt.owner
            and _binding(db, attempt.owner, attempt.chat) == attempt.binding)


def _answers(db, owner, chat, topic, parent):
    """Напоминание владельца порождает новый ответ на исходный вопрос."""
    from . import peer_conversation
    for mid, answer in db.execute("""SELECT mid,answer FROM dialogue
            WHERE owner=? AND chat=? AND topic=? AND state='done' AND answer<>''
              AND ((mid=? AND COALESCE(target_mid,0)=0
                    AND ((publish=1 AND (peer=0 OR quote_kind='peer_question'))
                         OR (chat>0 AND peer=1 AND quote_kind='peer_dm')))
                   OR (target_mid=? AND quote_kind='peer_return' AND actor=owner AND publish=1))
            ORDER BY mid DESC""", (owner, chat, topic, parent, parent)):
        if answer.strip() and answer not in (peer_conversation._CHECK, peer_conversation._MISSING):
            yield mid, answer


def prepare(db, owner, row):
    """Запоминаем привязку до обращения к Telegram, даже если доступ затем отозван."""
    chat, topic, parent = row["owner"], row["topic"], row["reply_mid"] or 0
    binding = _binding(db, owner, chat)
    answer_mid = None
    if parent and binding is not None:
        answer_mid = next((mid for mid, answer in _answers(db, owner, chat, topic, parent)
                           if row["body"] == answer), None)
    return Attempt(owner, chat, topic, parent, binding or "", answer_mid)


def record(db, attempt, now, message_id=None, *, error_code=None):
    """Возвращает только подтверждённый Telegram ID. Ошибки транспорта не доказывают отказ."""
    if error_code is None and type(message_id) is int and attempt.parent < message_id < 2**31:
        status = "sent"
    else:
        message_id = None
        status = "failed" if error_code and 400 <= error_code < 500 and error_code != 408 else "unknown"
    db.execute("""INSERT INTO roy_delivery_receipts
        (owner,chat,topic,parent,binding,answer_mid,stamp,message_id,error_code,status)
        VALUES(?,?,?,?,?,?,?,?,?,?)""", (*attempt, int(now), message_id, error_code, status))
    return message_id


def _historical(db, owner, chat, topic, parent):
    """История без ID (part=1) и квитанции о получении вопроса ответ не подтверждают."""
    from . import room_history
    if (chat >= 0 or not room_history.enabled(db, chat)
            or not all(rooms._exists(db, t) for t in ("dialogue", "roy_room_refs", "roy_room_lines"))):
        return None
    answers = {room_history._reply(answer) for _, answer in _answers(db, owner, chat, topic, parent)}
    if not answers:
        return None
    for mid, body in db.execute("""SELECT l.mid,l.body FROM roy_room_refs f
            JOIN roy_rooms r ON r.chat=f.chat AND r.nonce=f.nonce AND r.owner=?
            JOIN roy_room_lines l ON l.chat=f.chat AND l.nonce=f.nonce AND l.topic=f.topic AND l.mid=f.mid
            WHERE f.chat=? AND f.topic=? AND f.source_topic=? AND f.parent=?
              AND l.author='roy' AND l.part=0 AND l.edited=0 AND l.mid>f.parent AND l.mid<2147483648
            ORDER BY l.mid DESC""", (owner, chat, topic, topic, parent)):
        if body and body in answers:
            return mid, None
    return None


def delivered(db, chat, topic, parent):
    """Последний подтверждённый ответ на конкретный вопрос или None. Только SELECT."""
    if not (type(chat) is int and 0 < abs(chat) < 2**52
            and type(topic) is int and 0 <= topic < 2**31
            and type(parent) is int and 0 < parent < 2**31):
        return None
    owner = _owner(db)
    if not owner:
        return None
    binding = _binding(db, owner, chat)
    if binding is None:
        return None
    result = None
    source = "telegram"
    if rooms._exists(db, "roy_delivery_receipts"):
        result = db.execute("""SELECT message_id,stamp FROM roy_delivery_receipts
                WHERE owner=? AND chat=? AND topic=? AND parent=? AND binding=?
                  AND status='sent' AND answer_mid IS NOT NULL AND message_id>parent
                ORDER BY id DESC LIMIT 1""", (owner, chat, topic, parent, binding)).fetchone()
    if not result:
        result = _historical(db, owner, chat, topic, parent)
        source = "room_history"
    if result:
        return dict(owner=owner, chat=chat, topic=topic, parent=parent, message_id=result[0],
                    sent_at=result[1], status="sent", source=source)
    return None


def latest(db):
    """Последняя подтверждённая отправка владельца без чата, текста и привязок."""
    owner = _owner(db)
    if not owner or not rooms._exists(db, "roy_delivery_receipts"):
        return None
    bindings = {}
    for chat, binding, mid, stamp, parent in db.execute("""SELECT chat,binding,message_id,stamp,parent
            FROM roy_delivery_receipts WHERE owner=? AND status='sent' ORDER BY id DESC""", (owner,)):
        if chat not in bindings:
            bindings[chat] = _binding(db, owner, chat)
        if binding == bindings[chat]:
            return dict(status="sent", message_id=mid, sent_at=stamp, parent=parent)
    return None
