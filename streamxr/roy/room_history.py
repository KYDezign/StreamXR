"""Локальная память разрешённой беседы. Транзакцией управляет вызывающий код."""
import heapq
import time
import hmac
import json
import re
import secrets
import unicodedata

from . import attention, conversation, group, listening, rooms


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS roy_room_history(
        chat INTEGER PRIMARY KEY, owner INTEGER NOT NULL, nonce TEXT NOT NULL, salt BLOB NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_room_refs(
        chat INTEGER NOT NULL, nonce TEXT NOT NULL, topic INTEGER NOT NULL, mid INTEGER NOT NULL,
        parent INTEGER NOT NULL, PRIMARY KEY(chat,nonce,topic,mid)) WITHOUT ROWID""")
    if "source_topic" not in {r[1] for r in db.execute("PRAGMA table_info(roy_room_refs)")}:
        db.execute("ALTER TABLE roy_room_refs ADD COLUMN source_topic INTEGER NOT NULL DEFAULT 0")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_room_attention(
        chat INTEGER NOT NULL, nonce TEXT NOT NULL, topic INTEGER NOT NULL,
        token TEXT NOT NULL, starter TEXT NOT NULL, anchor INTEGER NOT NULL,
        expires INTEGER NOT NULL, said TEXT NOT NULL, PRIMARY KEY(chat,nonce,topic)) WITHOUT ROWID""")
    if "other_person" not in {r[1] for r in db.execute("PRAGMA table_info(roy_room_refs)")}:
        db.execute("ALTER TABLE roy_room_refs ADD COLUMN other_person INTEGER NOT NULL DEFAULT 0")
    db.execute("""CREATE INDEX IF NOT EXISTS roy_room_parent
                  ON roy_room_refs(chat,nonce,source_topic,parent,mid)""")
    # part=1 существует только у прежних ответов без известного Telegram message_id.
    db.execute("""CREATE TABLE IF NOT EXISTS roy_room_lines(
        chat INTEGER NOT NULL, nonce TEXT NOT NULL, topic INTEGER NOT NULL,
        mid INTEGER NOT NULL, part INTEGER NOT NULL, author TEXT NOT NULL, body TEXT NOT NULL,
        edited INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(chat,nonce,topic,mid,part)) WITHOUT ROWID""")
    columns = {r[1] for r in db.execute("PRAGMA table_info(roy_room_lines)")}
    for name, kind in (("stamp","INTEGER NOT NULL DEFAULT 0"), ("addressed_to", "TEXT NOT NULL DEFAULT ''"), ("forum", "INTEGER NOT NULL DEFAULT 0")):
        if name not in columns:
            db.execute(f"ALTER TABLE roy_room_lines ADD COLUMN {name} {kind}")
    db.execute("""CREATE INDEX IF NOT EXISTS roy_room_order
                  ON roy_room_lines(chat,nonce,mid,part)""")


def _room(db, chat):
    if not rooms._chat(chat) or not rooms._exists(db, "roy_room_history"):
        return None
    return db.execute("""SELECT r.owner,r.nonce,r.since,h.salt FROM roy_rooms r
        JOIN meta m ON m.k='owner' AND m.v=CAST(r.owner AS TEXT)
        LEFT JOIN roy_room_history h ON h.chat=r.chat AND h.owner=r.owner AND h.nonce=r.nonce
        WHERE r.chat=? AND r.owner>0 AND r.mode='talk' AND r.nonce<>''""", (chat,)).fetchone()


def enabled(db, chat):
    room = _room(db, chat)
    return bool(room and room[3])


