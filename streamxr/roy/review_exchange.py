"""Разовая передача проверенного архива Роя закреплённому рецензенту.

Постановка в очередь доступна только локально. Telegram не выбирает файл,
получателя или подпись. При неизвестном результате повтор запрещён.
"""
from hashlib import sha256
from pathlib import Path
import re
import time

from . import escalation, peer_files, rooms
from .transport import ReviewDeliveryUnknown, TransportError

FOLDER = Path(__file__).resolve().parents[2] / "work" / "roy-review-send"
_NAME = re.compile(r"Roy-\d{1,3}\.\d{1,3}\.\d{1,3}-[0-9a-f]{7,12}\.zip", re.ASCII)
_LIMIT = 18_000_000


def install(db):
    from . import review_parts
    review_parts.install(db)
    db.execute("""CREATE TABLE IF NOT EXISTS roy_review_delivery(
        digest TEXT PRIMARY KEY, filename TEXT UNIQUE NOT NULL, owner INTEGER, peer INTEGER,
        origin INTEGER, nonce TEXT, stamp INTEGER, state TEXT, mid INTEGER, answered INTEGER,
        group_hash TEXT NOT NULL, reply_to INTEGER NOT NULL,
        error INTEGER DEFAULT 0)""")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_desktop_reviews(
        digest TEXT PRIMARY KEY, origin INTEGER NOT NULL, stamp INTEGER NOT NULL, body TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_report_request(
        digest TEXT PRIMARY KEY,stamp INTEGER NOT NULL,state TEXT NOT NULL,mid INTEGER)""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS roy_review_forget AFTER INSERT ON meta
        WHEN NEW.k IN ('owner','group','peer','peer_group','peer_name','rights')
        BEGIN DELETE FROM roy_desktop_reviews; END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS roy_delivery_revoke AFTER INSERT ON meta
        WHEN NEW.k IN ('owner','group','peer','peer_group','peer_name','rights')
        AND EXISTS(SELECT 1 FROM roy_review_delivery WHERE state='queued')
        BEGIN UPDATE roy_review_delivery SET state='cancelled' WHERE state='queued'; END""")


def _archive(filename, digest):
    if (not _NAME.fullmatch(filename) or not re.fullmatch("[a-f0-9]{64}", digest)):
        raise ValueError("Неверное имя или контрольная сумма пакета Роя.")
    file = FOLDER / filename
    if not file.is_file() or file.resolve(strict=True) != file:
        raise ValueError("Не найден локальный оригинал пакета.")
    with file.open("rb") as stream:
        data = stream.read(_LIMIT + 1)
    if len(data) > _LIMIT or not data.startswith(b"PK\x03\x04") or sha256(data).hexdigest() != digest:
        raise ValueError("Пакет изменён или превышает ограничение.")
    return data


def enqueue(db, filename, digest, group_title, reply_to):
    """Только локальный вызов владельца с явно одобренной контрольной суммой."""
    _archive(filename, digest)
    now = int(time.time())
    with db:
        db.execute("BEGIN IMMEDIATE")
        meta = dict(db.execute("SELECT k,v FROM meta WHERE k IN ('owner','peer','group')"))
        owner, peer, origin = (int(meta.get(k) or 0) for k in ("owner","peer","group"))
        nonce = peer_files._binding(db, owner, peer, origin, now)
        if not nonce or owner <= 0 or not rooms.public(db, origin):
            raise ValueError("Нужно действующее подключение рецензента.")
        if (type(reply_to) is not int or reply_to <= 0 or not group_title.strip()
                or not db.execute("""SELECT 1 FROM dialogue WHERE chat=? AND actor=? AND owner=?
                   AND peer=1 AND mid=? AND stamp>=?""", (origin,peer,owner,reply_to,
                    rooms.since(db,origin))).fetchone()):
            raise ValueError("Не найдено исходное сообщение рецензента.")
        group_hash = sha256(group_title.encode()).hexdigest()
        changed = db.execute("""INSERT OR IGNORE INTO roy_review_delivery
           (digest,filename,owner,peer,origin,nonce,stamp,state,group_hash,reply_to)
           VALUES(?,?,?,?,?,?,?,'queued',?,?)""",
            (digest,filename,owner,peer,origin,nonce,now,group_hash,reply_to))
        if not changed.rowcount:
            raise ValueError("Такой пакет уже учтён. Повтор не создан.")


def _verified(api, row):
    peer, origin = row['peer'], row['origin']
    person = api._call("getChatMember", {"chat_id":origin, "user_id":peer})
    group = api._call("getChat", {"chat_id":origin})
    member = person.get("user") or {}
    return (person.get("status") in ("member","administrator","creator")
            and member.get("is_bot") is True and member.get("id") == peer
            and member.get("username","").casefold() == escalation._PEER.casefold()
            and group.get("id") == origin and group.get("type") in ("group","supergroup")
            and not group.get("is_forum") and sha256(group["title"].encode()).hexdigest() == row["group_hash"])


def _caption(row):
    return (f"@{escalation._PEER} Нолик, это Рой. Проверь вместе с Аксиомой мою реализацию в СТРИМе по архиву. "
            f"Код проверки ROY-{row['digest'][:12]}. SHA-256 {row['digest']}.\n"
            "Сначала сверь комплект и результаты тестов. Затем проверь диалоги и вложения в Telegram, "
            "разделение чатов, поиск, права, остановку и повторы, модели, навыки, онтологию, "
            "управление агентами и сверку с редакторами. Сопоставь с замечаниями к 0.55.4. "
            "Отдели воспроизведённые результаты от заявленных, укажи пробелы, приоритеты, "
            "файл, строку и способ воспроизведения. Если Аксиома недоступна, укажи это отдельно.\n"
            "Подтверди получение и пришли разбор сюда ответом на это сообщение с кодом проверки. Можно текстом или .md до 64 КиБ.")


def _active(db, row, now, lifetime):
    return (0 <= now - row["stamp"] < lifetime and rooms.public(db, row["origin"])
            and peer_files._binding(db, row["owner"], row["peer"], row["origin"], row["stamp"]) == row["nonce"])


def _allowed(db, row):
    return _active(db, row, int(time.time()), 300)


def _missing(db,row,now):
    return (row["state"]=="sent" and row["answered"] is None and _active(db,row,now,86400)
            and db.execute("""SELECT 1 FROM roy_desktop_reviews WHERE digest=? AND origin=?""",
                           (row["digest"],row["origin"])).fetchone()
            and not db.execute("""SELECT 1 FROM peer_files WHERE origin=? AND peer=?
                               AND stamp>=?""",(row["origin"],row["peer"],row["stamp"])).fetchone())


def request_report(db,digest):
    """Только локальный вызов для сверенного текста без приложения. Один запрос на архив."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT * FROM roy_review_delivery WHERE digest=?",(digest,)).fetchone()
        now=int(time.time())
        if not row or not _missing(db,row,now):
            return False
        return db.execute("""INSERT OR IGNORE INTO roy_report_request(digest,stamp,state)
                          VALUES(?,?,'queued')""",(digest,now)).rowcount==1


