"""Автоматическая память групп от обновления Telegram до повторного запуска Роя."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from streamxr.roy import dialogue, room_history, rooms
from streamxr.roy.bot import Roy


OWNER, GUEST, BOT = 305, 888, 879
FIRST, SECOND, THIRD = -100555, -100556, -100557


class MemoryPolicyTests(TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "roy.sqlite"
        self.now = 1800000000
        self.api, self.core = Mock(), Mock()
        self.db = None

    def start(self):
        if self.db is not None:
            self.db.close()
        self.bot = Roy(self.path, self.api, self.core, BOT, clock=lambda: self.now)
        self.db = self.bot.db
        self.addCleanup(self.db.close)
        if not self.bot.owner:
            with self.db:
                self.bot.put("owner", OWNER)
                self.bot.put("username", "ExampleRoyBot")

    def tearDown(self):
        self.api.send.assert_not_called()
        self.core.submit.assert_not_called()
        if self.db is not None:
            self.assertIsNone(self.db.execute("SELECT 1 FROM work").fetchone())
            self.assertIsNone(self.db.execute("SELECT 1 FROM goals").fetchone())
            self.assertIsNone(self.db.execute("SELECT 1 FROM dialogue WHERE state='queued'").fetchone())
            self.assertIsNone(self.db.execute("SELECT 1 FROM outbox WHERE owner<0").fetchone())

    def message(self, text, *, chat=FIRST, topic=5, actor=GUEST, mid=20, edit=False):
        msg = {"chat": {"id": chat, "type": "supergroup"}, "message_id": mid,
               "message_thread_id": topic, "is_topic_message": True, "text": text,
               "date": self.now, "from": {"id": actor, "is_bot": False}}
        if edit:
            msg["edit_date"] = self.now
        self.bot.handle({"update_id": self.bot.offset, "edited_message" if edit else "message": msg})

    def button(self, action, actor=OWNER):
        nonce = self.db.execute("SELECT nonce FROM roy_rooms WHERE chat=?", (FIRST,)).fetchone()[0]
        self.bot.handle({"update_id": self.bot.offset, "callback_query": {
            "from": {"id": actor, "is_bot": False}, "data": f"room:{action}:{nonce}",
            "message": {"chat": {"id": actor, "type": "private"}}}})

    def texts(self, chat=FIRST, topic=5):
        row = dict(chat=chat, topic=topic, mid=1000, owner=OWNER, actor=OWNER, body="А дальше?")
        return [r["text"] for r in room_history.context(self.db, row)]

    def test_owner_switch_to_talk_starts_passive_history_without_waking_roy(self):
        self.start()
        self.message("Рой, подключи этот чат", actor=OWNER, mid=10)
        self.assertFalse(room_history.enabled(self.db, FIRST))
        self.button("name")
        self.message("До разрешения", mid=11)
        self.assertFalse(room_history.enabled(self.db, FIRST))
        self.button("talk")
        self.assertTrue(room_history.enabled(self.db, FIRST))
        self.now += 1800
        self.message("Обсуждаем сроки.")
        self.message("Уточним завтра.", actor=OWNER, mid=21)
        self.assertEqual(self.texts(), ["Обсуждаем сроки.", "Уточним завтра."])
        self.button("name")
        self.assertFalse(room_history.enabled(self.db, FIRST))
        self.button("talk")
        self.assertEqual(self.texts(), [])

    def test_first_start_migrates_both_old_talk_rooms_and_skips_name_only(self):
        # Состояние до появления памяти. Нет новых таблиц и отметки о переносе.
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT NOT NULL)")
            db.execute("INSERT INTO meta VALUES('owner',?)", (str(OWNER),))
            rooms._install_rooms(db)
            dialogue.install(db)
            for chat, mode in ((FIRST, "talk"), (SECOND, "talk"), (THIRD, "name")):
                db.execute("INSERT INTO roy_rooms VALUES(?,?,'',?,?,?)",
                           (chat, OWNER, mode, self.now, f"room{abs(chat)}"))
                db.execute("""INSERT INTO dialogue(chat,mid,actor,owner,body,peer,state,stamp,answer,publish,topic)
                    VALUES(?,10,?,?,?,0,'done',?,'Согласовано.',1,5)""",
                    (chat, GUEST, OWNER, "Первый вопрос" if chat == FIRST else "Другой вопрос", self.now))
        for _ in range(2):
            self.start()
            self.assertEqual(self.texts(), ["Первый вопрос", "Согласовано."])
            self.assertEqual(self.texts(SECOND), ["Другой вопрос", "Согласовано."])
            self.assertFalse(room_history.enabled(self.db, THIRD))
            self.assertEqual(self.texts(THIRD), [])

    def test_owner_forget_survives_restart_and_leaves_second_chat_intact(self):
        self.start()
        with self.db:
            for chat in (FIRST, SECOND):
                rooms._switch(self.bot, chat, "talk")
        self.message("Первый чат")
        self.message("Второй чат", chat=SECOND)
        self.button("forget", actor=GUEST)
        self.assertEqual(self.texts(), ["Первый чат"])
        self.button("forget")
        self.start()
        self.assertTrue(rooms.conversation(self.db, FIRST))
        self.assertFalse(room_history.enabled(self.db, FIRST))
        self.message("Память отключена", mid=21)
        self.button("remember")
        self.message("После включения", mid=22)
        self.assertEqual(self.texts(), ["После включения"])
        self.assertEqual(self.texts(SECOND), ["Второй чат"])

    def test_edits_only_change_existing_message_of_same_author_in_same_topic(self):
        self.start()
        with self.db:
            rooms._switch(self.bot, FIRST, "talk")
            rooms._switch(self.bot, SECOND, "talk")
        self.message("Срок в пятницу.", actor=OWNER)
        self.message("В другом чате", chat=SECOND, actor=OWNER)
        self.message("Подмена", edit=True)
        self.message("Другая тема", edit=True, topic=6, actor=OWNER)
        self.assertEqual(self.texts(), ["Срок в пятницу."])
        self.assertEqual(self.texts(topic=6), [])
        self.message("Срок в среду.", edit=True, actor=OWNER)
        self.assertEqual(self.texts(), ["Срок в среду."])
        self.message("Рой, цель: проверить отчёт", edit=True, actor=OWNER)
        self.assertEqual(self.texts(), [])
        self.assertEqual(self.texts(SECOND), ["В другом чате"])