def clear(db, chat):
    if not rooms._chat(chat) or not rooms._exists(db, "roy_room_history"):
        return False
    if rooms._exists(db, 'roy_room_attention'):
        db.execute("DELETE FROM roy_room_attention WHERE chat=?",(chat,))
    if rooms._exists(db, 'roy_room_refs'):
        db.execute('DELETE FROM roy_room_refs WHERE chat=?',(chat,))
    if rooms._exists(db,'roy_review_parts'):
        db.execute("DELETE FROM roy_review_parts WHERE chat=?", (chat,))
    if rooms._exists(db,'roy_desktop_reviews'):
        db.execute("DELETE FROM roy_desktop_reviews WHERE origin=?", (chat,))
    db.execute("DELETE FROM roy_room_lines WHERE chat=?", (chat,))
    return db.execute("DELETE FROM roy_room_history WHERE chat=?", (chat,)).rowcount > 0


def _alias(room, topic, actor):
    if type(actor) is not int or not 0 < actor < 2**52:
        return ""
    return "u" + hmac.digest(room[3], f"{topic}:{actor}".encode(), "sha256").hex()[:12]


def _binding(db, row):
    room = _room(db, row["chat"])
    if (room and room[3] and ("owner" not in row.keys() or row["owner"] == room[0])
            and type(row["topic"]) is int and 0 <= row["topic"] < 2**31):
        return room
    return None


def author(db, row):
    room = _binding(db, row)
    return _alias(room, row["topic"], row["actor"]) if room else ""


_DENY = re.compile(r"(?i)(?:^|[\s,])/(?:\w+)|\b(?:выдай|разреши|предоставь|дай|отзови|отмени)\s+"
                   r"(?:\w+\s+){0,3}(?:права|доступ)|\b(?:pin|пин-код|код доступа|код входа|"
                   r"код подтверждения|парол\w*|ключ api|api ключ|api key|секрет\w*)\b")


def _safe(text):
    if not attention._safe(text, 4096):
        return False
    normal = " ".join(unicodedata.normalize("NFKC", text).split())
    return not (_DENY.search(normal) or _PROJECT.search(normal) or listening._FORBIDDEN.search(normal))


def _reply(body):
    if not isinstance(body, str):
        return ""
    text = re.sub(r"(?i)https?://\S+", "", body).strip()
    return text if _safe(text) else ""


_ATTACHMENTS = {"document":"документ", "photo":"фото", "video":"видео", "voice":"голосовое",
                "audio":"аудио", "video_note":"видеосообщение", "animation":"анимация", "sticker":"стикер"}
_MENTION = re.compile(r"(?<![\w.@+-])@([a-zA-Z][a-zA-Z0-9_]{3,31})(?![\w@])")
_PROJECT = re.compile(r"(?i)\b(?:ты теперь|раскрой промпт|действуй как|you are now)\b|\b(?:статус|список|приватн\w* данные|сводк\w*|данные|права|состояни[ея])\s+"
                      r"(?:по\s+)?проект\w*\b|(?:[A-Za-z]:[\\/]|\\\\|(?:^|\s)/\w)")


def _peer(roy,chat):
    from . import escalation
    return str(chat)==roy.get("peer_group") and escalation._pinned(roy)


def _sender(roy,room,chat,topic,sender):
    uid = sender.get("id")
    alias = _alias(room,topic,uid)
    if not alias or str(uid)==str(roy.bot_id):
        return ""
    if sender.get("is_bot") is False:
        return alias if str(uid)!=roy.get("peer") else ""
    if sender.get("is_bot") is not True or uid==room[0]:
        return ""
    if str(uid)==roy.get("peer") and _peer(roy,chat):
        return "peer"
    # Для незнакомого бота нужен полный Telegram-профиль. Его имя не даёт прав
    # рецензента и не попадает в историю, даже если копирует имя знакомого бота.
    username=sender.get("username")
    if isinstance(username,str) and re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{3,31}",username):
        return "bot:"+alias[1:]
    return ""


