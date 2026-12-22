"""Локальный разбор вложений закреплённого рецензента. Текст живёт только в памяти."""
import hashlib
import re
import sqlite3
import time
from types import SimpleNamespace

from . import dialogue, escalation, group, listening, rooms
from .transport import TransportError


_TTL = 600
_LIMIT = 64 * 1024
_ATTEMPTS = 3
_LEASE = 90
_DUE = "state IN ('queued','reading') AND due<=?"
_TYPES = ("text/plain", "text/markdown", "text/x-markdown", "application/octet-stream")
_MARKS = {
    "критические замечания": r"\b(?:[pр]0|блокер\w*|критическ\w*|critical|blocker)\b",
    "высокий приоритет": r"\b(?:[pр]1|high)\b",
    "средний приоритет": r"\b(?:[pр]2|medium)\b",
    "низкий приоритет": r"\b(?:[pр]3|low)\b",
    "незакрытые пункты": r"^\s*[-+*]\s+\[ \]",
    "риски и ошибки": r"\b(?:ошибк\w*|риск\w*|дефект\w*|уязвим\w*|bug|risk|fail(?:ed)?)\b",
    "проверки": r"\b(?:тест\w*|проверк\w*|tests?|passed)\b",
    "рекомендации": r"\b(?:рекоменд\w*|предлага\w*|исправ\w*|todo|fix)\b",
}


def install(db):
    from . import review_exchange
    review_exchange.install(db)
    db.execute("""CREATE TABLE IF NOT EXISTS peer_files(
        chat INTEGER, mid INTEGER, owner INTEGER, peer INTEGER, origin INTEGER, topic INTEGER,
        stamp INTEGER, expires INTEGER, nonce TEXT, fingerprint TEXT, size INTEGER, fid TEXT,
        state TEXT DEFAULT 'queued', notified INTEGER DEFAULT 0,
        summary TEXT NOT NULL DEFAULT '', PRIMARY KEY(chat,mid))""")
    # Roy.put меняет привязки через INSERT OR REPLACE. Даже возврат прежнего
    # разрешения не возобновляет отозванную загрузку.
    db.execute("""CREATE TRIGGER IF NOT EXISTS peer_files_revoke AFTER INSERT ON meta
        WHEN NEW.k IN ('owner','group','peer','peer_group','peer_name','rights')
        BEGIN DELETE FROM peer_files; END""")
    db.execute("CREATE TABLE IF NOT EXISTS peer_file_outbox(id INTEGER PRIMARY KEY)")
    db.execute("""CREATE TRIGGER IF NOT EXISTS peer_file_unlink AFTER DELETE ON outbox
        BEGIN DELETE FROM peer_file_outbox WHERE id=OLD.id; END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS peer_file_cancel AFTER INSERT ON meta
        WHEN NEW.k IN ('owner','group','peer','peer_group','peer_name','rights')
        BEGIN DELETE FROM outbox WHERE id IN (SELECT id FROM peer_file_outbox); END""")
    columns = {col[1] for col in db.execute("PRAGMA table_info(peer_files)")}
    for column in ("attempts", "due"):
        if column not in columns:
            db.execute(f"ALTER TABLE peer_files ADD COLUMN {column} INTEGER NOT NULL DEFAULT 0")
    if "summary" not in columns:
        db.execute("ALTER TABLE peer_files ADD COLUMN summary TEXT NOT NULL DEFAULT ''")
        # У прежних копий владельцу и квитанций нет привязки к сообщению с файлом.
        # Не досылаем их после обновления. Остальная очередь не затрагивается.
        db.execute("DELETE FROM outbox WHERE id IN (SELECT id FROM peer_file_outbox)")


def _binding(db, owner, peer, origin, stamp):
    meta = dict(db.execute("""SELECT k,v FROM meta WHERE k IN
        ('bot','owner','peer','peer_group','peer_name','group')"""))
    if (str(owner) != meta.get("owner") or str(peer) != meta.get("peer")
            or str(origin) != meta.get("group") or not rooms.allowed(db, origin)
            or stamp < rooms.since(db, origin)
            or not escalation._pinned(SimpleNamespace(get=lambda k: meta.get(k, "")))):
        return None
    room = db.execute("SELECT nonce FROM roy_rooms WHERE chat=?", (origin,)).fetchone()
    return room[0] if room else ""


