from unittest import TestCase
from unittest.mock import patch
import time

from streamxr.roy import dialogue, rooms, listening
from tests import test_roy_dialogue as fixture

CHAT, OTHER, OWNER = fixture.CHAT, fixture.OTHER, fixture.OWNER
SECOND = CHAT-1

class TopicTests(TestCase):
    def setUp(self):
        self.case=fixture.DialogueTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.now=int(time.time())
        self.bot=self.case.bot
        self.db=self.case.db
        self.send=self.case.send
        self.api=self.case.api
        self.core=self.case.core
        self.core.chat_model.return_value="fixture:1b"
        with self.db:
            for chat in [CHAT,SECOND]:
                rooms._switch(self.bot,chat,'talk')
        self.addCleanup(listening.forget,self.db,CHAT)
        self.addCleanup(listening.forget,self.db,SECOND)

    def listen(self,choice):
        with patch("streamxr.roy.attention.decide",return_value=choice) as decide:
            listening.process(self.db,self.core,clock=lambda:self.case.now)
            return decide

    def test_isolated_wake_and_end(self):
        self.send("А как это работает?")
        self.send("Рой",message_thread_id=10)
        self.send("А как это работает?",message_thread_id=11)
        self.send("А как это работает?",chat=SECOND,message_thread_id=10)
        self.listen('reply').assert_not_called()
        self.send("А что посоветуешь?",message_thread_id=10,actor=OTHER)
        self.assertEqual(self.listen('reply').call_count,1)
        self.send("Рой, отбой",message_thread_id=10)
        self.assertFalse(self.db.execute("SELECT 1 FROM dialogue WHERE auto_token<>''").fetchone())
        self.send("Что дальше?",message_thread_id=10)
        self.listen("reply").assert_not_called()
        self.core.submit.assert_not_called()

    def test_message_in_another_topic_is_never_used_for_response(self):
        self.send("Рой, вопрос по турбинам",message_thread_id=7)
        with patch("streamxr.roy.dialogue.planning._dialog",return_value={"subject":"general","answer":"Про турбины"}):
            dialogue.respond(self.db,self.core)
        self.send("Рой",message_thread_id=9)
        mid=self.send("А как это работает?",message_thread_id=9)
        packet=self.listen("reply").call_args.args[1]
        self.assertNotIn("турбин",str(packet))
        with patch("streamxr.roy.dialogue.planning._dialog",return_value={"subject":"general","answer":"Уточни вопрос"}) as ask:
            dialogue.respond(self.db,self.core)
            self.assertNotIn("турбин",str(ask.call_args.args[2]))
        self.api.send.return_value=999
        self.bot.flush()
        self.api.send.assert_called_with(CHAT,"Уточни вопрос",buttons=None,reply_to=mid,thread_id=9)

    def test_deny_during_classification_or_answer(self):
        self.send("Рой")
        self.send("Как это устроено?")
        def revoke(*args):
            with self.db:rooms.revoke(self.bot,CHAT)
            return 'reply'
        with patch("streamxr.roy.attention.decide",side_effect=revoke):
            listening.process(self.db,self.core)
        self.assertFalse(rooms.allowed(self.db,CHAT))
        self.assertFalse(self.db.execute('SELECT 1 FROM dialogue WHERE chat=?',(CHAT,)).fetchone())
        self.send("Рой",chat=SECOND)
        self.send("Как это устроено?",chat=SECOND)
        self.listen("reply")
        def stop(*args):
            with self.db:rooms.revoke(self.bot,SECOND)
            return {"subject":"general","answer":"Ответ"}
        with patch("streamxr.roy.dialogue.planning._dialog",side_effect=stop):
            dialogue.respond(self.db,self.core)
        self.bot.flush()
        self.api.send.assert_not_called()

    def test_muted_nonquestion_and_overdue(self):
        self.send("Рой")
        self.send("Дима, ты где?")
        self.listen("skip").assert_called_once()
        self.assertIsNone(self.db.execute("SELECT * FROM dialogue").fetchone())
        for text in ("пароль=1234", "/stop 2", "цель: проверь отчёт", "Покажи бэклог"):
            self.send(text)
        self.send("Как дела?",bot=True,actor=OTHER)
        self.listen('reply').assert_not_called()
        self.case.now+=601
        self.send("Так что получилось?")
        self.listen('reply').assert_not_called()
        self.core.submit.assert_not_called()

    def test_only_locally_supported_corrections(self):
        self.send("Рой")
        self.send("Мне кажется, площадь большая")
        self.listen("correct")
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM outbox').fetchone()[0],1)
        mid=self.send("2 + 2 = 5")
        self.listen("correct")
        self.send("3 + 3 = 7")
        self.listen("correct")
        self.assertEqual(self.db.execute("SELECT reply_mid FROM outbox WHERE auto_token<>''").fetchall()[0][0],mid)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM outbox WHERE auto_token<>''").fetchone()[0],1)

    def test_name_only_and_stop_before_sending(self):
        self.send("Рой")
        self.send("Что посоветуешь?")
        self.listen("reply")
        with patch("streamxr.roy.dialogue.planning._dialog",return_value={"subject":"general","answer":"Совет"}):
            dialogue.respond(self.db,self.core)
        with self.db:rooms._switch(self.bot,CHAT,'name')
        self.bot.flush()
        self.api.send.assert_not_called()
        self.send("Рой, как ты?")
        self.send("А ещё?")
        self.listen('reply').assert_not_called()
        self.assertEqual(len(self.case.dialogue()),1)