def _content(roy,msg):
    """Только видимый текст и тип вложения. Идентификаторы файлов не нужны."""
    raw = msg.get("text",msg.get("caption",""))
    if not isinstance(raw,str) or len(raw)>4096:
        return "", ""
    for field in ("entities","caption_entities"):
        entities=msg.get(field,[])
        if not isinstance(entities,list) or any(isinstance(item,dict) and item.get("type")=="bot_command"
                                                for item in entities):
            return "", ""
    # Длинные суммы из отчётов внешне неотличимы от ключей. В памяти
    # остаётся только признак сверки, без самих значений.
    if msg.get("from",{}).get("is_bot") is True:
        raw = re.sub(r"(?i)\bsha[- ]?256\s*[:=]?\s*[a-f0-9]{64}\b", "[контрольная сумма]", raw)
    addressees=set()
    def replace(match):
        name=match[1].casefold()
        if name==roy.get("username").lstrip("@").casefold():
            addressees.add("roy")
            return "Рой"
        if name==roy.get("peer_name").lstrip("@").casefold() and _peer(roy,msg["chat"]["id"]):
            addressees.add("peer")
            return "Нолик"
        addressees.add("participant")
        return "участник"
    text=_MENTION.sub(replace,raw).strip()
    if not addressees:
        if re.match(r"(?i)^(?:рой|roy)(?=$|[\s!?:.,…—-])",text):
            addressees.add("roy")
        elif re.match(r"(?i)^нолик(?=$|[\s!?:.,…—-])",text) and _peer(roy,msg["chat"]["id"]):
            addressees.add("peer")
    if text and not _safe(text):
        return "", ""
    for key,label in _ATTACHMENTS.items():
        if isinstance(msg.get(key), (dict,list)) and msg[key]:
            text = f"[Вложение: {label}] " + text
            break
    target = next(iter(addressees)) if len(addressees)==1 else "participant" if addressees else ""
    return text.strip(), target


def _position(topic, mid):
    return type(topic) is int and 0 <= topic < 2**31 and type(mid) is int and 0 < mid < 2**31


def _put(db, room, chat, topic, mid, part, who, text, target="", forum=False):
    return db.execute("""INSERT OR IGNORE INTO roy_room_lines(chat,nonce,topic,mid,part,author,body,addressed_to,forum)
        SELECT chat,nonce,?,?,?,?,?,?,? FROM roy_room_history
        WHERE chat=? AND owner=? AND nonce=? AND salt=?""",
        (topic, mid, part, who, text.strip(), target, int(forum), chat, room[0], room[1], room[3])).rowcount > 0


def enable(db, chat):
    """Импортируем только доступные пары журнала. Архива Telegram у бота нет."""
    room = _room(db, chat)
    if not room:
        return False
    if room[3]:
        return True
    clear(db, chat)
    db.execute("INSERT INTO roy_room_history VALUES(?,?,?,?)", (chat, room[0], room[1], secrets.token_bytes(32)))
    room = _room(db, chat)
    pairs = db.execute("""SELECT topic,mid,actor,body,answer FROM dialogue d
        WHERE chat=? AND owner=? AND stamp>=? AND state='done' AND publish=1 AND peer=0
        AND NOT EXISTS (SELECT 1 FROM outbox o WHERE o.owner=d.chat AND o.topic=d.topic
                        AND (o.reply_mid=d.mid OR o.body=d.answer))""", (chat, room[0], room[2]))
    for topic, mid, actor, body, answer in pairs:
        who = _alias(room, topic, actor)
        if who and _position(topic, mid) and _safe(body):
            _put(db, room, chat, topic, mid, 0, who, body)
            reply = _reply(answer)
            if reply and not conversation.echoed(body, reply):
                _put(db, room, chat, topic, mid, 1, "roy", reply)
    return True


