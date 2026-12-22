"""Ответы участникам привязаны к входящему чату, теме и сообщению."""
import re
import time

from . import brain, rooms


def peer_sender(roy,chat,actor):
    """За пределами исходной группы нужна полная пара Telegram ID и username."""
    from . import escalation
    if (not isinstance(actor,dict) or actor.get("is_bot") is not True
            or type(actor.get("id")) is not int or str(actor["id"])!=roy.get("peer")
            or not escalation._pinned(roy) or not rooms.allowed(roy.db,int(roy.get("peer_group")))):
        return False
    original = str(chat)==roy.get("peer_group")
    if original and "username" not in actor:
        return True
    name = actor.get("username")
    return (isinstance(name,str) and name.casefold()==escalation._PEER.casefold()
            and (original or rooms.public(roy.db,chat)))


def local_question(roy,msg,topic):
    """Ссылка на сообщение в другой группе или теме не адресует вопрос Рою."""
    from . import group, listening
    if "external_reply" in msg:
        return False
    if "reply_to_message" not in msg:
        return True
    parent = group._mapping(msg["reply_to_message"])
    origin = group._mapping(parent.get("chat",msg["chat"]))
    mid = parent.get("message_id")
    if (origin.get("id")!=msg["chat"]["id"] or not group._direct(parent) or "external_reply" in parent
            or type(mid) is not int or not 0<mid<msg["message_id"]):
        return False
    source = listening.topic(parent)
    if mid==topic and "forum_topic_created" in parent:
        return source in (0,topic)
    if not group._is_bot(roy,parent.get("from")):
        return False
    if source==topic:
        return True
    forum = (msg["chat"].get("is_forum") or origin.get("is_forum")
             or msg.get("is_topic_message") or parent.get("is_topic_message"))
    return bool(not forum and source==0 and topic==mid)


def recall(roy,msg,text,topic):
    """В приоритете процитированный вопрос. У напоминания ищем вопрос той же темы."""
    from . import dialogue, escalation, peer_conversation
    if not re.fullmatch(r"(?i)(?:пожалуйста[ ,]+)?(?:ответь|дай ответ)(?:\s+на)?"
                        r"(?:\s+вопрос\w*)?\s+нолик[уа](?:\s+по пунктам)?[!. ]*",text):
        return False
    chat = msg["chat"]["id"]
    now = int(roy.now())
    mid = msg["message_id"]
    parent = msg.get("reply_to_message") or {}
    target = None
    source_topic = topic
    valid = isinstance(parent,dict)
    if valid and parent:
        origin = parent.get("chat", msg["chat"])
        author = parent.get("from")
        from . import group
        valid = (isinstance(origin,dict) and origin.get("id")==chat
                 and parent.get("message_thread_id",topic)==topic
                 and peer_sender(roy,chat,author) and group._direct(parent))
        if valid:
            # Только напоминание позволяет вернуться к последнему вопросу.
            # Если конкретный вопрос удалён, не отвечаем на другой вместо него.
            quoted = peer_conversation.without_address(parent.get("text") or "", roy.get("username"))
            reminder = isinstance(quoted,str) and re.match(
                r"(?i)^(?:(?:рой|roy|нолик)[, :]+)?(?:жду|ожидаю|напоминаю|ответь)\b", quoted)
            if not reminder:
                target = parent.get("message_id")
                valid = valid and type(target) is int and 0 < target < mid
                # Вне форума сама ссылка на корневую реплику может создавать ветку.
                if (valid and topic == target and not msg.get("is_topic_message")
                        and not parent.get("is_topic_message") and "message_thread_id" not in parent):
                    source_topic = 0
    if (valid and "external_reply" not in msg and "external_reply" not in parent
            and escalation._pinned(roy) and rooms.allowed(roy.db,int(roy.get("peer_group")))
            and rooms.public(roy.db,chat)):
        for row in roy.db.execute("""SELECT mid,body,state FROM dialogue
                WHERE chat=? AND topic=? AND owner=? AND actor=? AND peer=1 AND quote_kind='peer_question' AND mid<?
                AND stamp BETWEEN ? AND ? AND (? IS NULL OR mid=?) ORDER BY mid DESC LIMIT 10""",
                (chat,source_topic,roy.owner,roy.get("peer"),mid,max(rooms.since(roy.db,chat),now-1800),now,target,target)):
            if not peer_conversation.is_question(row["body"]):
                continue
            if row["state"]!="queued":
                roy.db.execute("""INSERT OR IGNORE INTO dialogue
                   (chat,mid,actor,owner,body,peer,state,stamp,publish,quote_kind,topic,target_mid)
                   VALUES(?,?,?,?,?,0,'queued',?,1,'peer_return',?,?)""",
                   (chat,mid,roy.owner,roy.owner,row["body"],now,source_topic,row["mid"]))
                roy.event("dialogue.peer_return")
            return True
    dialogue.send(roy.db,chat,"В этой теме не нашёл свежего вопроса Нолика. Ответьте на его сообщение с вопросом.",
                  thread=topic,mid=mid)
    return True