def _context(roy, msg, topic, now):
    """Без обращения допускается приложение к ответу в той же теме либо к текущему вопросу."""
    stamp = msg["date"]
    row = roy.db.execute("""SELECT max(stamp) FROM dialogue
        WHERE chat=? AND owner=? AND actor=? AND topic=? AND mid<? AND peer=1
        AND stamp BETWEEN ? AND ?""", (msg["chat"]["id"], roy.owner, msg["from"]["id"],
                                       topic, msg["message_id"], now - _TTL, stamp)).fetchone()
    if row[0] is not None:
        return row[0]
    start = int(roy.get("peer_start") or 0)
    if (not escalation.same_topic(roy, msg, topic)
            or not now - _TTL <= start <= stamp or int(roy.get("peer_until") or 0) <= now
            or roy.get("peer_target") != roy.get("peer")
            or not escalation.approved_question(roy.get("peer_question"))):
        return None
    item = roy.db.execute("SELECT * FROM consultations WHERE chat=? AND peer=? AND stamp=?",
                          (msg["chat"]["id"], msg["from"]["id"], start)).fetchone()
    if item and (not escalation._current(roy, item)
                 or not escalation._matches(roy, item, msg["message_id"], msg)):
        return None
    return start


def _local_reply(roy, msg, topic, direct):
    """Явный ответ другому адресату нельзя принять по недавней беседе с Роем."""
    if "external_reply" in msg:
        return False
    if "reply_to_message" not in msg:
        return True
    parent = group._mapping(msg["reply_to_message"])
    source = group._mapping(parent.get("chat"))
    linked = parent.get("message_id")
    if (not direct or source.get("id") != msg["chat"]["id"]
            or not group._direct(parent) or "external_reply" in parent
            or type(linked) is not int or not 0 < linked < msg["message_id"]):
        return False
    source_topic = listening.topic(parent)
    if source_topic == topic:
        return True
    # В обычной группе ответ на сообщение Роя может открыть ветку
    # или продолжить ветку, корень которой указан только в новом сообщении.
    forum = (msg["chat"].get("is_forum") or source.get("is_forum")
             or msg.get("is_topic_message") or parent.get("is_topic_message"))
    if forum or source_topic != 0 or not group._is_bot(roy, parent.get("from")):
        return False
    if topic == linked:
        return True
    # Старый корень допустим только для зарегистрированной отправки в этой ветке.
    from . import review_exchange
    delivery = roy.db.execute("""SELECT d.* FROM roy_review_delivery d
        LEFT JOIN roy_report_request q ON q.digest=d.digest AND q.state='sent'
        WHERE d.origin=? AND d.owner=? AND d.peer=? AND d.state='sent'
          AND (d.mid=? OR q.mid=?)""",
        (msg["chat"]["id"], roy.owner, msg["from"]["id"], linked, linked)).fetchone()
    return bool(delivery and review_exchange._active(roy.db, delivery, int(roy.now()), 86400)
                and topic in review_exchange.thread_ids(roy.db, delivery))