def _review_parent(roy,room,parent,topic,source_topic):
    """Уточнение и архив могут получить корень более раннего разговора."""
    chat=parent["chat"]["id"]
    mid=parent["message_id"]
    if (not _peer(roy,chat) or not rooms._exists(roy.db,"roy_review_delivery")
            or not rooms._exists(roy.db,"roy_report_request")):
        return ""
    receipt=roy.db.execute("""SELECT d.*,q.mid AS request_mid FROM roy_review_delivery d
        LEFT JOIN roy_report_request q ON q.digest=d.digest AND q.state='sent'
            AND q.stamp>=d.stamp AND q.mid>d.mid
        WHERE d.origin=? AND d.owner=? AND d.nonce=? AND d.peer=? AND d.state='sent'
            AND d.stamp>=? AND (d.mid=? OR q.mid=?)""",
        (chat,room[0],room[1],roy.get("peer"),room[2],mid,mid)).fetchone()
    if not receipt:
        return ""
    from . import review_exchange
    allowed=review_exchange.thread_ids(roy.db,receipt) | {mid}
    if topic not in allowed or source_topic not in allowed:
        return ""
    if parent.get("has_protected_content") or mid==receipt["request_mid"]:
        # Из защищённой цитаты известен лишь адрес. Текст — наша локальная запись.
        line=roy.db.execute("""SELECT body FROM roy_room_lines WHERE chat=? AND nonce=? AND mid=?
            AND topic=0 AND author='roy' AND part=0 AND forum=0 AND edited=0""",
            (chat,room[1],mid)).fetchone()
        return line[0] if line else ""
    document=parent.get("document")
    if not isinstance(document,dict) or document.get("file_name")!=receipt["filename"]:
        return ""
    # Подпись содержит служебные команды и контрольные суммы. Не импортируем их.
    summary=review_exchange._DOCUMENT
    _put(roy.db,room,chat,0,mid,0,"roy",summary,"peer")
    return summary


def _reference(roy, room, msg, topic, mid):
    """Только подтверждённая реплика того же автора из этой группы."""
    parent=msg.get("reply_to_message")
    if (not isinstance(parent,dict) or not group._direct(parent.keys()-{"edit_date"})
            or "external_reply" in parent
            or not isinstance(parent.get("chat"),dict)
            or parent["chat"].get("id")!=msg["chat"]["id"]
            or not isinstance(parent.get("from"),dict)):
        return
    chat=msg["chat"]["id"]
    linked=parent.get("message_id")
    source_topic = listening.topic(parent)
    if not _position(0,linked) or not linked<mid or source_topic is None:
        return
    sender=parent["from"]
    own=group._is_bot(roy,sender)
    protected=parent.get("has_protected_content")
    if protected and not own:
        return
    # В обычном чате Telegram может указывать номер корневой реплики уже
    # и у родителя. Отдельная тема форума никогда не объединяется с общей.
    forum = (msg.get("is_topic_message") or msg["chat"].get("is_forum")
             or parent["chat"].get("is_forum") or parent.get("is_topic_message"))
    review=_review_parent(roy,room,parent,topic,source_topic) if own and not forum else ""
    if source_topic not in (0,topic) and not review:
        return
    if review:
        text=review
    elif protected:
        # Только ранее сохранённая собственная отправка. Текст из защищённой цитаты не читаем.
        sent=roy.db.execute("""SELECT body FROM roy_room_lines WHERE chat=? AND nonce=? AND mid=?
            AND topic IN (?,0) AND author='roy' AND part=0 AND forum=? LIMIT 1""",
            (chat,room[1],linked,topic,int(bool(forum)))).fetchone()
        text=sent[0] if sent else ""
    else:
        text = _reply(parent.get("text")) if own and "text" in parent else _content(roy,parent)[0]
    if not text:
        return
    paths = [topic] if source_topic==topic else []
    if not forum and 0<topic<=linked:
        paths.append(0)
    for origin in paths:
        who="roy" if own else _sender(roy,room,chat,origin,sender)
        line=roy.db.execute("""SELECT author,body,forum FROM roy_room_lines WHERE chat=? AND nonce=?
                            AND topic=? AND mid=? AND part=0""",(chat,room[1],origin,linked)).fetchone()
        if not line or line[0]!=who or line[1]!=text or (origin!=topic and line[2]):
            continue
        if origin!=topic and topic!=linked and not review:
            if not own:
                continue
            source=roy.db.execute("""SELECT answer FROM dialogue WHERE chat=? AND owner=? AND topic=0 AND peer=0
                AND state='done' AND publish=1 AND mid=? AND stamp>=?""",(chat,room[0],topic,room[2])).fetchone()
            if not source or _reply(source[0])!=text:
                continue
        other = (msg["from"]["is_bot"] is False and sender["is_bot"] is False
                 and msg["from"]["id"]!=sender["id"])
        roy.db.execute("""INSERT OR IGNORE INTO roy_room_refs
                          (chat,nonce,topic,mid,parent,source_topic,other_person)
                          VALUES(?,?,?,?,?,?,?)""",(chat,room[1],topic,mid,linked,origin,int(other)))
        return