def _follow_up(db,api,stop):
    row=db.execute("""SELECT d.*,q.stamp AS asked FROM roy_report_request q
        JOIN roy_review_delivery d USING(digest) WHERE q.state='queued' ORDER BY q.stamp LIMIT 1""").fetchone()
    if not row:
        return False
    key=row["digest"]
    def allowed():
        now=int(time.time())
        return not stop.is_set() and 0<=now-row["asked"]<120 and _missing(db,row,now)
    state,mid="cancelled",None
    try:
        if allowed() and _verified(api,row):
            with db:
                db.execute("BEGIN IMMEDIATE")
                if not allowed():
                    raise ValueError()
                if not db.execute("""UPDATE roy_report_request SET state='sending' WHERE digest=?
                        AND state='queued' AND EXISTS(SELECT 1 FROM roy_review_delivery
                        WHERE digest=? AND answered IS NULL AND state='sent')""",(key,key)).rowcount:
                    raise ValueError()
            state="unknown"
            body=(f"@{escalation._PEER} Нолик, это Рой. Спасибо за разбор ROY-{key[:12]}. "
                  "Текст сверил. Отдельного вложения в группе не вижу. "
                  "Пришли, пожалуйста, полный разбор с Аксиомой сюда в ответ файлом .md до 64 КиБ "
                  "или текстом. Если это весь разбор, достаточно подтвердить.")
            result=api.send(row["origin"],body,reply_to=row["mid"])
            if type(result) is int and row["mid"]<result<2**31:
                state,mid="sent",result
    except (TransportError, OSError, ValueError, TypeError, KeyError, AttributeError):
        # После попытки исход доставки неизвестен. Повторять её нельзя.
        state="unknown" if state=="unknown" else "unverified"
    with db:
        if db.execute("""UPDATE roy_report_request SET state=?,mid=? WHERE digest=? AND state=?""",
                      (state,mid,key,"queued" if state in ("cancelled","unverified") else "sending")).rowcount:
            db.execute("INSERT INTO events VALUES(?,?,0)",(int(time.time()),"review.report."+state))
            if mid and _active(db,row,int(time.time()),86400):
                from . import room_history
                room_history.sent(db,row["origin"],0,mid,"Попросил Нолика прислать полный разбор архива.")
    return True


