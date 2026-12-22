"""Группы Telegram одного владельца. Транзакцией управляет вызывающий код."""
import re
import secrets
import time

_MODES = {"pending":"Ожидает решения", "denied":"Запрещён", "owner":"Только владелец",
          "name":"Только по имени", "talk":"Беседа"}
_PAGE = 5


def _chat(chat):
    return type(chat) is int and -(2**52) < chat < 0


def _exists(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()


def _meta(db):
    return dict(db.execute("SELECT k,v FROM meta WHERE k IN ('owner','group','group_since','public_talk')"))


def _old(meta, chat):
    if str(chat) != meta.get("group") or not re.fullmatch(r"[1-9][0-9]{0,15}",meta.get("owner","")):
        return "", 0
    return ("talk" if meta.get("public_talk") == str(chat) else "owner",
            int(meta.get("group_since") or 0))


def install(db):
    from . import room_history
    room_history.install(db)
    _install_rooms(db)
    if not _exists(db,"dialogue"):return
    # Однократный перенос действующих разрешений. После отключения владельцем
    # перезапуск не должен самовольно включать журнал заново.
    if db.execute("INSERT OR IGNORE INTO meta(k,v) VALUES('room_history_v1','1')").rowcount:
        for chat, in db.execute("SELECT chat FROM roy_rooms WHERE mode='talk'").fetchall():
            if conversation(db,chat):
                room_history.enable(db,chat)


def _install_rooms(db):
    db.execute("""CREATE TABLE IF NOT EXISTS roy_rooms(
        chat INTEGER PRIMARY KEY CHECK(chat<0), owner INTEGER NOT NULL, title TEXT NOT NULL,
        mode TEXT NOT NULL, since INTEGER NOT NULL, nonce TEXT UNIQUE NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_room_outbox(
        id INTEGER PRIMARY KEY, chat INTEGER NOT NULL, nonce TEXT NOT NULL,
        target INTEGER, topic INTEGER, reply_mid INTEGER, auto_token TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_peer_outbox(
        id INTEGER PRIMARY KEY, owner INTEGER NOT NULL, peer INTEGER NOT NULL, mid INTEGER NOT NULL,
        chat INTEGER NOT NULL, nonce TEXT NOT NULL, name TEXT NOT NULL, stamp INTEGER NOT NULL,
        UNIQUE(peer,mid))""")
    if _exists(db,"outbox"):
        if "target" not in {r[1] for r in db.execute("PRAGMA table_info(roy_room_outbox)")}:
            for column in ("target INTEGER","topic INTEGER","reply_mid INTEGER","auto_token TEXT"):
                db.execute("ALTER TABLE roy_room_outbox ADD COLUMN " + column)
            db.execute("""UPDATE roy_room_outbox SET (target,topic,reply_mid,auto_token)=(
                SELECT owner,topic,reply_mid,auto_token FROM outbox WHERE id=roy_room_outbox.id)""")
        db.execute("""CREATE TRIGGER IF NOT EXISTS roy_room_unlink AFTER DELETE ON outbox
                      BEGIN DELETE FROM roy_room_outbox WHERE id=OLD.id; END""")
        db.execute("""CREATE TRIGGER IF NOT EXISTS roy_peer_unlink AFTER DELETE ON outbox
                      BEGIN DELETE FROM roy_peer_outbox WHERE id=OLD.id; END""")
    meta = _meta(db)
    if not re.fullmatch(r"-[1-9]\d{0,15}",meta.get("group","")):
        return
    chat = int(meta["group"])
    mode, stamp = _old(meta,chat)
    if mode and _chat(chat) and int(meta["owner"]) > 0:
        if mode == "talk":
            stamp = max(stamp,int(time.time()))
        db.execute("INSERT OR IGNORE INTO roy_rooms VALUES(?,?,?,?,?,?)",
                   (chat,int(meta["owner"]),"",mode,stamp,secrets.token_urlsafe(12)))


def _state(db, chat):
    if not _chat(chat):
        return "", 0
    meta = _meta(db)
    if _exists(db,"roy_rooms"):
        row = db.execute("SELECT owner,mode,since FROM roy_rooms WHERE chat=?", (chat,)).fetchone()
        if row:
            return (row[1],row[2]) if str(row[0]) == meta.get("owner") else ("",0)
    return _old(meta, chat)


def allowed(db, chat):
    return _state(db,chat)[0] in ("owner","name","talk")


def public(db, chat):
    return _state(db,chat)[0] in ("name","talk")


def conversation(db, chat):
    return _state(db,chat)[0] == "talk"


def since(db, chat):
    return _state(db,chat)[1]


def track(db, chat, outbox_id):
    """Связь с группой для отложенных ответов, включая адресованные владельцу."""
    if not _chat(chat) or not _exists(db,"roy_room_outbox"):
        return
    if not allowed(db,chat):
        db.execute("DELETE FROM outbox WHERE id=?", (outbox_id,))
        return
    if not db.execute("SELECT 1 FROM roy_rooms WHERE chat=?", (chat,)).fetchone():
        install(db)
    db.execute("""INSERT INTO roy_room_outbox(id,chat,nonce,target,topic,reply_mid,auto_token)
                  SELECT o.id,r.chat,r.nonce,o.owner,o.topic,o.reply_mid,o.auto_token
                  FROM roy_rooms r JOIN outbox o ON o.id=? WHERE r.chat=?""",(outbox_id,chat))


def _peer_binding(db, outbox_id, peer, mid):
    """Лишь ответ на входящий личный вопрос текущего закреплённого собеседника."""
    from . import escalation
    if not all(type(v) is int and 0 < v < 2**63 for v in (outbox_id, peer, mid)):
        return None
    row = db.execute("""SELECT d.owner,d.chat,d.mid,r.chat,r.nonce,n.v,d.stamp
        FROM outbox o JOIN dialogue d ON d.chat=o.owner AND d.mid=o.reply_mid
        JOIN roy_rooms r ON r.owner=d.owner
        JOIN meta n ON n.k='peer_name' AND n.v=? COLLATE NOCASE
        WHERE o.id=? AND o.owner=? AND o.reply_mid=? AND o.buttons='null'
          AND o.topic=0 AND o.auto_token='' AND length(trim(o.body))>0
          AND d.actor=d.chat AND d.peer=1 AND d.publish=0 AND d.quote_kind='peer_dm'
          AND d.state='done' AND d.answer=o.body AND d.topic=0 AND d.auto_token=''
          AND d.owner>0 AND d.owner<>d.chat AND length(trim(d.body))>0
          AND r.mode IN ('owner','name','talk') AND r.nonce<>''
          AND CAST(d.owner AS TEXT)=(SELECT v FROM meta WHERE k='owner')
          AND CAST(d.chat AS TEXT)=(SELECT v FROM meta WHERE k='peer')
          AND CAST(r.chat AS TEXT)=(SELECT v FROM meta WHERE k='peer_group')
          AND CAST(r.chat AS TEXT)=(SELECT v FROM meta WHERE k='group')
          AND NOT EXISTS (SELECT 1 FROM roy_room_outbox WHERE id=o.id)""",
        (escalation._PEER, outbox_id, peer, mid)).fetchone()
    return tuple(row) if row else None


def track_peer(db, outbox_id, peer, mid):
    """Связать уже записанный ответ с вопросом в транзакции завершения диалога."""
    if not db.execute("SELECT 1 FROM roy_rooms WHERE chat=(SELECT v FROM meta WHERE k='peer_group')").fetchone():
        _install_rooms(db)  # Группа могла быть подключена после запуска Роя.
    binding = _peer_binding(db, outbox_id, peer, mid)
    if not binding:
        return False
    return db.execute("""INSERT OR IGNORE INTO roy_peer_outbox
        (id,owner,peer,mid,chat,nonce,name,stamp) VALUES(?,?,?,?,?,?,?,?)""",
        (outbox_id,*binding)).rowcount == 1


def deliverable(roy, row):
    db, target = roy.db, row["owner"]
    fields = ("id","owner","body","buttons","topic","reply_mid","auto_token")
    if not set(fields).issubset(row.keys()):
        return False
    if not db.execute("""SELECT 1 FROM outbox WHERE id=? AND owner=? AND body=? AND buttons IS ?
                      AND topic IS ? AND reply_mid IS ? AND auto_token IS ?""",
                      tuple(row[k] for k in fields)).fetchone():
        return False
    if _exists(db, "roy_peer_outbox"):
        saved = db.execute("""SELECT owner,peer,mid,chat,nonce,name,stamp FROM roy_peer_outbox
                              WHERE id=?""", (row["id"],)).fetchone()
        if saved:
            from . import escalation
            return bool(roy.owner == saved[0] and target == saved[1] and escalation._pinned(roy)
                        and type(saved[6]) is int and 0 <= roy.now()-saved[6] <= 900
                        and tuple(saved) == _peer_binding(db, row["id"], target, row["reply_mid"]))
    if not (target == roy.owner > 0 or allowed(db,target)):
        return False
    if not _exists(db,"roy_room_outbox"):
        return True
    linked = db.execute("""SELECT b.chat,b.nonce,r.nonce,b.target,b.topic,b.reply_mid,b.auto_token FROM roy_room_outbox b
                           LEFT JOIN roy_rooms r USING(chat) WHERE b.id=?""",(row["id"],)).fetchone()
    if target<0 and row["reply_mid"] and _exists(db,"dialogue"):
        # Отзыв рецензента в исходной группе отменяет и ещё не отправленные
        # ответы на его вопросы в других группах, включая повтор по просьбе владельца.
        question = db.execute("""SELECT owner,actor,topic,state FROM dialogue
                              WHERE chat=? AND mid=? AND peer=1 AND quote_kind='peer_question'""",
                              (target,row["reply_mid"])).fetchone()
        if question:
            from . import escalation
            if (not linked or not public(db,target) or not escalation._pinned(roy)
                    or not allowed(db,int(roy.get("peer_group")))
                    or tuple(question)!=(roy.owner,int(roy.get("peer")),row["topic"],"done")):
                return False
    return not linked or (linked[1] == linked[2] and allowed(db,linked[0]) and target in (roy.owner,linked[0])
                          and tuple(linked[3:]) == (target,row["topic"],row["reply_mid"],row["auto_token"]))


def _clear(roy, chat, *, forget):
    db = roy.db
    from . import room_history
    room_history.clear(db,chat)
    if hasattr(roy,"_recent_photos"):
        roy._recent_photos = {key:value for key,value in roy._recent_photos.items() if key[0]!=chat}
    if forget:
        from . import listening
        listening.forget(db,chat)
    db.execute("DELETE FROM dialogue WHERE chat=?", (chat,))
    db.execute("DELETE FROM meta WHERE k LIKE ?",(f"wake:{chat}:%",))
    db.execute("""DELETE FROM outbox WHERE owner=? OR id IN (SELECT id FROM roy_room_outbox WHERE chat=?)
                  OR id IN (SELECT id FROM roy_peer_outbox WHERE chat=?)""", (chat,chat,chat))


def _save(roy, chat, title, mode, stamp=None):
    if stamp is None:
        stamp = int(roy.now())
    roy.db.execute("""INSERT OR REPLACE INTO roy_rooms VALUES(?,?,?,?,?,?)""",
                   (chat,roy.owner,title,mode,stamp,secrets.token_urlsafe(12)))
    if roy.get("group") == str(chat):
        roy.put("public_talk",chat if mode in ("name","talk") else "")
        roy.put("group_since",stamp)
    if mode=="talk":
        from . import room_history
        room_history.enable(roy.db,chat)
    roy.event("room."+mode)


def _clean_title(value):
    from .bot import clean
    if not isinstance(value,str):
        return ""
    return "".join(c for c in clean(" ".join(value.split()),96) if c.isprintable()).strip()


def remember_title(roy, event):
    """Название берётся только из сведений Telegram об уже разрешённой группе."""
    channel = event.get("chat") if isinstance(event,dict) else None
    if not isinstance(channel,dict) or channel.get("type") not in ("group","supergroup"):
        return
    chat = channel.get("id")
    title = _clean_title(event.get("new_chat_title") or channel.get("title"))
    if not title or not allowed(roy.db,chat):
        return
    if not roy.db.execute("SELECT 1 FROM roy_rooms WHERE chat=?", (chat,)).fetchone():
        install(roy.db)
    roy.db.execute("UPDATE roy_rooms SET title=? WHERE owner=? AND chat=? AND title<>?",
                   (title,roy.owner,chat,title))


def _title(roy, chat):
    row = roy.db.execute("SELECT title FROM roy_rooms WHERE chat=? AND owner=?", (chat,roy.owner)).fetchone()
    return row[0] if row else ""


def revoke(roy, chat):
    if not _chat(chat) or not roy.owner:
        return False
    _clear(roy,chat,forget=True)
    _save(roy,chat,_title(roy,chat),"denied")
    if roy.get("group") == str(chat):
        roy.put("group","")
        roy.put("group_since","")
    if roy.get("public_talk") == str(chat):
        roy.put("public_talk","")
    if roy.get("peer_group") == str(chat):
        for key in ("peer","peer_group","peer_name","peer_target","peer_question","peer_start","peer_until",
                    "peer_topic","peer_sent_mid"):
            roy.put(key,"")
    return True


def legacy(roy, chat, title="", *, confirmed=False):
    """Старое приглашение не заменяет решение по уже известному чату."""
    if not _chat(chat) or not roy.owner:
        return False
    prior = roy.db.execute("SELECT 1 FROM roy_rooms WHERE chat=?", (chat,)).fetchone()
    if prior and (not confirmed or allowed(roy.db,chat)):
        return allowed(roy.db,chat)
    # Повторное подключение возможно по свежему одноразовому коду от владельца.
    # Совпадения названия группы для отмены запрета недостаточно.
    _save(roy,chat,_clean_title(title),"owner")
    return True


def migrate(roy, old, new):
    if (not _chat(new) or old == new or not allowed(roy.db,old)):
        return False
    if roy.db.execute("SELECT 1 FROM roy_rooms WHERE chat=?", (new,)).fetchone():
        revoke(roy,old)
        return False
    from . import room_history
    saved = room_history.enabled(roy.db,old)
    mode = _state(roy.db,old)[0]
    _clear(roy,old,forget=True)
    title = _title(roy,old)
    _save(roy,old,title,"denied")
    if roy.get("group") == str(old):
        roy.put("group",new)
    if roy.get("peer_group") == str(old):
        roy.put("peer_group",new)
        roy.put("peer_until","")
        roy.put("peer_question","")
    _save(roy,new,title,mode)
    if not saved:room_history.clear(roy.db,new)
    return True


def _switch(roy, chat, mode):
    if mode == "denied":
        return revoke(roy,chat)
    if allowed(roy.db,chat):
        _clear(roy,chat,forget=conversation(roy.db,chat))
    _save(roy,chat,_title(roy,chat),mode)
    return True


def set_public(roy, chat, enabled):
    if type(enabled) is not bool or not allowed(roy.db,chat):
        return False
    return _switch(roy,chat,"talk" if enabled else "owner")


def _private(roy):
    return roy.owner > 0 and getattr(roy,"_incoming",None) in (None,(roy.owner,roy.owner))


def _menu(roy, page=0, focus=None):
    rows = roy.db.execute("""SELECT chat,title,mode,nonce FROM roy_rooms WHERE owner=?
        ORDER BY mode='pending' DESC,since DESC,chat""",(roy.owner,)).fetchall()
    if focus is not None:
        page = next((i//_PAGE for i,r in enumerate(rows) if r[0]==focus),0)
    pages = max(1,(len(rows)+_PAGE-1)//_PAGE)
    page = min(page,pages-1)
    text = [f"Чаты Роя · {page+1}/{pages}",
            "Только по имени — отвечаю на обращения к Рою и ответы на его сообщения.",
            "Беседа — я учитываю новые реплики и продолжения без имени, даже после паузы. «Рой, отбой» отключает подсказки до нового обращения. Гости не получают доступ к проектам.",
            "Запрет отключает чат и удаляет его локальный контекст.",
            "Для подключения напишите в группе «Рой, подключи этот чат» и подтвердите здесь."]
    from . import room_history
    text.append("В режиме «Беседа» по умолчанию сохраняются текст и подписи всех участников у владельца для ответов в той же теме. Отключение очищает историю.")
    buttons = []
    for i,(chat,title,mode,nonce) in enumerate(rows[page*_PAGE:(page+1)*_PAGE],1):
        label = title or ("Основная группа" if roy.get("group")==str(chat) else "Группа")
        text.append(f"\n{i}. {label} · {chat}\n{_MODES[mode]}")
        choices = []
        if mode in ("pending","denied"):
            text.append("Выберите режим, чтобы разрешить этот чат.")
        for key,label in (("name","По имени"),("talk","Беседа"),("denied","Запретить")):
            if key != mode:
                choices.append((f"{i} · {label}", f"room:{key}:{nonce}"))
        if mode=="talk":
            saved=room_history.enabled(roy.db,chat)
            text.append("Память чата включена" if saved else "Память только на время беседы")
            key,label=("forget","Стереть память") if saved else ("remember","Включить память")
            choices.append((f"{i} · {label}", f"room:{key}:{nonce}"))
        buttons.append(choices)
    nav = [(label,f"room:page:{index}") for index,label in ((page-1,"←"),(page+1,"→")) if 0<=index<pages]
    if nav:
        buttons.append(nav)
    roy.queue("\n".join(text),buttons or None)


def command(roy, text):
    if not isinstance(text,str) or text.strip().casefold() != "/chats":
        return False
    if _private(roy):
        _menu(roy)
    return True


def callback(roy, data):
    if not isinstance(data,str) or not data.startswith("room:"):
        return False
    if not _private(roy):
        return True
    if page := re.fullmatch(r"room:page:(\d{1,8})",data):
        _menu(roy,int(page[1]))
        return True
    match = re.fullmatch(r"room:(name|talk|denied|remember|forget):([A-Za-z0-9_-]{16})",data)
    row = match and roy.db.execute("SELECT chat FROM roy_rooms WHERE owner=? AND nonce=?",
                                   (roy.owner,match[2])).fetchone()
    if not row:
        roy.queue("Кнопка устарела. Откройте /chats для актуального списка.")
        return True
    if match[1] in ("remember","forget"):
        from . import room_history
        if conversation(roy.db,row[0]):
            if match[1]=="remember":
                if not room_history.enabled(roy.db,row[0]):
                    room_history.enable(roy.db,row[0])
            elif room_history.enabled(roy.db,row[0]):
                # Очищаем также старые пары, отложенные ответы и меняем nonce.
                _switch(roy,row[0],"talk")
                room_history.clear(roy.db,row[0])
    else:
        _switch(roy,row[0],match[1])
    _menu(roy,focus=row[0])
    return True


def connect(roy, msg):
    from . import group
    if not isinstance(msg,dict) or not isinstance(msg.get("text"),str):
        return False
    text = msg["text"].strip()
    name = group._username(roy)
    if not (name and text.casefold() == "/roy_connect@"+name.casefold()
            or re.fullmatch(r"(?:рой|roy)[,\s!]+подключи\s+этот\s+чат[.!]?",text,re.I)):
        return False
    actor, channel, date = msg.get("from"), msg.get("chat"), msg.get("date")
    if not isinstance(channel,dict) or channel.get("type") not in ("group","supergroup"):
        return False
    chat = channel.get("id")
    if (not _chat(chat) or not isinstance(actor,dict) or type(actor.get("id")) is not int
            or not roy.owner or actor["id"] != roy.owner or actor.get("is_bot") is not False
            or not group._direct(msg) or type(date) is not int or not 0 <= roy.now()-date < 120):
        return True
    title = _clean_title(channel.get("title"))
    if not allowed(roy.db,chat):
        _save(roy,chat,title,"pending")
    _menu(roy,focus=chat)
    return True