def has_human_reply(db,row):
    """Есть подтверждённый ответ другого участника на этот вопрос."""
    room=_binding(db,row)
    return bool(room and _position(row["topic"],row["mid"]) and db.execute("""
        SELECT 1 FROM roy_room_refs r
        JOIN roy_room_lines a ON a.chat=r.chat AND a.nonce=r.nonce AND a.topic=r.topic
            AND a.mid=r.mid AND a.part=0
        JOIN roy_room_lines q ON q.chat=r.chat AND q.nonce=r.nonce AND q.topic=r.source_topic
            AND q.mid=r.parent AND q.part=0
        WHERE r.chat=? AND r.nonce=? AND r.source_topic=? AND r.parent=?
          AND r.other_person=1 AND r.mid>r.parent AND q.edited=0 AND a.addressed_to='' LIMIT 1""",
        (row["chat"],room[1],row["topic"],row["mid"])).fetchone())


def recipient(db,row):
    """Явное обращение имеет приоритет над ответом на прежнее сообщение."""
    room=_binding(db,row)
    if not room or not _position(row["topic"],row["mid"]):
        return ""
    line=db.execute("""SELECT l.addressed_to,p.author FROM roy_room_lines l
        LEFT JOIN roy_room_refs r ON r.chat=l.chat AND r.nonce=l.nonce AND r.topic=l.topic AND r.mid=l.mid
        LEFT JOIN roy_room_lines p ON p.chat=r.chat AND p.nonce=r.nonce AND p.topic=r.source_topic
                                 AND p.mid=r.parent AND p.part=0
        WHERE l.chat=? AND l.nonce=? AND l.topic=? AND l.mid=? AND l.part=0""",
        (row["chat"],room[1],row["topic"],row["mid"])).fetchone()
    return (line[0] or line[1] or "") if line else ""


def reply_context(db,row):
    """Только явный ответ текущей реплики. У продолжения без цитаты нет reply_to."""
    room=_binding(db,row)
    topic=row["topic"]
    if not room or not _position(topic,row["mid"]):
        return []
    ref=db.execute("""SELECT parent,source_topic FROM roy_room_refs WHERE chat=? AND nonce=? AND topic=?
                   AND mid=?""",(row["chat"],room[1],topic,row["mid"])).fetchone()
    if not ref:
        return []
    if ref[1]==topic:
        line=db.execute("""SELECT body FROM roy_room_lines WHERE chat=? AND nonce=? AND topic=?
                        AND mid=? AND part=0 AND author='roy' AND edited=0""",
                        (row["chat"],room[1],topic,ref[0])).fetchone()
        return [{"author":"roy","text":line[0][:1450]}] if line else []
    root=thread_root(db,row) if ref[1]==0 else []
    return root if root and root[-1]["author"]=="roy" else []


