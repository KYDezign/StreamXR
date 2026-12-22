"""Проверка раздельной доставки с одинаковыми номерами сообщений в разных чатах."""
import time
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import dialogue, rooms, listening, peer_conversation
from tests import test_roy_dialogue as fx

QUESTION="Рой, вопрос по ISA-95. Объясни, чем отличаются уровни 2 и 3? Ответь по пунктам."
DM="Нолик: вопрос по ISA-95. Ответь по пунктам. Что такое B2MML?"
OTHER_ROOM=fx.CHAT - 41


class SameChat(TestCase):
    def setUp(self):
        c=self.c=fx.DialogueTests()
        c.setUp()
        c.now=int(time.time())
        self.addCleanup(c.doCleanups)
        for group in (fx.CHAT, OTHER_ROOM):
            self.addCleanup(listening.forget,c.db,group)
            with c.db:rooms._switch(c.bot,group,"talk")
        c.trust_peer()
        self.generate=self.enterContext(patch.object(peer_conversation,"answer",
                   side_effect=lambda model,text,**options:"Ответ в диалоге" if "B2MML" in text else "Ответ в группе"))
        self.think=self.enterContext(patch("streamxr.roy.planning._dialog",
                            return_value={"subject":"general","answer":"Собственное объяснение"}))
        c.api.send.return_value=900

    def process(self):
        c=self.c
        for _ in range(10):
            if not dialogue.respond(c.db,c.core,c.api):break
        else:self.fail("Очередь не завершилась")
        c.assert_no_tasks()

    def test_isolated_simultaneous_questions_and_same_message_id(self):
        c=self.c
        for n,(chat,actor,text) in enumerate(((fx.PEER,fx.PEER,DM),(fx.CHAT,fx.PEER,QUESTION),
                                             (OTHER_ROOM,fx.OWNER,"Рой, опиши явление?"))):
            c.bot.handle({"update_id":700+n,"message":{
                "chat":{"id":chat,"type":"private" if chat>0 else "supergroup"},
                "from":{"id":actor,"is_bot":actor==fx.PEER},"text":text,"message_id":51,"date":c.now}})
        self.process()
        self.assertEqual(self.generate.call_count,2)
        c.bot.flush()
        self.assertCountEqual([(call.args[0],call.kwargs.get("reply_to"),call.args[1])
            for call in c.api.send.call_args_list],[(fx.PEER,51,"Ответ в диалоге"),
            (fx.CHAT,51,"Ответ в группе"),(OTHER_ROOM,51,"Собственное объяснение")])
        self.assertFalse(c.db.execute("SELECT * FROM outbox").fetchall())

    def test_local_restart_keeps_question_without_duplicate_delivery(self):
        c=self.c
        original=c.send(QUESTION,actor=fx.PEER,bot=True,message_thread_id=8)
        self.generate.side_effect=[OSError("модель перезапускается"), "Ответ сохранён"]
        with patch("time.time",return_value=c.now):
            self.process()
            self.assertFalse(c.db.execute("SELECT 1 FROM outbox").fetchone())
            self.assertEqual(self.generate.call_count,1)
        with patch("time.time",return_value=c.now+4):
            self.process()
        self.assertEqual(self.generate.call_count,2)
        c.bot.flush()
        c.api.send.assert_called_once()
        self.assertEqual(c.api.send.call_args.kwargs["reply_to"],original)
        self.assertEqual(c.api.send.call_args.kwargs["thread_id"],8)

    def test_private_question_answer_is_not_a_reviewer_verdict(self):
        from streamxr.roy import same_chat
        c=self.c
        c.send(DM,actor=fx.PEER,chat=fx.PEER,bot=True)
        self.process()
        self.generate.assert_called_once()
        self.assertNotIn("Ответ в диалоге",same_chat.reviews(c.bot))

    def test_document_or_review_does_not_notify_unrelated_chat(self):
        c=self.c
        c.send("Рой, ревью отчёта. После остановки ещё выдан шаг.",actor=fx.PEER,bot=True)
        c.send("Ревью отчёта. После остановки ещё выдан шаг.",actor=fx.PEER,chat=fx.PEER,bot=True)
        self.process()
        self.generate.assert_not_called()
        c.bot.flush()
        self.assertTrue(all(call.args[0]==fx.CHAT for call in c.api.send.call_args_list))
        c.api.send.reset_mock()
        c.send("/reviews",chat=fx.OWNER)
        c.bot.flush()
        self.assertEqual(c.api.send.call_args.args[0],fx.OWNER)
        self.assertIn("остановки",c.api.send.call_args.args[1])

    def test_inline_mention_and_dedup_are_bound_to_the_actual_thread(self):
        c=self.c
        for n in (3, 5, 5):
            c.send(f"Объясни, @{fx.NAME}, для чего нужен ISA-95?",actor=fx.PEER,bot=True,
                   message_thread_id=n)
        self.process()
        self.assertEqual(self.generate.call_count,2)
        self.assertNotIn("@",self.generate.call_args.args[1])
        c.bot.flush()
        self.assertEqual([x.kwargs["thread_id"] for x in c.api.send.call_args_list],[3,5])

    def test_explicit_recall_prefers_quoted_question_over_newer_one(self):
        c=self.c
        original=c.send(QUESTION,actor=fx.PEER,bot=True,message_thread_id=2)
        c.send("Рой, как работает B2MML?",actor=fx.PEER,bot=True,message_thread_id=2)
        self.process()
        c.bot.flush()
        self.generate.reset_mock()
        c.api.send.reset_mock()
        parent={**fx.reply(fx.PEER),"text":QUESTION,"message_id":original,"message_thread_id":2}
        c.send("Рой ответь!",reply_to_message=parent,message_thread_id=2)
        self.process()
        c.bot.flush()
        self.generate.assert_called_once()
        self.assertIn("ISA-95", self.generate.call_args.args[1])
        self.assertEqual(c.api.send.call_args.kwargs["reply_to"],original)
        self.generate.reset_mock()
        for change in ({"message_id":17},{"chat":{"id":OTHER_ROOM}},{"message_thread_id":18}):
            c.send("Рой ответь!",reply_to_message={**parent,**change},message_thread_id=2)
        self.process()
        self.generate.assert_not_called()

    def test_reply_to_root_has_native_thread_without_crossing_forum_topic(self):
        c=self.c
        original=c.send(QUESTION,actor=fx.PEER,bot=True)
        self.process()
        c.bot.flush()
        self.generate.reset_mock()
        c.api.send.reset_mock()
        parent={**fx.reply(fx.PEER),"text":QUESTION,"message_id":original}
        c.send("Рой ответь!",reply_to_message=parent,message_thread_id=original)
        self.process()
        c.bot.flush()
        self.generate.assert_called_once()
        self.assertEqual(c.api.send.call_args.kwargs["reply_to"],original)
        self.generate.reset_mock()
        c.send("Рой ответь!",reply_to_message=parent,message_thread_id=original,is_topic_message=True)
        self.process()
        self.generate.assert_not_called()

    def test_reply_to_reminder_finds_actual_question_in_same_thread(self):
        c=self.c
        question=c.send(QUESTION,actor=fx.PEER,bot=True,message_thread_id=2)
        self.process()
        c.bot.flush()
        c.api.send.reset_mock()
        c.send("Рой ответь!",reply_to_message={**fx.reply(fx.PEER),"text":"Жду выводы по пунктам.",
               "message_thread_id":2},message_thread_id=2)
        self.process()
        c.bot.flush()
        self.assertEqual(c.api.send.call_args.args,(fx.CHAT,"Ответ в группе"))
        self.assertEqual(c.api.send.call_args.kwargs["reply_to"],question)

    def test_recall_in_thread_cannot_use_dm_or_other_topic(self):
        c=self.c
        mid=c.send(QUESTION,actor=fx.PEER,bot=True,message_thread_id=7)
        c.send(DM,actor=fx.PEER,chat=fx.PEER,bot=True)
        self.process()
        c.bot.flush()
        c.api.send.reset_mock()
        self.generate.reset_mock()
        c.send("Ответь на вопрос Нолика",message_thread_id=8)
        c.send("Ответь на вопрос Нолика",message_thread_id=7)
        self.process()
        c.bot.flush()
        self.generate.assert_called_once()
        self.assertNotIn("B2MML",str(self.generate.call_args))
        self.assertEqual(c.api.send.call_args.args,(fx.CHAT,"Ответ в группе"))
        self.assertEqual(c.api.send.call_args.kwargs["reply_to"],mid)
        self.assertEqual(c.api.send.call_args.kwargs["thread_id"],7)

    def ask_other(self,text=QUESTION,*,actor=None,chat=OTHER_ROOM,**extra):
        sender={"id":fx.PEER,"is_bot":True,"username":"r2d2_v20_BOT"}
        return self.c.send(text,chat=chat,**{"from":{**sender,**(actor or {})}},**extra)

    def test_enabled_groups_share_identity_not_conversations(self):
        c=self.c
        self.generate.side_effect=lambda *a,**kw:"А"*2500
        first=c.send(QUESTION,actor=fx.PEER,bot=True,message_thread_id=8)
        second=self.ask_other(message_thread_id=8)
        self.ask_other(message_thread_id=8)
        third=self.ask_other(message_thread_id=9)
        self.process()
        self.assertEqual(self.generate.call_count,3)
        c.bot.flush()
        self.assertCountEqual([(x.args[0],x.kwargs["thread_id"],x.kwargs["reply_to"],len(x.args[1]))
                               for x in c.api.send.call_args_list],
                              [(fx.CHAT,8,first,2500),(OTHER_ROOM,8,second,2500),(OTHER_ROOM,9,third,2500)])
        self.think.assert_not_called()
        c.core.submit.assert_not_called()

    def test_named_group_uses_mention_or_local_reply_and_rejects_spoofs(self):
        c=self.c
        with c.db:rooms._switch(c.bot,OTHER_ROOM,"name")
        for actor in ({"username":"fake_bot"},{"username":None},{"id":fx.OTHER},{"is_bot":False}):
            self.ask_other(actor=actor)
        c.send(QUESTION,actor=fx.PEER,bot=True,chat=OTHER_ROOM) # missing username
        self.ask_other("Как работает ISA-95?")
        self.ask_other(forward_origin={"type":"user"})
        self.ask_other(external_reply={"chat":{"id":fx.CHAT}})
        self.ask_other(message_thread_id=4,reply_to_message={**fx.reply(),"message_thread_id":5})
        self.ask_other(reply_to_message={**fx.reply(),"chat":{"id":fx.CHAT}})
        self.ask_other(reply_to_message=fx.reply(fx.OTHER))
        self.assertFalse(c.dialogue())
        first=self.ask_other(f"Объясни, @{fx.NAME}, для чего нужен ISA-95?")
        second=self.ask_other("Как различить уровни ISA-95?",message_thread_id=7,
                              reply_to_message={**fx.reply(),"chat":{"id":OTHER_ROOM}})
        self.process()
        c.bot.flush()
        self.assertEqual([(x.args[0],x.kwargs["reply_to"]) for x in c.api.send.call_args_list],
                         [(OTHER_ROOM,first),(OTHER_ROOM,second)])
        self.assertEqual(c.api.send.call_args.kwargs["thread_id"],7)

    def test_recall_in_second_group_never_selects_primary_question(self):
        c=self.c
        c.send(QUESTION,actor=fx.PEER,bot=True,message_thread_id=6)
        original=self.ask_other("Рой, как работает B2MML?",message_thread_id=6)
        self.process()
        c.bot.flush()
        c.api.send.reset_mock()
        self.generate.reset_mock()
        c.send("Ответь Нолику",chat=OTHER_ROOM,message_thread_id=6)
        self.process()
        c.bot.flush()
        self.generate.assert_called_once()
        self.assertIn("B2MML",self.generate.call_args.args[1])
        self.assertEqual(c.api.send.call_args.args[0],OTHER_ROOM)
        self.assertEqual(c.api.send.call_args.kwargs["reply_to"],original)
        self.generate.reset_mock()
        c.send("Ответь Нолику",chat=OTHER_ROOM,message_thread_id=6,
               reply_to_message={**fx.reply(fx.OTHER),"message_id":original,"message_thread_id":6})
        self.process()
        self.generate.assert_not_called()

    def test_forum_topic_header_is_not_a_reply_to_another_bot(self):
        c=self.c
        mid=self.ask_other(message_thread_id=17,is_topic_message=True,
                           reply_to_message={"message_id":17,"chat":{"id":OTHER_ROOM,"is_forum":True},
                                             "forum_topic_created":{"name":"Тема"}})
        self.process()
        c.bot.flush()
        c.api.send.assert_called_once()
        self.assertEqual(c.api.send.call_args.args[0],OTHER_ROOM)
        self.assertEqual(c.api.send.call_args.kwargs["thread_id"],17)
        self.assertEqual(c.api.send.call_args.kwargs["reply_to"],mid)

    def test_closed_rooms_and_revoked_peer_cannot_send(self):
        c=self.c
        self.ask_other(chat=OTHER_ROOM-1)
        for mode in ("pending","owner","denied"):
            with c.db:rooms._switch(c.bot,OTHER_ROOM,mode)
            self.ask_other()
        self.assertFalse(c.dialogue())
        with c.db:rooms._switch(c.bot,OTHER_ROOM,"talk")
        self.ask_other()
        self.process()
        self.assertEqual(c.db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0],1)
        self.ask_other("Рой, что такое B2MML?")
        with c.db:rooms.revoke(c.bot,fx.CHAT)
        self.process()
        c.bot.flush()
        self.generate.assert_called_once()
        c.api.send.assert_not_called()

    def test_no_consultations_reports_or_commands_from_another_group(self):
        c=self.c
        with c.db:c.bot.put("peer_until",c.now+300)
        self.ask_other("Рой, ревью отчёта. После остановки ещё выдан шаг.")
        self.ask_other("Рой, цель: открой проект")
        self.ask_other("Рой, дай статус проекта?")
        self.ask_other("Рой, какой результат?",document={"file_id":"x","file_name":"report.md"})
        self.ask_other("/goal тест",reply_to_message=fx.reply())
        self.assertFalse(c.dialogue())
        self.assertEqual(c.bot.get("peer_until"),str(c.now+300))
        self.assertFalse(c.db.execute("SELECT 1 FROM outbox").fetchone())
        c.assert_no_tasks()
        c.send("Рой, спроси у Нолика receipt",chat=OTHER_ROOM)
        c.bot.flush()
        self.assertEqual([x.args[0] for x in c.api.send.call_args_list],[OTHER_ROOM])

    def test_cancellation_between_generation_and_delivery(self):
        c=self.c
        c.send(DM,actor=fx.PEER,chat=fx.PEER,bot=True)
        self.process()
        self.assertEqual(c.db.execute("SELECT owner FROM outbox").fetchone()[0],fx.PEER)
        with c.db:c.bot.put("peer",fx.OTHER)
        c.bot.flush()
        c.api.send.assert_not_called()