def process(db, api, stop):
    """Обслуживается фоновым потоком Роя с единственным подключением Telegram."""
    row = db.execute("SELECT * FROM roy_review_delivery WHERE state='queued' ORDER BY stamp LIMIT 1").fetchone()
    if stop.is_set():
        return False
    if not row:
        return _follow_up(db,api,stop)
    key = row["digest"]
    sent, code, mid, result = False, 0, None, "cancelled"
    try:
        if _allowed(db,row):
            data = _archive(row["filename"], key)
            if _verified(api,row) and not stop.is_set():
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    if not _allowed(db,row) or stop.is_set():
                        raise ValueError()
                    if not db.execute("""UPDATE roy_review_delivery SET state='sending'
                                         WHERE digest=? AND state='queued'""", (key,)).rowcount:
                        return True
                sent = True
                mid = api.send_review_document(row["origin"], row["filename"], data, _caption(row),
                                               reply_to=row["reply_to"])
                if type(mid) is not int or mid <= 0:
                    raise ValueError()
                result = "sent"
    except ReviewDeliveryUnknown:
        result, code = "unknown", 502
    except TransportError as exc:
        code = exc.code
        result = "rejected" if 400 <= code < 500 and code != 408 else ("unknown" if sent else "unverified")
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        result = "unknown" if sent else "cancelled"
    with db:
        changed = db.execute("""UPDATE roy_review_delivery SET state=?,mid=?,error=?
            WHERE digest=? AND state=?""", (result, mid if result=="sent" else None, code, key,
                                             "sending" if sent else "queued"))
        if changed.rowcount:
            if result=="sent":
                _remember(db,row,mid)
            db.execute("INSERT INTO events VALUES(?,?,0)",(int(time.time()),"review."+result))
    return True

def latest(roy):
    """Только служебный статус для личной команды владельца."""
    row = roy.db.execute("""SELECT * FROM roy_review_delivery WHERE owner=?
                           ORDER BY stamp DESC LIMIT 1""", (roy.owner,)).fetchone()
    if not row or not _active(roy.db, row, int(roy.now()), 86400):
        return ""
    status = {"queued":"в очереди", "sending":"отправка начата, подтверждения пока нет",
              "cancelled":"отменено", "unknown":"доставка не подтверждена, повтор заблокирован",
              "unverified":"не удалось сверить группу", "rejected":"Telegram отклонил отправку",
              "sent":"Telegram принял архив, ожидаю ответа Нолика"}
    detail = "получен ответ Нолика, выводы требуют проверки" if row["answered"] else status[row["state"]]
    if row["state"]=="sent":
        note=roy.db.execute("SELECT body FROM roy_desktop_reviews WHERE digest=?",(row["digest"],)).fetchone()
        if note:
            detail=("получен ответ Нолика. " if row["answered"] else "")+"Первый ответ сверен по Telegram Desktop, без номера Bot API.\n"+note[0]
    from . import review_parts
    report=review_parts.latest(roy.db,row["digest"])
    if report:
        detail+="\n"+report
    return f"Проверка ROY-{row['digest'][:12]} · {detail}."