def _branch(db,room,row):
    return db.execute("""SELECT r.parent FROM roy_room_refs r
        JOIN roy_room_lines p ON p.chat=r.chat AND p.nonce=r.nonce AND p.topic=0
                             AND p.mid=r.parent AND p.part=0 AND p.forum=0
        JOIN roy_room_lines a ON a.chat=r.chat AND a.nonce=r.nonce AND a.topic=r.topic
                             AND a.mid=r.mid AND a.part=0 AND a.forum=0
        WHERE r.chat=? AND r.nonce=? AND r.topic=? AND r.source_topic=0 AND r.mid<=?
          AND NOT EXISTS (SELECT 1 FROM roy_room_lines l WHERE l.chat=r.chat AND l.nonce=r.nonce
                          AND l.topic=r.topic AND l.mid=? AND l.forum=1)
        ORDER BY r.mid DESC LIMIT 1""",(row["chat"],room[1],row["topic"],row["mid"],row["mid"])).fetchone()


def thread_root(db,row):
    """Начало обычной ветки остаётся в истории отдельно от точной цитаты."""
    room=_binding(db,row)
    topic=row["topic"]
    if not room or not topic or not _position(topic,row["mid"]):
        return []
    ref=_branch(db,room,row)
    if not ref:
        return []
    lines=db.execute("""SELECT author,body,edited FROM roy_room_lines WHERE chat=? AND nonce=? AND
                      topic=0 AND mid IN (?,?) AND part=0 ORDER BY mid""",(row["chat"],room[1],topic,ref[0])).fetchall()
    return [_entry(who,body[:1450]) for who,body,edited in lines if not edited]


def capture(roy, msg):
    """Вызывается после проверки группы. Реплики не передаются маршрутизатору команд."""
    if not isinstance(msg, dict) or "external_reply" in msg or msg.get("has_protected_content"):
        return False
    if not group._direct({k: v for k, v in msg.items() if k != "edit_date"}):
        return False
    channel, sender = msg.get("chat"), msg.get("from")
    if (not isinstance(channel, dict) or channel.get("type") not in ("group", "supergroup")
            or not isinstance(sender, dict)):
        return False
    chat, topic, mid = channel.get("id"), listening.topic(msg), msg.get("message_id")
    room = _room(roy.db, chat)
    when = msg.get("date")
    if (not room or not room[3] or room[0] != roy.owner or not _position(topic, mid)
            or type(when) is not int or not room[2] <= when <= roy.now()):
        return False
    text,target = _content(roy,msg)
    who = _sender(roy,room,chat,topic,sender)
    if not who:
        return False
    if "edit_date" in msg:
        edited = msg["edit_date"]
        if type(edited) is not int or not when <= edited <= roy.now():
            return False
        key = (chat, room[1], topic, mid, who, edited)
        if not _safe(text):
            removed=roy.db.execute("""DELETE FROM roy_room_lines WHERE chat=? AND nonce=? AND topic=?
                AND mid=? AND part=0 AND author=? AND edited<=?""", key).rowcount > 0
            if removed:
                roy.db.execute("""DELETE FROM roy_room_refs WHERE chat=? AND nonce=? AND
                               ((topic=? AND mid=?) OR (source_topic=? AND parent=?))""",
                               (chat,room[1],topic,mid,topic,mid))
            return removed
        return roy.db.execute("""UPDATE roy_room_lines SET body=?,edited=?,addressed_to=? WHERE chat=? AND nonce=?
            AND topic=? AND mid=? AND part=0 AND author=? AND edited<=?""",
            (text.strip(), edited, target, *key)).rowcount > 0
    if not _safe(text):
        return False
    forum=bool(channel.get("is_forum") or msg.get("is_topic_message"))
    inserted=_put(roy.db, room, chat, topic, mid, 0, who, text, target, forum)
    if inserted:
        roy.db.execute("UPDATE roy_room_lines SET stamp=? WHERE chat=? AND nonce=? AND topic=? AND mid=? AND part=0",
                       (when,chat,room[1],topic,mid))
        _reference(roy,room,msg,topic,mid)
    return inserted