def _allowed(db,row):
    from . import dialogue
    meta=dialogue._current(db,row)
    if not meta or not db.execute("""SELECT 1 FROM dialogue WHERE chat=? AND mid=? AND state='queued'
            AND body=? AND actor=? AND topic=? AND quote_kind=? AND stamp=?
            AND owner=? AND peer=? AND publish=? AND target_mid=?""",
            tuple(row[k] for k in ("chat","mid","body","actor","topic","quote_kind","stamp",
                                   "owner","peer","publish","target_mid"))).fetchone():
        return False
    if row["chat"]>0:
        return bool(row["peer"] and row["quote_kind"]=="peer_dm")
    if not rooms.public(db,row["chat"]) or not row["publish"]:
        return False
    if row["peer"]:
        return row["quote_kind"]=="peer_question" and not row["target_mid"]
    return (row["actor"]==row["owner"] and row["quote_kind"]=="peer_return" and
            db.execute("""SELECT 1 FROM dialogue WHERE chat=? AND topic=? AND mid=? AND peer=1 AND
                     quote_kind='peer_question' AND owner=? AND actor=? AND body=? AND stamp>=?""",
                     (row["chat"],row["topic"],row["target_mid"],row["owner"],meta.get("peer"),
                      row["body"],row["stamp"]-1800)).fetchone())


def reply(db,core,row):
    from . import dialogue, peer_conversation
    from .bot import clean,SECRET
    from .core import CoreError
    if row["quote_kind"] not in ("peer_question","peer_return","peer_dm"):
        return False
    if row["quote_kind"]=="peer_dm" and not peer_conversation.is_question(row["body"]):
        return False
    keys = row["chat"],row["mid"]
    answer=""
    if _allowed(db,row):
        retry = not row["retry_at"] and time.time() - row["stamp"] < 120
        try:
            with brain.turn(db,row["actor"],private=False):
                answer=clean(peer_conversation.answer(brain.preferred(core), row["body"],
                                                      defer_failure=retry),2900)
        except (ValueError,CoreError,OSError):
            # Короткий сбой исполнителя не удаляет вопрос. Пока ждём, обслуживаем другие темы.
            if retry:
                with db:
                    if _allowed(db,row):
                        db.execute("""UPDATE dialogue SET retry_at=? WHERE chat=? AND mid=?
                                      AND state='queued' AND retry_at=0""",(int(time.time())+4,*keys))
                        return True
            answer=peer_conversation._MISSING
    with db:
        if not answer or SECRET.search(answer) or not _allowed(db,row):
            db.execute("DELETE FROM dialogue WHERE chat=? AND mid=? AND state='queued'",keys)
            return True
        changed=db.execute("""UPDATE dialogue SET state='done',answer=? WHERE chat=? AND mid=? AND state='queued'""",
                           (answer,*keys))
        if not changed.rowcount:return True
        if row["chat"]<0:
            dialogue.send(db,row["chat"],answer,thread=row["topic"],mid=row["target_mid"] or row["mid"],
                          limit=2900)
        else:
            cur=db.execute("""INSERT INTO outbox(owner,body,buttons,topic,reply_mid,auto_token)
                              VALUES(?,?,'null',0,?,'')""",(row["chat"],answer,row["mid"]))
            if not rooms.track_peer(db,cur.lastrowid,*keys):
                db.execute("DELETE FROM outbox WHERE id=?",(cur.lastrowid,))
                return True
        db.execute("INSERT INTO events VALUES(?,?,0)",(int(time.time()),"dialogue.direct_answer"))
    return True


def reviews(roy):
    from . import peer_files,escalation,peer_conversation
    if not escalation._pinned(roy) or not rooms.allowed(roy.db,int(roy.get("peer_group"))):
        return "Рецензент не подключён."
    from . import review_exchange
    items=peer_files.recent_reports(roy.db,roy.owner)
    state = review_exchange.latest(roy)
    if state:
        items.insert(0, state)
    remaining = 5
    for row in roy.db.execute("""SELECT answer,body,quote_kind FROM dialogue WHERE owner=? AND actor=? AND peer=1
            AND chat IN (?,?) AND stamp>=? AND state='done' AND quote_kind NOT IN ('peer_question','peer_return')
            AND answer<>'' ORDER BY stamp DESC,mid DESC""",
            (roy.owner,roy.get("peer"),roy.get("peer_group"),roy.get("peer"),
             max(int(roy.now())-86400,rooms.since(roy.db,int(roy.get("peer_group")))))):
        # Личный вопрос рецензента получает ответ самого Роя. Он не является заключением.
        if row["quote_kind"]=="peer_dm" and peer_conversation.is_question(row["body"]):
            continue
        items.append(row["answer"])
        remaining -= 1
        if not remaining:
            break
    return "\n\n".join(items)[:3400] or "Нет доступных заключений."