def quoted(roy, event):
    """Проверенный архив или ответ на него внутри цитаты, без повторного приёма."""
    from . import group, listening
    parent = event.get("reply_to_message")
    if (not isinstance(parent,dict) or not group._direct(parent) or parent.get("has_protected_content")
            or event.get("external_reply") or parent.get("external_reply") or event.get("is_topic_message")
            or event["chat"].get("is_forum") or not group._direct(event)):
        return event
    chat=event["chat"].get("id")
    mid=parent.get("message_id")
    sender=group._mapping(parent.get("from"))
    if (type(mid) is not int or type(chat) is not int or type(event.get("message_id")) is not int
            or mid>=event["message_id"] or sender.get("is_bot") is not True
            or group._mapping(parent.get("chat")).get("id")!=chat
            or str(chat)!=roy.get("peer_group") or not escalation._pinned(roy)):
        return event
    row=roy.db.execute("""SELECT * FROM roy_review_delivery WHERE origin=? AND owner=?
        AND peer=? AND state='sent' AND (mid=? OR answered=?)""",
        (chat,roy.owner,roy.get("peer"),mid,mid)).fetchone()
    if (not row or not _active(roy.db,row,int(roy.now()),86400)
            or listening.topic(event) not in thread_ids(roy.db,row)|{mid}):
        return event
    if row["mid"]==mid and group._is_bot(roy,sender):
        if group._mapping(parent.get("document")).get("file_name")!=row["filename"]:
            return event
        copy={**parent,"caption":_DOCUMENT}
    elif row["answered"]==mid and sender.get("id")==row["peer"]:
        key="text" if "text" in parent else "caption"
        if not isinstance(parent.get(key),str):
            return event
        from . import review_parts
        text=review_parts.quoted(roy.db,row["digest"],mid,parent[key])
        copy={**parent,key:_clean_review(text,row["digest"])}
    else:
        return event
    return {**event,"reply_to_message":copy}


_DOCUMENT="[Вложение: документ] Архив Роя для проверки."


def _remember(db,row,mid):
    from . import room_history
    room=room_history._room(db,row["origin"])
    if (room and room[3] and room[0]==row["owner"] and room[1]==row["nonce"]
            and room_history._position(0,mid)):
        room_history._put(db,room,row["origin"],0,mid,0,"roy",_DOCUMENT,"peer")


def thread_ids(db,delivery):
    """Telegram сохраняет корень старой ветки даже для ответа на ответ."""
    root=db.execute("""SELECT topic FROM dialogue WHERE chat=? AND owner=? AND actor=? AND peer=1
                     AND mid=? AND stamp>=?""",(delivery["origin"],delivery["owner"],delivery["peer"],
                     delivery["reply_to"],rooms.since(db,delivery["origin"]))).fetchone()
    ids={0,delivery["mid"],delivery["reply_to"]}
    if root and type(root[0]) is int and 0<root[0]<=delivery["reply_to"]:
        ids.add(root[0])
    return ids


def _clean_review(text, digest):
    """Только сумма отправленного архива. Остальные секреты фильтруются как обычно."""
    text = re.sub(r"(?i)\b"+digest+r"\b", "[сумма архива]", text)
    return re.sub(r"(?i)(?<=[(,; ])/stop\b", "команда остановки", text)