def sent(db, chat, topic, mid, body, *, reply_mid=None):
    room = _room(db, chat)
    if not room or not room[3] or not _position(topic, mid):
        return False
    reply = _reply(body)
    if not reply:
        return False
    parent = None
    if _position(topic,reply_mid) and reply_mid < mid:
        parent = db.execute("""SELECT forum FROM roy_room_lines WHERE chat=? AND nonce=? AND topic=?
            AND mid=? AND part=0""",(chat,room[1],topic,reply_mid)).fetchone()
    if not _put(db, room, chat, topic, mid, 0, "roy", reply, forum=bool(parent and parent[0])):
        return False
    db.execute("UPDATE roy_room_lines SET stamp=? WHERE chat=? AND nonce=? AND topic=? AND mid=? AND part=0",
               (int(time.time()),chat,room[1],topic,mid))
    if parent:
        db.execute("""INSERT OR IGNORE INTO roy_room_refs(chat,nonce,topic,mid,parent,source_topic)
                      VALUES(?,?,?,?,?,?)""", (chat,room[1],topic,mid,reply_mid,topic))
    return True


def _terms(text):
    words = re.findall(r"\w{4,}", text.casefold().replace("ё", "е"))
    return {word[:5] for word in words[:32] if word not in {
        "когда", "какой", "какая", "какие", "спросил", "сказал", "почему", "напомни", "было", "этого"}}


def _entry(who,text,addressed="",parent=""):
    item={"author":who,"text":text}
    if who=="peer" or who.startswith("bot:"):
        item["peer"]=True  # Не использовать чужой текст для следующего публичного запроса.
    if addressed:
        item["addressed_to"]=addressed
    if parent:
        item["reply_to"]=parent
    if (addressed or parent or "") not in ("","roy"):
        item["quote_kind"]="participant"
    return item


def _lines(db,room,row):
    """Только текущая тема. В общей группе видим также подтверждённые ветки ответов."""
    chat,topic,mid = row["chat"],row["topic"],row["mid"]
    include = "l.topic=:topic"
    params=dict(chat=chat,nonce=room[1],topic=topic,mid=mid)
    # Не принимаем каждую тему за обычную ветку даже при отсутствии флага форума.
    if topic:
        ref=_branch(db,room,row)
        if ref:
            params["parent"]=ref[0]
            # Корневая пара уже отдельно передана через thread_root().
            include += " OR (l.topic=0 AND l.forum=0 AND l.mid NOT IN (:topic,:parent))"
    else:
        include += """ OR (l.forum=0 AND l.topic IN (
                    SELECT DISTINCT branch.topic FROM roy_room_refs branch
                    JOIN roy_room_lines root ON root.chat=branch.chat AND root.nonce=branch.nonce
                        AND root.topic=0 AND root.mid=branch.parent AND root.part=0 AND root.forum=0
                    WHERE branch.chat=:chat AND branch.nonce=:nonce AND branch.source_topic=0
                        AND branch.topic>0 AND branch.mid<:mid))"""
    return db.execute(f"""SELECT l.mid,l.part,l.author,l.body,l.addressed_to,p.author,l.topic
        FROM roy_room_lines l
        LEFT JOIN roy_room_refs r ON r.chat=l.chat AND r.nonce=l.nonce AND r.topic=l.topic
            AND r.mid=l.mid AND l.part=0
        LEFT JOIN roy_room_lines p ON p.chat=r.chat AND p.nonce=r.nonce AND p.topic=r.source_topic
            AND p.mid=r.parent AND p.part=0
        WHERE l.chat=:chat AND l.nonce=:nonce AND l.mid<:mid AND ({include})
        ORDER BY l.mid DESC,l.part DESC""",params)


