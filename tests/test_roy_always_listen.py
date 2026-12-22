"""Внимание в разрешённой беседе, без сети, реального профиля и модели."""
import time
import unittest
from unittest.mock import patch

from streamxr.roy import attention, brain, listening, planning, room_history, rooms
from tests import test_roy_dialogue as fx


class AlwaysListening(unittest.TestCase):
    def setUp(self):
        c = self.c = fx.DialogueTests()
        c.setUp()
        self.addCleanup(c.doCleanups)
        self.addCleanup(c.tearDown)
        self.db = c.db
        c.now = int(time.time())
        self.enterContext(patch("time.time", side_effect=lambda: c.now))
        self.enterContext(patch.object(listening, "_live", {}))
        c.core.chat_model.return_value = "fixture:1b"
        self.model = self.enterContext(patch.object(planning, "_dialog", side_effect=self.classify))
        with c.db:
            rooms._switch(c.bot, fx.CHAT, "talk")
            rooms._switch(c.bot, fx.CHAT - 1, "talk")

    def classify(self, model, prompt, packet, schema, budget):
        self.assertIsNone(brain.remote())
        return {"relation": "continuation", "quote": packet["text"][:96]}

    def attend(self):
        return listening.process(self.db, self.c.core, self.c.bot.now)

    def posted(self, topic=0, text="Проверь расход по показаниям счётчика."):
        self.c.mid += 1
        with self.db:
            self.assertTrue(room_history.sent(self.db, fx.CHAT, topic, self.c.mid, text))
        return {"chat": {"id": fx.CHAT, "type": "supergroup"}, "message_id": self.c.mid,
                "date": self.c.now, "from": {"id": fx.BOT, "is_bot": True}, "text": text}

    def pending(self, mid):
        return self.db.execute("SELECT * FROM dialogue WHERE chat=? AND mid=? AND state='queued'",
                               (fx.CHAT, mid)).fetchone()

    def human(self, mid, text, actor=fx.OWNER):
        return {"chat": {"id": fx.CHAT, "type": "supergroup"}, "message_id": mid,
                "date": self.c.now, "from": {"id": actor, "is_bot": False}, "text": text}

    def test_expired_delivery_token_is_not_reused_for_an_actual_follow_up(self):
        self.c.send("Рой")
        old = self.db.execute("SELECT token FROM roy_room_attention WHERE topic=0").fetchone()[0]
        self.posted()
        self.c.now += listening.IDLE + 1
        self.assertFalse(listening.valid(self.db, fx.CHAT, 0, old, self.c.now))
        self.c.send("А как сравнить показания?", chat=fx.CHAT-1)
        self.c.send("А как сравнить показания?", message_thread_id=9, is_topic_message=True)
        self.assertFalse(self.attend())
        mid = self.c.send("А как сравнить показания?", actor=fx.OTHER)
        self.assertTrue(self.attend())
        packet = self.model.call_args.args[2]
        self.assertIn("счётчика", packet["history"][-1]["text"])
        self.assertNotEqual(self.pending(mid)["auto_token"], old)
        self.assertEqual(self.pending(mid)["actor"], fx.OTHER)
        self.assertFalse(self.attend())
        self.c.assert_no_tasks()

    def test_reference_to_earlier_answer_outside_the_recent_window(self):
        self.posted(text="Метка цели измерения.")
        self.posted(topic=7, text="Посторонняя тема.")
        for n in range(18):
            self.c.mid += 1
            with self.db:
                room_history.capture(self.c.bot, self.human(self.c.mid, "Обсуждение " + str(n)))
        self.c.now += listening.IDLE + 1
        self.c.send("В твоём ответе про измерения что значит второй пункт?")
        self.assertTrue(self.attend())
        history = self.model.call_args.args[2]["history"]
        self.assertLessEqual(len(history), 12)
        self.assertIn("Метка цели", str(history))
        self.assertNotIn("Посторонняя", str(history))

    def test_owner_stop_works_even_after_the_session_expired(self):
        self.posted()
        self.c.now += listening.IDLE + 7
        self.c.send("/отбой")
        with patch.object(listening, "_live", {}):
            self.c.send("А как сравнить показания?")
            self.assertFalse(self.attend())
            self.model.assert_not_called()
            self.c.send("Рой")
            self.c.send("А как сравнить показания?")
            self.assertTrue(self.attend())
        self.model.assert_called_once()

    def test_addressed_to_other_people_requires_no_model_or_auto_reply(self):
        self.posted()
        self.c.send("Дима, ты где?")
        self.c.send("Уточни, пожалуйста", actor=fx.OTHER,
                    reply_to_message=fx.reply(fx.OWNER, False), quote={"text": "вопрос"})
        self.c.send("Нолик, ты уже ответил?")
        self.c.send("Ответ пришёл?", actor=fx.PEER, bot=True)
        self.c.send("«Рой, как проверить?»")
        self.c.send("А как сравнить показания?", entities=[{"type":"blockquote","offset":0,"length":25}])
        self.c.send("Спасибо!")
        while self.attend():
            pass
        self.model.assert_not_called()
        self.assertFalse(self.c.dialogue())

    def test_another_person_answers_before_or_during_the_decision(self):
        self.posted()
        for when in ("before", "during", "after"):
            question = "А как сравнить показания " + when + "?"
            mid = self.c.send(question)
            def answered(*args):
                self.c.send("В журнале два замера", actor=fx.OTHER,
                            reply_to_message=self.human(mid, question))
                return "reply"
            with patch.object(attention, "decide", side_effect=answered if when == "during" else None,
                              return_value="reply") as decide:
                if when == "before":
                    answered()
                self.assertTrue(self.attend())
                if when == "before":
                    decide.assert_not_called()
                if when == "after":
                    token = self.pending(mid)["auto_token"]
                    answered()
                    self.assertFalse(listening.valid(self.db, fx.CHAT, 0, token, self.c.now, mid))
                else:
                    self.assertIsNone(self.pending(mid))
        self.model.assert_not_called()

    def test_verified_branch_restores_root_without_crossing_forum_topics(self):
        parent = self.posted()
        branch = parent["message_id"]
        self.c.send("Первый замер", message_thread_id=branch, reply_to_message=parent)
        self.c.now += listening.IDLE + 1
        mid = self.c.send("А чем сверять второй?", message_thread_id=branch)
        self.assertTrue(self.attend())
        self.assertIn("счётчика", str(self.model.call_args.args[2]["history"]))
        self.assertEqual(self.pending(mid)["topic"], branch)
        self.c.send("А как проверить результат?", message_thread_id=branch+1, is_topic_message=True)
        self.assertFalse(self.attend())

    def test_ambient_mention_and_verifiable_mistake_can_start_without_an_active_session(self):
        self.model.side_effect = lambda *a: {"relation": "question", "quote": "Рой"}
        mid = self.c.send("Подскажи, Рой, в чём отличие двух вариантов?")
        if not self.pending(mid):
            self.assertTrue(self.attend())
        self.assertTrue(self.pending(mid))
        self.model.side_effect = lambda *a: {"relation": "mistake", "quote": "7+6"}
        other = self.c.send("7+6=15", chat=fx.CHAT-1)
        self.assertTrue(self.attend())
        correction = self.db.execute("SELECT owner,body FROM outbox WHERE reply_mid=?", (other,)).fetchone()
        self.assertEqual(tuple(correction), (fx.CHAT-1, "7 + 6 = 13."))
