"""Локальная временная БД. Все ответы Telegram имитированы."""
import sqlite3
import time
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import delivery_receipts as receipts
from streamxr.roy import dialogue, listening, peer_conversation, peer_review, room_history, rooms
from streamxr.roy.transport import TransportError
from tests import test_roy_dialogue as fx

CHAT = fx.CHAT
SECOND = CHAT - 1
QUESTION = "Рой, как проверить документ?"
ANSWER = "Методика измерения зависит от оборудования."


class DeliveryReceipts(TestCase):
    def setUp(self):
        c = self.c = fx.DialogueTests()
        c.setUp()
        self.addCleanup(c.doCleanups)
        c.now = int(time.time())
        self.db = c.db
        self.bot = c.bot
        for chat in (CHAT, SECOND):
            self.addCleanup(listening.forget, c.db, chat)
            with self.db:
                rooms._switch(self.bot, chat, "talk")
        c.trust_peer()

    def answer(self, mid=89, *, chat=CHAT, topic=5, answer=ANSWER, target=0):
        with self.db:
            self.db.execute("""INSERT INTO dialogue
                (owner,chat,topic,mid,actor,peer,state,body,answer,stamp,publish,quote_kind,target_mid)
                VALUES(?,?,?,?,?,0,'done',?,?,?,1,?,?)""",
                (fx.OWNER, chat, topic, mid, fx.OWNER, QUESTION, answer, self.c.now,
                 "peer_return" if target else "", target))

    def queue(self, body=ANSWER, *, chat=CHAT, topic=5, parent=89):
        with self.db:
            dialogue.send(self.db, chat, body, thread=topic, mid=parent)

    def flush(self, value):
        self.c.api.send.return_value = value
        self.bot.flush()

    def lookup(self):
        return receipts.delivered(self.db, CHAT, 5, 89)

    def test_completion_reaction_only_after_confirmed_answer(self):
        from unittest.mock import Mock
        from streamxr.roy.transport import TransportError
        marker = self.c.api.answered = Mock(side_effect=TransportError(403))
        self.answer()
        self.queue("Получил вопрос.")
        self.flush(90)
        marker.assert_not_called()
        self.queue()
        self.flush(96)
        self.bot.flush()
        marker.assert_called_once_with(CHAT,89)
        self.assertEqual(self.lookup()["message_id"],96)
        self.assertEqual(self.c.api.send.call_count,2)

    def test_guest_model_failure_sends_one_notice_without_completing_the_question(self):
        from contextlib import nullcontext
        from streamxr.roy import models
        c = self.c
        mid = c.send(QUESTION, actor=fx.OTHER, message_thread_id=5)
        with patch.object(models, "session", return_value=nullcontext("fixture:1b")), \
                patch.object(dialogue.conversation, "generate", side_effect=ValueError) as generate, \
                patch.object(listening, "answered") as remember, patch("time.time", new=lambda:c.now):
            self.assertFalse(dialogue.respond(self.db, c.core, c.api))
            self.bot.flush()
            c.api.send.assert_not_called()
            c.now += 5
            self.assertTrue(dialogue.respond(self.db, c.core, c.api))
            self.assertFalse(dialogue.respond(self.db, c.core, c.api))
            self.assertEqual(generate.call_count, 2)
            remember.assert_not_called()
        self.flush(mid + 1)
        self.bot.flush()
        c.api.send.assert_called_once()
        self.assertEqual(c.api.send.call_args.args[0], CHAT)
        self.assertIn("Не удалось получить ответ", c.api.send.call_args.args[1])
        self.assertEqual(c.api.send.call_args.kwargs["reply_to"], mid)
        self.assertEqual(c.api.send.call_args.kwargs["thread_id"], 5)
        c.api.answered.assert_not_called()
        self.assertIsNone(receipts.delivered(self.db, CHAT, 5, mid))
        rows = self.db.execute("""SELECT status,message_id,answer_mid FROM roy_delivery_receipts
                               WHERE chat=? AND topic=5 AND parent=?""", (CHAT,mid)).fetchall()
        self.assertEqual(list(map(tuple,rows)), [("sent",mid+1,None)])
        self.assertFalse(self.db.execute("SELECT 1 FROM outbox").fetchone())
        self.assertFalse(self.db.execute("SELECT 1 FROM events WHERE kind='dialogue.answered'").fetchone())

    def test_sent_receipt_survives_history_disabled_and_dialogue_expiry(self):
        with self.db:
            room_history.clear(self.db, CHAT)
        self.answer()
        self.queue()
        self.assertIsNone(self.lookup())
        self.flush(96)
        self.c.api.send.assert_called_once_with(CHAT, ANSWER, buttons=None, thread_id=5, reply_to=89)
        with self.db:
            self.db.execute("DELETE FROM dialogue")
        expected = dict(status="sent", parent=89, message_id=96, sent_at=self.c.now)
        self.assertEqual(receipts.latest(self.db), expected)
        self.assertEqual(self.lookup(), dict(expected, owner=fx.OWNER, chat=CHAT, topic=5, source="telegram"))
        for args in ((SECOND,5,89), (CHAT,0,89), (CHAT,5,90), (CHAT,5,True), (CHAT,True,89)):
            self.assertIsNone(receipts.delivered(self.db, *args))
        values = tuple(self.db.execute("SELECT * FROM roy_delivery_receipts").fetchone())
        for sensitive in (ANSWER, QUESTION, self.db.execute("SELECT nonce FROM roy_rooms WHERE chat=?", (CHAT,)).fetchone()[0]):
            self.assertNotIn(sensitive, repr(values))
        with self.db:
            self.bot.put("owner", fx.OTHER)
        self.assertIsNone(receipts.latest(self.db))
        self.assertIsNone(self.lookup())
        with self.db:
            self.bot.put("owner", fx.OWNER)
            rooms._switch(self.bot, CHAT, "name")
        self.assertIsNone(receipts.latest(self.db))
        self.assertIsNone(self.lookup())

    def test_history_only_matches_actual_answer_to_89_not_ack_90(self):
        with self.db:
            self.db.execute("DROP TABLE roy_delivery_receipts")
            self.assertTrue(room_history.capture(self.bot, {
                "chat": {"id":CHAT, "type":"supergroup"}, "message_id":89,
                "from":{"id":fx.OWNER, "is_bot":False}, "date":self.c.now,
                "message_thread_id":5, "text":QUESTION}))
            self.assertTrue(room_history.sent(self.db, CHAT, 5, 90, peer_review.receipt(QUESTION), reply_mid=89))
        self.answer()
        self.assertIsNone(self.lookup())
        with self.db:
            self.assertTrue(room_history.sent(self.db, CHAT, 5, 96, ANSWER, reply_mid=89))
        path = Path(self.db.execute("PRAGMA database_list").fetchone()[2])
        db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        self.addCleanup(db.close)
        self.assertEqual(receipts.delivered(db, CHAT, 5, 89), dict(status="sent", parent=89, message_id=96, owner=fx.OWNER,
                         chat=CHAT, topic=5, sent_at=None, source="room_history"))
        self.assertIsNone(receipts.latest(db))
        self.assertIsNone(receipts.delivered(db, CHAT, 5, 90))

    def test_private_question_and_group_separate_same_parent(self):
        c = self.c
        with patch.object(peer_conversation, "answer", return_value=ANSWER):
            for n, chat in enumerate((fx.PEER, CHAT)):
                c.bot.handle({"update_id":800+n, "message":{
                    "chat":{"id":chat, "type":"private" if chat>0 else "supergroup"},
                    "from":{"id":fx.PEER, "is_bot":True}, "text":QUESTION,
                    "message_id":89, "date":c.now}})
                self.assertTrue(dialogue.respond(self.db, c.core, c.api))
                self.flush(96+n)
        for n, chat in enumerate((fx.PEER, CHAT)):
            self.assertEqual(receipts.delivered(self.db, chat, 0, 89)["message_id"], 96+n)
        with self.db:
            self.bot.put("peer", fx.OTHER)
        self.assertIsNone(receipts.delivered(self.db, fx.PEER, 0, 89))

    def test_ack_and_private_notification_are_sends_not_answers(self):
        self.answer()
        self.queue(peer_review.receipt(QUESTION))
        self.flush(90)
        self.assertIsNone(self.lookup())
        self.queue(chat=fx.OWNER)
        self.flush(91)
        self.assertIsNone(receipts.delivered(self.db, fx.OWNER, 0, 89))
        self.assertEqual(receipts.latest(self.db), dict(status="sent", message_id=91,
                                                        sent_at=self.c.now, parent=0))
        self.assertIsNone(self.lookup())

    def test_room_rebound_during_send_never_inherits_a_receipt_or_reply(self):
        self.answer()
        self.queue()
        def rebind(*args, **kwargs):
            with self.db:
                rooms._switch(self.bot, CHAT, "talk")
            return 96
        self.c.api.send.side_effect = rebind
        self.bot.flush()
        self.assertIsNone(receipts.latest(self.db))
        self.assertIsNone(self.lookup())
        self.assertIsNone(self.db.execute("SELECT 1 FROM roy_room_lines WHERE mid=96").fetchone())
        self.assertEqual(self.db.execute("SELECT message_id FROM roy_delivery_receipts").fetchone()[0], 96)

    def test_reminder_points_to_original_question_not_the_reminder(self):
        self.answer(answer=peer_conversation._MISSING)
        self.queue(peer_conversation._MISSING)
        self.flush(90)
        self.assertIsNone(self.lookup())
        self.answer(mid=95, target=89)
        self.queue()
        self.flush(96)
        self.assertEqual(self.lookup()["message_id"], 96)
        self.assertIsNone(receipts.delivered(self.db, CHAT, 5, 95))

    def test_error_and_ambiguous_attempts_are_never_delivery(self):
        self.answer()
        self.queue()
        for code, status in ((408, "unknown"), (0, "unknown"), (502, "unknown"),
                             (429, "failed"), (403, "failed")):
            self.c.api.send.side_effect = TransportError(code)
            if code == 403:
                self.bot.flush()
            else:
                with self.assertRaises(TransportError):
                    self.bot.flush()
            self.c.now += 20
            self.assertIsNone(self.lookup())
            self.assertIsNone(receipts.latest(self.db))
            result = self.db.execute("""SELECT status,error_code,message_id FROM roy_delivery_receipts
                                        ORDER BY id DESC LIMIT 1""").fetchone()
            self.assertEqual(tuple(result), (status, code, None))
        self.c.api.send.side_effect = None
        self.queue()
        self.flush(96)
        self.assertEqual(self.lookup()["message_id"], 96)

    def test_invalid_message_id_never_creates_proof(self):
        self.answer()
        for value in (0, -3, True, 89, "96", None, 2**31):
            self.queue()
            self.flush(value)
            self.assertIsNone(self.lookup())
            self.assertIsNone(receipts.latest(self.db))
        self.assertEqual(self.db.execute("""SELECT count(*) FROM roy_delivery_receipts
                                          WHERE status='unknown' AND message_id IS NULL""").fetchone()[0], 7)

    def test_empty_legacy_database_remains_unmodified(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("PRAGMA query_only=ON")
        self.assertIsNone(receipts.latest(db))
        self.assertIsNone(receipts.delivered(db, CHAT, 5, 89))