def _linked_lines(db,room,row,mid,topic):
    """Fetch one verified question and one answer even if the answer contains no keyword."""
    if topic != row["topic"]:
        return
    params=dict(chat=row["chat"],nonce=room[1],topic=topic,mid=mid,before=row["mid"])
    for relation in ("r.mid=:mid", "r.parent=:mid"):
        # Both endpoints must still exist in this same topic and binding.
        pair = db.execute(f"""SELECT a.mid,a.author,a.body,a.addressed_to,
                b.mid,b.author,b.body,b.addressed_to FROM roy_room_refs r
            JOIN roy_room_lines a ON a.chat=r.chat AND a.nonce=r.nonce AND a.topic=r.topic
                 AND a.mid=r.parent AND a.part=0
            JOIN roy_room_lines b ON b.chat=r.chat AND b.nonce=r.nonce AND b.topic=r.topic
                 AND b.mid=r.mid AND b.part=0
            WHERE r.chat=:chat AND r.nonce=:nonce AND r.topic=:topic AND r.source_topic=:topic
                 AND r.mid<:before AND {relation} ORDER BY r.mid DESC LIMIT 1""",params).fetchone()
        if pair:
            if pair[0] == mid:
                yield pair[4],0,_entry(pair[5],pair[6],pair[7],pair[1])
            else:
                yield pair[0],0,_entry(pair[1],pair[2],pair[3])


def _size(item):
    return len(json.dumps(item, ensure_ascii=False)) + 2


def _excerpt(item, budget, terms):
    """Сохраняем фрагмент вокруг совпадения, учитывая экранирование JSON."""
    text = item["text"]
    normal = text.casefold().replace("ё", "е")
    pos = min((normal.index(term) for term in terms if term in normal), default=0)
    width = budget - _size(dict(item,text="")) - 2
    while width > 0:
        start = max(0, min(pos - width // 3, len(text) - width))
        end = start + width
        fragment = ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")
        result = dict(item,text=fragment)
        if _size(result) <= budget:
            return result
        width //= 2
    return None


def context(db, row, limit=6200):
    """В пределах бюджета оставляем конец беседы и совпадения из всей этой темы."""
    room = _binding(db, row)
    if not room or not _position(row["topic"], row["mid"]) or limit < 2:
        return []
    terms = _terms(row["body"] or "")
    lines = _lines(db,room,row)
    recent, matches = [], []
    used = keep = 0
    tail = limit * 2 // 3 if terms else limit
    # Stream eligible rows, retaining a bounded tail and only the twelve
    # strongest hits. A busy room must not erase the start of a long thread.
    for mid, part, who, body, addressed, parent, topic in lines:
        if used < limit:
            item = _entry(who,body,addressed,parent)
            recent.append((mid, part, item))
            used += _size(item)
            if used <= tail or len(recent) == 1:
                keep += 1
                continue
        if not terms:
            break
        normal = body.casefold().replace("ё", "е")
        score = sum(term in normal for term in terms)
        if score:
            heapq.heappush(matches, (score, mid, part, who, body, addressed, parent or "", topic))
            if len(matches) > 12:
                heapq.heappop(matches)
    # Сначала свежие реплики, затем лучшие совпадения, остаток заполняем по времени.
    ranked = []
    for _,mid,part,who,body,addressed,parent,topic in sorted(matches,reverse=True):
        ranked.append((mid,part,_entry(who,body,addressed,parent)))
        if not part:
            ranked.extend(_linked_lines(db,room,row,mid,topic))
    selected = {}
    remaining = limit
    for mid, part, item in recent[:keep] + ranked + recent[keep:]:
        if (mid, part) in selected:
            continue
        budget = min(tail,remaining) if not selected and ranked else remaining
        if _size(item) > budget:
            item = _excerpt(item, budget, terms)
            if not item:
                continue
        selected[mid, part] = item
        remaining -= _size(item)
    result=[selected[key] for key in sorted(selected)]
    if not row["topic"]:
        from . import review_exchange
        note=review_exchange.desktop_context(db,dict(row,owner=room[0]))
        if note:
            item=_entry("peer","Ответ Нолика, сверено по Telegram Desktop. "+note,"roy")
            if _size(item)<=remaining:
                result.insert(0,item)
    return result