def receive(roy, msg):
    """Привязать квитанцию до разбора адресата, фильтра текста и загрузки файла."""
    from . import group, listening
    channel, actor = msg["chat"], msg.get("from")
    chat, mid, stamp = channel.get("id"), msg.get("message_id"), msg.get("date")
    if (not isinstance(actor,dict) or actor.get("is_bot") is not True
            or type(actor.get("id")) is not int or str(actor["id"]) != roy.get("peer")
            or type(chat) is not int or str(chat) != roy.get("peer_group") or not roy.owner
            or not group._direct(msg) or msg.get("has_protected_content") or "external_reply" in msg
            or channel.get("is_forum") or msg.get("is_topic_message")
            or type(mid) is not int or not 0 < mid < 2**31 or type(stamp) is not int
            or not 0 <= roy.now()-stamp < 86400 or not escalation._pinned(roy)):
        return None
    parent = msg.get("reply_to_message")
    if parent is not None and (not isinstance(parent,dict) or not group._direct(parent)
            or not group._is_bot(roy,parent.get("from"))
            or "external_reply" in parent or type(parent.get("message_id")) is not int
            or ("chat" in parent and group._mapping(parent["chat"]).get("id") != chat)):
        return None
    key = "text" if "text" in msg else "caption"
    text = msg.get(key, "")
    if not isinstance(text,str) or not (text.strip() or isinstance(msg.get("document"),dict)):
        return None
    now = int(roy.now())
    for row in roy.db.execute("""SELECT d.*,q.mid AS request_mid FROM roy_review_delivery d
           LEFT JOIN roy_report_request q ON q.digest=d.digest AND q.state='sent'
           WHERE d.origin=? AND d.peer=? AND d.owner=? AND d.state='sent' AND d.stamp>=? ORDER BY d.stamp DESC""",
           (chat, actor["id"],roy.owner,now-86400)):
        if (mid <= row["mid"] or stamp < row["stamp"] or not _active(roy.db,row,now,86400)
                or listening.topic(msg) is None
                or listening.topic(msg) not in thread_ids(roy.db,row)|{row["request_mid"]}):
            continue
        if parent:
            if parent["message_id"] not in (row["mid"],row["request_mid"]) or mid<=parent["message_id"]:
                continue
        elif not re.search(r"(?i)(?<![\w-])ROY-"+row["digest"][:12]+r"(?![\w-])",text):
            continue
        if roy.db.execute("""UPDATE roy_review_delivery SET answered=? WHERE digest=?
                              AND answered IS NULL""", (mid,row["digest"])).rowcount:
            roy.event("review.reply")
        # Никогда не загружаем вложение и не запускаем команды здесь.
        if "document" not in msg:
            from . import review_parts
            text=review_parts.announce(roy.db,row,mid,listening.topic(msg),stamp,text)
        return {**msg,key:_clean_review(text,row["digest"])}
    return None


def record_desktop(db, digest, group_title, text):
    """Локальная сверка пропущенной реплики. Не выдаёт её за событие Bot API."""
    from . import room_history
    now = int(time.time())
    row = db.execute("SELECT * FROM roy_review_delivery WHERE digest=?",(digest,)).fetchone()
    if (not row or row["state"]!="sent" or row["answered"] or not _active(db,row,now,86400)
            or not room_history.enabled(db,row["origin"])
            or sha256(group_title.encode()).hexdigest()!=row["group_hash"]
            or not isinstance(text,str) or row["filename"] not in text
            or not re.search(r"\b"+digest+r"\b",text)
            or not re.search(r"\bROY-"+digest[:12]+r"\b",text)):
        raise ValueError("Нет подтверждённой пары архив и ответ")
    body = _clean_review(text.strip(),digest)
    if not room_history._safe(body):
        raise ValueError("Содержание не прошло проверку памяти")
    _remember(db,row,row["mid"])
    return db.execute("""INSERT OR IGNORE INTO roy_desktop_reviews(digest,origin,stamp,body)
                         VALUES(?,?,?,?)""", (digest,row["origin"],now,body)).rowcount==1


def desktop_context(db, row):
    """Сверенный ответ только для исходной беседы, без вымышленного ID сообщения."""
    if row["topic"] or not rooms._exists(db,"roy_desktop_reviews"):
        return None
    item=db.execute("""SELECT d.*, n.body FROM roy_desktop_reviews n JOIN roy_review_delivery d
        ON d.digest=n.digest AND n.origin=d.origin WHERE d.state='sent' AND d.owner=? AND d.origin=?
        AND d.mid<? ORDER BY n.stamp DESC LIMIT 1""",
        (row["owner"],row["chat"],row["mid"])).fetchone()
    if item and _active(db,item,int(time.time()),86400):
        return item["body"]
