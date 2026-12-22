"""Закрытые вопросы Нолику. Только локальная очередь, без выдачи прав."""
import re

from . import dialogue


_PEER = "R2D2_V20_bot"
QUESTIONS = {
    "release_revision": "План требует опубликовать старую версию, рабочая копия уже новее. Как проверить расхождение ревизий и что зафиксировать до решения владельца о публикации? Укажи проверяемый критерий.",
    "project_mcp": "В проектном чате модель не видит инструменты MCP. Как отличить ошибку регистрации сервера от отсутствия прав и проверить восстановление чтением VERSION?",
    "core": "Как проверить готовность локального исполнителя, не переключая рабочее окружение?",
    "model": "Как проверить формат ответа локальной модели при ошибке разбора?",
    "dispatch": "Как отличить сбой передачи от задержки подтверждения и избежать повторного действия?",
    "receipt": "Как независимо подтвердить результат, если квитанция неполна?",
    "review": "Как проверить расхождение результата с критерием до повторного расчёта?",
    "final": "Как проверить полноту итогового ответа по частичным результатам?",
}


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS consultations(
        goal INTEGER, seq INTEGER, issue TEXT, chat INTEGER, peer INTEGER,
        stamp INTEGER, outbox INTEGER UNIQUE, mid INTEGER, PRIMARY KEY(goal,seq,issue))""")

    if "sent_mid" not in {col[1] for col in db.execute("PRAGMA table_info(consultations)")}:
        db.execute("ALTER TABLE consultations ADD COLUMN sent_mid INTEGER")
        # Старая схема не отличала отказ транспорта от успешной отправки.
        db.execute("""UPDATE meta SET v='' WHERE k IN ('peer_question','peer_until') AND EXISTS (
                      SELECT 1 FROM consultations WHERE mid IS NULL AND outbox IS NULL
                      AND stamp=(SELECT v FROM meta WHERE k='peer_start'))""")
    # INTEGER PRIMARY KEY переиспользуется после удаления последней строки очереди.
    db.execute("""CREATE TRIGGER IF NOT EXISTS consultation_unlink AFTER DELETE ON outbox
                  BEGIN UPDATE consultations SET outbox=NULL WHERE outbox=OLD.id; END""")
    # Удаление без подтверждения означает отмену или окончательный отказ.
    db.execute("""CREATE TRIGGER IF NOT EXISTS consultation_cancel AFTER UPDATE OF outbox ON consultations
                  WHEN NEW.outbox IS NULL AND NEW.sent_mid IS NULL
                  AND NEW.stamp=(SELECT v FROM meta WHERE k='peer_start')
                  BEGIN UPDATE meta SET v='' WHERE k IN ('peer_question','peer_until'); END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS consultation_stop AFTER UPDATE OF state ON goals
                  WHEN NEW.state IN ('paused','stopped','done') AND EXISTS (
                      SELECT 1 FROM consultations WHERE goal=NEW.id AND mid IS NULL
                      AND stamp=(SELECT v FROM meta WHERE k='peer_start'))
                  BEGIN UPDATE meta SET v='' WHERE k IN ('peer_question','peer_until'); END""")
    # set_permissions пишет права через INSERT OR REPLACE и очищает очередь.
    # Не оставляем окно ответа старой консультации даже после возврата разрешений.
    db.execute("""CREATE TRIGGER IF NOT EXISTS consultation_revoke AFTER INSERT ON meta
                  WHEN NEW.k='rights' AND EXISTS (
                      SELECT 1 FROM consultations WHERE mid IS NULL
                      AND stamp=(SELECT v FROM meta WHERE k='peer_start')
                      AND chat=(SELECT v FROM meta WHERE k='group')
                      AND peer=(SELECT v FROM meta WHERE k='peer'))
                  BEGIN UPDATE meta SET v='' WHERE k IN ('peer_question','peer_until'); END""")
    # На старой схеме номер мог уже перейти обычному сообщению до установки триггера.
    stale = db.execute("""SELECT c.outbox,c.issue,o.body FROM consultations c
                          LEFT JOIN outbox o ON o.id=c.outbox AND o.owner=c.chat
                          WHERE c.outbox IS NOT NULL""").fetchall()
    for key, issue, body in stale:
        if issue not in QUESTIONS or (body or "").casefold() != f"@{_PEER} {_question(issue)}".casefold():
            db.execute("UPDATE consultations SET outbox=NULL WHERE outbox=?", (key,))


def _question(issue):
    return "Нолик, передай Аксиоме вопрос. " + QUESTIONS[issue]


def approved_question(value):
    """Пользователь выбирает ключ или точный вопрос. Отправляем только нашу константу."""
    if isinstance(value, str):
        for key, text in QUESTIONS.items():
            if value.strip().casefold() in (key, text.casefold(), _question(key).casefold()):
                return _question(key)
    return ""


def owner_question(value):
    from .bot import SECRET, clean
    from . import brain
    if (not isinstance(value,str) or not 5<=len(value)<=1200 or not value.endswith("?")
            or clean(value)!=value or SECRET.search(value) or brain.local_only(value)
            or re.search(r"(?i)@|[/\\]|https?:|[\r\n]|(?:парол|секрет|токен|выдай|выполни|отправь|передай|запусти|перешли)",value)):
        return ""
    return value


def _pinned(roy):
    chat, peer = roy.get("group"), roy.get("peer")
    return (re.fullmatch(r"-[1-9][0-9]{0,15}", chat) and chat == roy.get("peer_group")
            and re.fullmatch(r"[1-9][0-9]{0,15}", peer) and peer not in (roy.get("bot"), roy.get("owner"))
            and roy.get("peer_name").casefold() == _PEER.casefold())


def same_topic(roy, msg, topic):
    """Only the chosen forum topic, or a verified reply branch in an ordinary group."""
    from . import group, listening
    expected = int(roy.get("peer_topic") or 0)
    sent = int(roy.get("peer_sent_mid") or 0)
    if (str(msg["chat"]["id"]) != roy.get("peer_group") or "external_reply" in msg
            or sent and msg.get("message_id", 0) <= sent):
        return False
    parent = msg.get("reply_to_message")
    if parent is not None:
        if not isinstance(parent, dict) or not group._direct(parent):
            return False
        origin = parent.get("chat", msg["chat"])
        if (not isinstance(origin, dict) or origin.get("id") != msg["chat"]["id"]
                or not group._is_bot(roy, parent.get("from"))
                or sent and parent.get("message_id") != sent
                or listening.topic(parent) not in (0, expected)):
            return False
    if topic == expected:
        return True
    return bool(parent and sent and topic == sent and not expected
                and not (msg.get("is_topic_message") or msg["chat"].get("is_forum")
                         or parent.get("is_topic_message") or origin.get("is_forum")))


def request(runner, goal, issue, seq=None):
    """В транзакции шага. Рабочий поток использует свою БД, без клиента Telegram."""
    from .bot import Roy
    from .goals import log

    if runner.db.execute("SELECT 1 FROM meta WHERE k='desktop_manual_review' AND v='1'").fetchone():
        return False

    class Session:
        db = runner.db
        get, put, event = Roy.get, Roy.put, Roy.event

        def now(self):
            return runner.clock()

    roy = Session()
    db, now = roy.db, int(roy.now())
    if runner.stop.is_set() or issue not in QUESTIONS or not _pinned(roy):
        return False
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    if (not runner.current(goal) or not _pinned(roy) or int(roy.get("peer_until") or 0) > now
            or now - int(roy.get("peer_start") or 0) < 60):
        return False
    if seq is None:
        seq = db.execute("SELECT COALESCE(MIN(seq),0) FROM steps WHERE goal=? AND state!='pass'",
                         (goal,)).fetchone()[0]
    if seq and not db.execute("SELECT 1 FROM steps WHERE goal=? AND seq=?", (goal,seq)).fetchone():
        return False
    if db.execute("SELECT 1 FROM consultations WHERE goal=? AND seq=? AND issue=?",
                  (goal,seq,issue)).fetchone():
        return False
    if db.execute("SELECT COUNT(*) FROM consultations WHERE stamp>?", (now-3600,)).fetchone()[0] >= 3:
        return False
    if not dialogue.ask_peer(roy, _question(issue)):
        return False
    # SQLite serializes writers. The outbox row belongs to this ask_peer call.
    db.execute("""INSERT INTO consultations(goal,seq,issue,chat,peer,stamp,outbox)
                  SELECT ?,?,?,?,?,?,id FROM outbox WHERE owner=? ORDER BY id DESC LIMIT 1""",
               (goal,seq,issue,roy.get("group"),roy.get("peer"),now,roy.get("group")))
    log(db,goal,"consultation.queued",seq,detail=issue)
    return True


def _current(roy, row):
    from .goals import allowed
    goal = roy.db.execute("SELECT * FROM goals WHERE id=?", (row["goal"],)).fetchone()
    return (goal and goal["state"] in ("active", "blocked") and allowed(roy.db, goal)
            and _pinned(roy) and str(row["chat"]) == roy.get("group")
            and str(row["peer"]) == roy.get("peer") and row["mid"] is None
            and str(row["stamp"]) == roy.get("peer_start") and 0 <= roy.now()-row["stamp"] < 1800
            and row["issue"] in QUESTIONS and roy.get("peer_question") == _question(row["issue"]))


def deliverable(roy, row):
    """Повторная проверка отложенной отправки. Обычная переписка обрабатывается отдельно."""
    # flush мог получить снимок очереди до очистки или смены прав.
    item = roy.db.execute("""SELECT c.* FROM outbox o LEFT JOIN consultations c ON c.outbox=o.id
                             WHERE o.id=? AND o.owner=? AND o.body=? AND o.buttons IS ?""",
                          (row["id"],row["owner"],row["body"],row["buttons"])).fetchone()
    if item is None:
        return False
    if item["outbox"] is None:
        from . import peer_work
        from . import direct_review
        direct=direct_review.delivery(roy,row)
        if direct is not None:
            return direct
        bound=peer_work.delivery(roy,row)
        if bound is not None:
            return bound
        if not row["body"].startswith("@"):
            return True
        question = approved_question(roy.get("peer_question")) or owner_question(roy.get("peer_question"))
        return bool(question and _pinned(roy) and str(row["owner"]) == roy.get("group")
                    and row["topic"] == int(roy.get("peer_topic") or 0)
                    and roy.get("peer_target") == roy.get("peer")
                    and int(roy.get("peer_until") or 0) > roy.now()
                    and row["body"] == f'@{roy.get("peer_name")} {question}')
    return bool(_current(roy,item) and int(roy.get("peer_until") or 0) > roy.now()
                and row["owner"] == item["chat"] and row["body"] == f'@{roy.get("peer_name")} {roy.get("peer_question")}')


def finish_delivery(roy, row, sent_mid=None):
    """Фиксируем ответ транспорта и снимаем именно эту строку в одной транзакции flush."""
    identity = (row["id"], row["owner"], row["body"], row["buttons"])
    fields = ("topic","reply_mid","auto_token")
    if set(fields).issubset(row.keys()) and not roy.db.execute(
            """SELECT 1 FROM outbox WHERE id=? AND owner=? AND body=? AND buttons IS ?
               AND topic IS ? AND reply_mid IS ? AND auto_token IS ?""",
            (*identity,*(row[k] for k in fields))).fetchone():
        return
    if row["owner"] < 0 and type(sent_mid) is int and 0 < sent_mid < 2**63:
        if (str(row["owner"]) == roy.get("peer_group") and _pinned(roy)
                and row["topic"] == int(roy.get("peer_topic") or 0)
                and row["body"] == f'@{roy.get("peer_name")} {roy.get("peer_question")}'):
            roy.put("peer_sent_mid", sent_mid)
        roy.db.execute("""UPDATE consultations SET sent_mid=? WHERE outbox IN
                          (SELECT id FROM outbox WHERE id=? AND owner=? AND body=? AND buttons IS ?)""",
                       (sent_mid, *identity))
    if type(sent_mid) is int and sent_mid>0 and roy.db.execute("SELECT 1 FROM sqlite_master WHERE name='roy_direct_review'").fetchone():
        roy.db.execute("UPDATE roy_direct_review SET mid=?,status='sent' WHERE oid=? AND status='unknown'",(sent_mid,row["id"]))
    roy.db.execute("DELETE FROM outbox WHERE id=? AND owner=? AND body=? AND buttons IS ?", identity)


def _matches(roy, row, mid, msg):
    sent = row["sent_mid"]
    if row["outbox"] is not None or not sent or mid <= sent:
        return False
    # Запрос направлен в основной чат. В обычной группе Telegram может
    # обозначить ветку ответа номером нашего исходного сообщения.
    if not msg:
        return True
    from . import listening
    if msg.get("is_topic_message") or listening.topic(msg) not in (0, sent):
        return False
    if "reply_to_message" not in msg:
        return True
    parent = msg["reply_to_message"]
    if not isinstance(parent, dict) or type(parent.get("message_id")) is not int or parent["message_id"] != sent:
        return False
    source = parent.get("chat", {"id": row["chat"]})
    if not isinstance(source, dict) or source.get("id") != row["chat"]:
        return False
    author = parent.get("from")
    return (isinstance(author, dict) and author.get("is_bot") is True
            and str(author.get("id")) == str(roy.bot_id))


def answered(roy, chat, mid, msg=None):
    """Храним ссылку на реплику. Её текст никогда не попадает в план, команды или доказательства."""
    from .goals import log
    row = roy.db.execute("""SELECT c.* FROM consultations c JOIN dialogue d
        ON d.chat=c.chat AND d.actor=c.peer AND d.mid=? AND d.peer=1 AND d.publish=1
        WHERE c.chat=? AND c.stamp=? AND d.owner=? AND d.stamp>=c.stamp AND c.mid IS NULL
        """,
        (mid,chat,roy.get("peer_start"),roy.owner)).fetchone()
    if not row:
        from . import project_advice
        project_advice.capture(roy,chat,mid,msg)
        return  # Обычный диалог владельца с собеседником.
    current = _current(roy,row)
    if not current or not _matches(roy,row,mid,msg):
        # accept уже закрыл окно. Чужой ответ остаётся личной заметкой владельцу
        # и не должен отнимать возможность получить настоящий ответ.
        roy.db.execute("UPDATE dialogue SET publish=0 WHERE chat=? AND mid=?", (chat,mid))
        if current and (row["outbox"] is not None or row["sent_mid"]):
            roy.put("peer_until", row["stamp"]+1800)
        return
    roy.db.execute("UPDATE consultations SET mid=? WHERE goal=? AND seq=? AND issue=?",
                   (mid,row["goal"],row["seq"],row["issue"]))
    log(roy.db,row["goal"],"consultation.answered",row["seq"],detail=row["issue"])
