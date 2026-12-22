"""Текст рецензента и отдельное вложение в одной обычной группе Telegram."""
import hashlib
import re
import time


_SUM = re.compile(r"(?i)\bsha[- ]?256\s*[:=]?\s*([a-f0-9]{64})\b")
_FILE = re.compile(r"(?i)\b(?:файл\w*|вложени\w*|приложил\w*|attached|attachment)\b")


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS roy_review_parts(
        digest TEXT NOT NULL, chat INTEGER NOT NULL, answer INTEGER NOT NULL, topic INTEGER NOT NULL,
        stamp INTEGER NOT NULL, checksum TEXT NOT NULL, document INTEGER, summary TEXT DEFAULT '',
        PRIMARY KEY(chat,answer), UNIQUE(chat,document))""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS roy_parts_revoke AFTER INSERT ON meta
        WHEN NEW.k IN ('owner','group','peer','peer_group','peer_name','rights')
        BEGIN DELETE FROM roy_review_parts; END""")


def declared(text):
    hits=_SUM.findall(text)
    return hits[0].lower() if len(hits)==1 and _FILE.search(text) else ""


def announce(db,delivery,mid,topic,stamp,text):
    checksum=declared(text)
    if not checksum or checksum==delivery["digest"]:
        return text
    db.execute("DELETE FROM roy_review_parts WHERE stamp<?",(stamp-86400,))
    db.execute("""INSERT OR IGNORE INTO roy_review_parts(digest,chat,answer,topic,stamp,checksum)
        VALUES(?,?,?,?,?,?)""",(delivery["digest"],delivery["origin"],mid,topic,stamp,checksum))
    # Полная контрольная сумма остаётся в локальной сверке, не попадает в диалог.
    return _SUM.sub("[контрольная сумма]",text)


def adjacent(roy,msg):
    """Только следующий документ от того же бота без адресации в другую ветку."""
    from . import listening, review_exchange
    if (msg["chat"].get("is_forum") or msg.get("is_topic_message") or "external_reply" in msg
            or msg.get("reply_to_message") or msg.get("caption") or listening.topic(msg)!=0):
        return None
    row=roy.db.execute("""SELECT d.*,p.stamp AS announced FROM roy_review_parts p
        JOIN roy_review_delivery d ON d.digest=p.digest AND d.origin=p.chat
        WHERE p.chat=? AND p.answer=? AND p.document IS NULL AND d.peer=? AND d.owner=? AND d.state='sent'""",
        (msg["chat"]["id"],msg["message_id"]-1,msg["from"]["id"],roy.owner)).fetchone()
    if (row and 0<=msg["date"]-row["announced"]<=90
            and review_exchange._active(roy.db,row,int(roy.now()),86400)):
        return row["announced"]
    return None


def expected(db,chat,mid):
    row=db.execute("""SELECT checksum FROM roy_review_parts WHERE chat=? AND document=?""",(chat,mid)).fetchone()
    return row[0] if row else ""


def findings(data):
    """Только нормализованные признаки отчёта, ни одной команды или цитаты из файла."""
    text=data.decode("utf-8-sig")
    states=re.findall(r"\b(?:CONDITIONAL|CHECKED|INSUFFICIENT_DATA|DISPROVED|PROVED)\b",text)
    status=next((k for k in ("CONDITIONAL","DISPROVED","INSUFFICIENT_DATA") if k in states),"")
    parts=["Статус в тексте отчёта — "+status] if status else []
    tags=[]
    for level,title in re.findall(r"(?im)^[ \t]*[PР]([0-4])\.\s*([^\r\n]{1,200})",text):
        category=next((label for pat,label in (
            ("сквозн|живой провер|жив[а-я]+ провер","сквозная проверка"),
            ("наблюдени|readback","проверка результата записи"),
            ("привязк|уточнени","привязка уточнений"),
            ("герметич|автономн","изоляция тестов"),
        ) if re.search(pat,title,re.I)),"")
        if category and len(tags)<5:
            tags.append("P"+level+" — "+category)
    if tags:
        parts.append("Темы отчёта. "+", ".join(tags))
    return ". ".join(parts)


def quoted(db,digest,answer,text):
    if declared(text) and db.execute("""SELECT 1 FROM roy_review_parts WHERE digest=? AND answer=?
                                     AND checksum=?""",(digest,answer,declared(text))).fetchone():
        return _SUM.sub("[контрольная сумма]",text)
    return text


def complete(db,chat,mid,raw,*,desktop=False):
    from . import peer_files
    checksum=expected(db,chat,mid)
    if not checksum:
        return
    if not isinstance(raw,bytes) or hashlib.sha256(raw).hexdigest()!=checksum:
        raise ValueError("Контрольная сумма документа не совпала")
    summary=peer_files._summary(raw,len(raw))
    source="Telegram Desktop" if desktop else "Telegram"
    summary=f"{source} · документ №{mid} · {len(raw)} байт · SHA-256 совпал.\n"+findings(raw)+"\n"+summary
    changed=db.execute("UPDATE roy_review_parts SET summary=? WHERE chat=? AND document=? AND summary=''",
                       (summary.strip(),chat,mid))
    if changed.rowcount:
        from . import room_history
        room=room_history._room(db,chat)
        brief=summary.partition("\nВложение Нолика.")[0].strip()
        if room and room[3] and room_history._safe(brief):
            room_history._put(db,room,chat,0,mid,1,"peer",brief,"roy")


def latest(db,digest):
    row=db.execute("""SELECT summary FROM roy_review_parts WHERE digest=? AND summary<>''
        ORDER BY answer DESC LIMIT 1""",(digest,)).fetchone()
    return row[0] if row else ""


def restore(db,digest,answer,document,text,raw,*,ack=False):
    """Уже доставленные идентификаторы. Восстановление только при совпадении журнала и SHA."""
    from . import review_exchange
    now=int(time.time())
    d=db.execute("SELECT * FROM roy_review_delivery WHERE digest=?",(digest,)).fetchone()
    if (not d or d["state"]!="sent" or d["answered"] not in (None,answer)
            or not review_exchange._active(db,d,now,86400) or document!=answer+1
            or not d["mid"]<answer or "ROY-"+digest[:12] not in text
            or declared(text)!=hashlib.sha256(raw).hexdigest()):
        raise ValueError("Неподтверждённое сообщение")
    chat=d["origin"]
    rows=db.execute("""SELECT mid,topic,body FROM roy_room_lines WHERE chat=? AND nonce=? AND part=0
        AND mid IN (?,?) AND author='peer' AND edited=0 AND forum=0 ORDER BY mid""",
        (chat,d["nonce"],answer,document)).fetchall()
    if (len(rows)!=2 or rows[0][1] not in review_exchange.thread_ids(db,d)
            or rows[0][2]!=_SUM.sub("[контрольная сумма]",text)
            or rows[1][1]!=0 or rows[1][2]!="[Вложение: документ]"):
        raise ValueError("Нет подтверждённой пары в истории")
    if latest(db,digest):
        return False
    ask=db.execute("""SELECT mid FROM roy_report_request WHERE digest=? AND state='sent' AND mid<?""",
                   (digest,answer)).fetchone()
    if not ask:
        raise ValueError("Нет подтверждённого запроса")
    announce(db,d,answer,rows[0][1],now,text)
    db.execute("UPDATE roy_review_parts SET document=? WHERE chat=? AND answer=?",(document,chat,answer))
    complete(db,chat,document,raw,desktop=True)
    db.execute("UPDATE roy_review_delivery SET answered=? WHERE digest=?",(answer,digest))
    db.execute("""INSERT OR IGNORE INTO roy_room_refs(chat,nonce,topic,mid,parent,source_topic)
                  VALUES(?,?,?,?,?,0)""",(chat,d["nonce"],rows[0][1],answer,ask[0]))
    if ack:
        from . import peer_files
        peer_files._receipt(db,dict(chat=chat,origin=chat,topic=0,mid=document),"read")
    db.execute("INSERT INTO events VALUES(?,?,0)",(now,"review.restored"))
    return True