def enqueue(roy, msg, direct: bool) -> bool:
    """В транзакции приёма. Подпись и имя документа никогда не становятся репликой."""
    actor, channel, doc = msg.get("from"), msg.get("chat"), msg.get("document")
    if not all(isinstance(obj, dict) for obj in (actor, channel, doc)):
        return False
    chat, peer, mid = channel.get("id"), actor.get("id"), msg.get("message_id")
    if (not roy.owner or actor.get("is_bot") is not True or type(peer) is not int
            or type(chat) is not int or not group._direct(msg) or not escalation._pinned(roy)
            or str(peer) != roy.get("peer")):
        return False
    origin = int(roy.get("group"))
    private = channel.get("type") == "private"
    if not ((private and chat == peer and direct is True)
            or (channel.get("type") in ("group", "supergroup") and chat == origin)):
        return False
    db, now = roy.db, int(roy.now())
    stamp, topic = msg.get("date"), listening.topic(msg)
    if (msg.get("has_protected_content") or type(mid) is not int
            or not 1 <= mid < 2**31 or type(stamp) is not int
            or not 0 <= now - stamp <= _TTL or topic is None or private and topic
            or not _local_reply(roy, msg, topic, direct)):
        return True
    if not db.execute("SELECT 1 FROM roy_rooms WHERE chat=?", (origin,)).fetchone():
        rooms.install(db)
    nonce = _binding(db, roy.owner, peer, origin, stamp)
    if nonce is None:
        return True
    caption = msg.get("caption", "")
    if not isinstance(caption, str) or re.search(r"(?:^|[\s,:])/\w+", caption):
        return True
    name, mime = doc.get("file_name"), doc.get("mime_type", "text/plain")
    fid, size = doc.get("file_id"), doc.get("file_size")
    uid = doc.get("file_unique_id", fid)
    if (not isinstance(name, str) or not re.fullmatch(r"[^/\\:\x00-\x1f]{1,200}\.(md|txt)", name, re.I)
            or not isinstance(mime, str) or mime.partition(";")[0].strip().lower() not in _TYPES
            or size is not None and (type(size) is not int or not 1 <= size <= _LIMIT)
            or not all(isinstance(s, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,512}", s) for s in (uid, fid))):
        return True
    from . import review_parts
    adjacent=review_parts.adjacent(roy,msg) if not private and not direct else None
    anchor = stamp if direct is True else adjacent if adjacent is not None else _context(roy, msg, topic, now)
    if anchor is None or anchor < rooms.since(db, origin):
        return True
    fingerprint = hashlib.sha256(uid.encode("ascii")).hexdigest()
    db.execute("DELETE FROM peer_files WHERE expires<?", (now,))
    count, seen = db.execute("""SELECT count(*),max(fingerprint=? AND topic=?)
                              FROM peer_files WHERE peer=? AND chat=?""",
                             (fingerprint, topic, peer, chat)).fetchone()
    if count < 3 and not seen:
        pending=db.execute("""INSERT OR IGNORE INTO peer_files
            (chat,mid,owner,peer,origin,topic,stamp,expires,nonce,fingerprint,size,fid)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (chat, mid, roy.owner, peer, origin, topic, stamp, anchor + _TTL, nonce, fingerprint, size, fid))
        if pending.rowcount and adjacent is not None:
            db.execute("UPDATE roy_review_parts SET document=? WHERE chat=? AND answer=? AND document IS NULL",
                       (mid,chat,mid-1))
    return True


def _summary(raw, size):
    if (not isinstance(raw, bytes) or not 1 <= len(raw) <= _LIMIT
            or size is not None and size != len(raw)):
        raise ValueError
    text = raw.decode("utf-8-sig")
    if not text.strip() or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", text):
        raise ValueError
    # Ни одна строка файла не попадает в текст ответа, журнал, команды или запросы моделей.
    lines = text.splitlines()
    headings = sum(bool(re.match(r"^#{1,6}\s", line)) for line in lines)
    result = [f"Вложение Нолика. Строк — {len(lines)}, заголовков — {headings}.",
              "Упоминания по строкам, без проверки утверждений"]
    for label, pattern in _MARKS.items():
        expr = re.compile(pattern, re.I)
        hits = [i for i, line in enumerate(lines, 1) if expr.search(line)]
        if hits:
            numbers = ", ".join(map(str, hits[:6])) + ("…" if len(hits) > 6 else "")
            result.append(f"• {label} — {len(hits)} (стр. {numbers})")
    if len(result) == 2:
        result[-1] = "Явных меток замечаний не нашёл. Содержание требует проверки."
    return "\n".join(result)


def _valid(db, row, now):
    return (row["stamp"] <= now <= row["expires"]
            and _binding(db, row["owner"], row["peer"], row["origin"], row["stamp"]) == row["nonce"])


def _receipt(db, row, state):
    """Квитанция отвечает только на исходный групповой документ."""
    if row["chat"] >= 0 or row["chat"] != row["origin"]:
        return
    body = ("Вложение прочитано. Выполнение замечаний ещё не подтверждено." if state == "read"
            else "Получил вложение, но прочитать его не удалось.")
    from . import review_parts
    if review_parts.expected(db,row["chat"],row["mid"]):
        body=("Нолик, полный разбор получил. Контрольная сумма совпала. Спасибо за проверку."
              if state=="read" else "Нолик, файл получил, но сверить его с описанием не удалось.")
    dialogue.send(db, row["chat"], body, thread=row["topic"], mid=row["mid"])
    # rooms.track сохраняет тот же id, который только что добавлен в outbox.
    db.execute("INSERT INTO peer_file_outbox SELECT id FROM outbox WHERE id=last_insert_rowid()")
    db.execute("UPDATE peer_files SET notified=1 WHERE chat=? AND mid=?", (row["chat"], row["mid"]))


def process(db, api, stop):
    """Одна загрузка без сетевого ожидания в транзакции SQLite."""
    now = int(time.time())
    if not db.execute(f"SELECT 1 FROM peer_files WHERE {_DUE} OR expires<? LIMIT 1", (now,now)).fetchone():
        return False
    with db:
        db.execute("DELETE FROM peer_files WHERE expires<?", (now,))
        row = db.execute(f"SELECT * FROM peer_files WHERE {_DUE} ORDER BY stamp,mid LIMIT 1", (now,)).fetchone()
        if not row or stop.is_set():
            return False
        key = (row["chat"], row["mid"])
        if not _valid(db, row, now):
            db.execute("DELETE FROM peer_files WHERE chat=? AND mid=?", key)
            return True
        # Сохраняем идентификатор только до завершения чтения. После остановки
        # работника истечение срока захвата снова открывает чтение, не отправку.
        attempt = row["attempts"] + 1
        db.execute("UPDATE peer_files SET state='reading',attempts=?,due=? WHERE chat=? AND mid=?",
                   (attempt, now+_LEASE, *key))
    delay = 0
    try:
        if attempt > _ATTEMPTS or not row["fid"]:
            raise TransportError(400)
        from . import review_parts
        raw=api.document(row["fid"])
        summary = _summary(raw, row["size"])
        expected=review_parts.expected(db,*key)
        if expected and hashlib.sha256(raw).hexdigest()!=expected:
            state,summary="failed","Контрольная сумма файла не совпала с сообщением рецензента."
        else:
            state = "read"
    except (TransportError, OSError) as exc:
        code = getattr(exc, "code", 0)
        if attempt < _ATTEMPTS and (code in (0, 408, 429) or 500 <= code < 600):
            delay = max(5 * attempt, getattr(exc, "retry_after", 0))
        summary = "Telegram не передал вложение Нолика. Для повторной отправки нужен новый документ."
        state = "failed"
    except ValueError:
        summary = "Не смог прочитать вложение Нолика. Нужен текст UTF-8 размером до 64 КиБ."
        state = "failed"
    now = int(time.time())
    with db:
        # Запоздавший ответ старого работника не создаёт вторую квитанцию.
        if delay and now + delay <= row["expires"] and _valid(db, row, now):
            db.execute("""UPDATE peer_files SET state='queued',due=? WHERE chat=? AND mid=?
                AND state='reading' AND fingerprint=? AND attempts=? AND nonce=?""",
                (now+delay, *key, row["fingerprint"], attempt, row["nonce"]))
            return True
        changed = db.execute("""UPDATE peer_files SET state=?,summary=?,fid=NULL,due=0 WHERE chat=? AND mid=?
            AND state='reading' AND fingerprint=? AND attempts=? AND nonce=?""",
            (state, summary, *key, row["fingerprint"], attempt, row["nonce"]))
        if not changed.rowcount:
            return True
        if stop.is_set() or not _valid(db, row, now):
            db.execute("DELETE FROM peer_files WHERE chat=? AND mid=?", key)
            return True
        if state=="read" and expected:
            review_parts.complete(db,*key,raw)
        if state=="read" and row["chat"]<0:
            from . import review_router
            text=raw.decode("utf-8-sig")
            item=dict(chat=row["chat"],actor=row["peer"],owner=row["owner"],
                      mid=row["mid"],topic=row["topic"],body=text)
            work=review_router.bound(db,item)
            if work:
                review_router.register_items(db,work,row["mid"],text)
        _receipt(db, row, state)
    return True


def recent_reports(db, owner: int, limit: int = 3) -> list[str]:
    """Временные сводки для явного запроса владельца. Отправкой управляет команда /reviews."""
    if type(owner) is not int or owner <= 0 or type(limit) is not int or limit <= 0:
        return []
    now = int(time.time())
    reports = []
    for row in db.execute("""SELECT * FROM peer_files
            WHERE owner=? AND state='read' AND summary<>'' AND stamp<=? AND expires>=?
            ORDER BY stamp DESC, rowid DESC""", (owner, now, now)):
        if _valid(db, row, now):
            reports.append(row["summary"])
            if len(reports) >= limit:
                break
    return reports


def recent(db, owner: int, chat: int, topic: int, now: int) -> bool:
    """Только признак прочитанного группового вложения. Личные сообщения сюда не попадают."""
    return chat < 0 and any(_valid(db, row, now) for row in db.execute("""SELECT * FROM peer_files
        WHERE chat=? AND owner=? AND topic=? AND state='read'""", (chat, owner, topic)))


def run(path, api, stop):
    from . import review_exchange, peer_packet
    db = sqlite3.connect(path, timeout=4)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA secure_delete=ON")
        with db:
            db.execute("UPDATE roy_review_delivery SET state='unknown' WHERE state='sending'")
            db.execute("UPDATE roy_report_request SET state='unknown' WHERE state='sending'")
        from . import project_stream
        try:
            project_stream.portrait(api, db)
        except Exception:
            pass  # An optional photo must never block the review worker.
        while not stop.is_set():
            try:
                if (not peer_packet.process(db,api,stop) and not review_exchange.process(db, api, stop)
                        and not process(db, api, stop)):
                    stop.wait(1)
            except sqlite3.Error:
                db.rollback()
                stop.wait(2)
    finally:
        db.close()
