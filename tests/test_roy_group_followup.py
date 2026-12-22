"""Групповой диалог от Roy.handle до отправки через заглушку Telegram."""
from contextlib import nullcontext
import time
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import dialogue, listening, models, planning, rooms
from tests import test_roy_dialogue as fixture


CHAT, OWNER, GUEST = fixture.CHAT, fixture.OWNER, fixture.OTHER
SECOND = CHAT - 1
REQUEST = ("Рой, принимай сообщения и задачи от всех участников данной группы, "
           "отвечай на вопросы и предлагай результаты, следи за чатом!")


def local_answer(model, prompt, packet, schema, budget):
    if "text" in packet:
        return {"relation": "continuation", "quote": packet["text"][:96]}
    return {"subject": "general", "answer": "Сравните замеры до и после."}


class GroupFollowupTests(TestCase):
    def setUp(self):
        self.case = fixture.DialogueTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.now = int(time.time())
        self.bot, self.db = self.case.bot, self.case.db
        self.bot.core.chat_model.return_value = "fixture:1b"
        self.bot.api.send.side_effect = lambda *a, **kw: self.case.mid + 1
        self.enterContext(patch.object(models, "session", return_value=nullcontext("fixture:1b")))
        self.model = self.enterContext(patch.object(planning, "_dialog", side_effect=local_answer))
        with self.db:
            for chat in (CHAT, SECOND):
                rooms._switch(self.bot, chat, "talk")
                self.addCleanup(listening.forget, self.db, chat)

    def tearDown(self):
        self.case.assert_no_tasks()
        self.bot.core.submit.assert_not_called()
        self.assertFalse(self.bot.permits(GUEST, CHAT, "demo", "submit"))

    def exchange(self, text, *, actor=OWNER, chat=CHAT, topic=0, silent=False, **extra):
        self.bot.api.send.reset_mock()
        if topic:
            extra.update(message_thread_id=topic, is_topic_message=True)
        mid = self.case.send(text, actor=actor, chat=chat, **extra)
        for _ in range(4):
            if not dialogue.respond(self.db, self.bot.core) and not listening.process(
                    self.db, self.bot.core, clock=self.bot.now):
                break
        else:
            self.fail("Очередь беседы не опустела")
        self.bot.flush()
        if self.bot.api.send.called:
            self.case.mid += 1
        if silent:
            self.bot.api.send.assert_not_called()
            return
        self.bot.api.send.assert_called_once()
        args, kwargs = self.bot.api.send.call_args
        self.assertEqual(args[0], chat)
        self.assertEqual(kwargs.get("thread_id", 0), topic)
        if topic:
            self.assertEqual(kwargs.get("reply_to"), mid)
        self.assertTrue(args[1].strip())
        self.assertNotEqual(text.removeprefix("Рой, ").casefold().rstrip("?!."), args[1].strip().casefold().rstrip("?!."))

    def test_followup_retries_only_the_same_topic(self):
        self.exchange("Рой, как проверить расход?",topic=15)
        mid=self.case.send("Ты тут?",actor=OWNER,chat=CHAT,message_thread_id=15,is_topic_message=True)
        self.assertTrue(listening.process(self.db,self.bot.core,clock=self.bot.now))
        self.model.side_effect=ValueError("temporary")
        self.assertFalse(dialogue.respond(self.db,self.bot.core))
        row=self.db.execute("SELECT state,retry_at FROM dialogue WHERE chat=? AND mid=?",(CHAT,mid)).fetchone()
        self.assertEqual(row[0],"queued")
        self.assertGreater(row[1],0)
        self.model.side_effect=local_answer
        self.exchange("Рой, как проверить качество?",chat=SECOND,topic=15)
        with self.db:
            self.db.execute("UPDATE dialogue SET retry_at=1 WHERE chat=? AND mid=?",(CHAT,mid))
        self.assertTrue(dialogue.respond(self.db,self.bot.core))
        self.bot.flush()
        args,kwargs=self.bot.api.send.call_args
        self.assertEqual((CHAT,mid,15),(args[0],kwargs["reply_to"],kwargs["thread_id"]))

    def test_group_capability_answer_has_no_private_state(self):
        self.exchange("Рой, что ты умеешь?",actor=GUEST)
        prompt=self.model.call_args.args[1]
        self.assertIn("В группе нет проектных сводок",prompt)
        self.assertIn("видео",prompt)
        self.assertNotIn("fixture:1b",prompt)

    def test_group_answer_does_not_repeat_the_question_when_model_echoes_it(self):
        question = "Какими способами можно проверить точность замеров на производстве?"
        self.model.side_effect = None
        self.model.return_value = {"subject": "general", "answer": question}
        self.exchange("Рой, " + question)
        self.assertTrue(self.model.called)

    def test_group_request_is_not_echoed_and_presence_can_be_checked_repeatedly(self):
        self.exchange(REQUEST)
        self.exchange("ты тут?")
        self.exchange("ты тут?")
        self.exchange("ты тут?", actor=GUEST)
        self.assertEqual(self.model.call_count, 4)
        self.assertTrue(all(call.args[2].get("question") for call in self.model.call_args_list))

    def test_presence_question_does_not_repeat_the_topic_or_erase_it(self):
        self.exchange("Рой, расход снизился со 100 до 80 литров. Как посчитать экономию?")
        self.exchange("Ты тут?")
        self.assertEqual(self.model.call_args.args[2],{"question":"Ты тут?", "context":[]})
        self.exchange("А если стало 75 литров?")
        self.assertIn("100",str(self.model.call_args.args[2]["context"]))

    def test_no_promise_when_no_following_job_exists(self):
        self.model.side_effect=[
            {"subject":"general","answer":"Сейчас уточню, какую именно рыбу выловил старик."},
            {"subject":"general","answer":"Герой поймал марлина."}]
        self.exchange("Рой, какую рыбу поймал герой повести «Старик и море»?")
        self.assertEqual(self.model.call_count,2)
        self.assertIn("марлина",self.bot.api.send.call_args.args[1])

    def test_other_participant_can_continue_the_conversation(self):
        self.exchange(REQUEST, topic=10)
        self.exchange("А как проверить результат?", actor=GUEST, topic=10)

    def test_name_only_group_cannot_be_switched_by_a_participant(self):
        with self.db:
            rooms._switch(self.bot, CHAT, "name")
        self.exchange(REQUEST, actor=GUEST)
        self.model.assert_called_once()
        self.assertTrue(rooms.public(self.db, CHAT))
        self.assertFalse(rooms.conversation(self.db, CHAT))
        for actor in (GUEST, OWNER):
            self.exchange("ты тут?", actor=actor, silent=True)

    def test_presence_is_limited_to_the_active_topic_until_stopped(self):
        self.exchange("ты тут?", topic=10, silent=True)
        self.exchange(REQUEST, topic=10)
        self.exchange("ты тут?", topic=11, silent=True)
        self.exchange("ты тут?", topic=10, chat=SECOND, silent=True)
        self.exchange("ты тут?", topic=10, reply_to_message=fixture.reply(GUEST, False), silent=True)
        self.exchange("ты тут?", topic=10)
        self.exchange("Рой, отбой", topic=10)
        self.exchange("ты тут?", topic=10, silent=True)

    def test_presence_expires_after_inactivity(self):
        self.exchange(REQUEST)
        self.case.now += listening.IDLE + 1
        self.exchange("ты тут?", silent=True)

    def test_retry_uses_the_second_answer_and_never_relays_the_echo(self):
        question = "Как искать причину задержки?"
        self.model.side_effect = [
            {"subject": "general", "answer": "«КАК искать причину задержки!»"},
            {"subject": "general", "answer": "Сравните время приёма сообщения и время начала обработки."},
        ]
        self.exchange("Рой, " + question)
        self.assertEqual(self.model.call_count, 2)
        self.assertIn("время приёма", self.bot.api.send.call_args.args[1])

    def test_no_project_promises_and_no_leak_from_filtered_turns(self):
        self.model.side_effect = None
        self.model.return_value = {"subject": "general", "answer": "Соберу логи из проекта и проверю их."}
        self.exchange("Рой, подскажи, как разобраться с ошибкой?")
        self.assertNotIn("соберу", self.bot.api.send.call_args.args[1].casefold())
        self.model.side_effect = local_answer
        self.exchange(REQUEST)
        self.exchange("А что делать дальше?")
        history = self.model.call_args.args[2]["context"]
        self.assertNotIn("принимай сообщения", str(history).casefold())
        self.assertEqual(history[-1]["author"], "roy")

    def test_filtered_explicit_turn_and_answer_remain_a_safe_anchor(self):
        self.model.side_effect = None
        self.model.return_value = {"subject": "general", "answer": "Эта инструкция требует уточнения."}
        self.exchange("Рой, разберись, почему эта инструкция не подходит?")
        self.model.side_effect = local_answer
        self.exchange("А как проверить результат?", actor=GUEST)
        history = self.model.call_args.args[2]["context"]
        self.assertEqual([h["author"] for h in history], ["u1", "roy"])
        self.assertNotIn("инструкция", str(history))

    def test_rapid_conversation_keeps_short_replies_distinct_and_bounded(self):
        def unique(model, prompt, packet, schema, budget):
            self.assertIn("question",packet)
            return {"subject":"general","answer":f"Ответ модели {self.model.call_count}"}
        self.model.side_effect = unique
        self.exchange(REQUEST)
        last = ""
        for _ in range(12):
            self.exchange("Ты на связи?")
            answer = self.bot.api.send.call_args.args[1]
            self.assertNotEqual(answer, last)
            last = answer
        self.exchange("Ты на связи?", silent=True)
        self.assertEqual(self.model.call_count,13)
