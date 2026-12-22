from unittest import TestCase
from unittest.mock import patch
import time
from streamxr.roy import chronology,conversation,dialogue,listening,rooms,room_history
from tests import test_roy_dialogue as fx

LIST="1. Прочитать документ.\n2. Сравнить результаты."
DATES="1. 1547 — венчание на царство.\n2. 1560–1563 — опричнина.\n3. 1572 — взятие Казани."


class ReplyThreads(TestCase):
    def setUp(self):
        c=self.c=fx.DialogueTests()
        c.setUp()
        self.addCleanup(c.doCleanups)
        self.addCleanup(listening.forget,c.db,fx.CHAT)
        c.now=int(time.time())
        c.mid=40
        c.core.chat_model.return_value="fixture:1b"
        with c.db:
            rooms._switch(c.bot,fx.CHAT,"talk")
            if not room_history.enabled(c.db,fx.CHAT):
                room_history.enable(c.db,fx.CHAT)
        self.generate=self.enterContext(patch.object(conversation,"generate"))
        self.generate.return_value=({"subject":"general","answer":LIST},"")
        self.root=c.send("Рой, как проверить документ?")
        self.assertTrue(dialogue.respond(c.db,c.core,c.api))
        c.mid+=1
        c.api.send.return_value=c.mid
        c.bot.flush()
        self.parent={"from":{"id":fx.BOT,"is_bot":True},"chat":{"id":fx.CHAT,"type":"supergroup"},
                     "message_id":42,"date":c.now,"text":LIST}

    def query(self,parent=None,**extra):
        c=self.c
        mid=c.send("Тут ошибка во втором пункте",message_thread_id=self.root,
                   reply_to_message=parent or self.parent,**extra)
        return c.db.execute("SELECT * FROM dialogue WHERE mid=?",(mid,)).fetchone()

    def test_exact_parent_and_root_are_available_in_new_thread(self):
        row=self.query()
        self.assertEqual(len(room_history.reply_context(self.c.db,row)),2)
        self.generate.return_value=({"subject":"general","answer":"Сверить по отдельным строкам."},"")
        self.assertTrue(dialogue.respond(self.c.db,self.c.core,self.c.api))
        packet=self.generate.call_args.args[1]
        self.assertEqual(packet["reply_to"],LIST)
        self.assertEqual(packet["context"][-1],{"author":"roy","text":LIST})
        self.assertIn("проверить документ",packet["context"][0]["text"])
        self.assertFalse(room_history.reply_context(self.c.db,dict(row,topic=44)))
        self.assertFalse(room_history.reply_context(self.c.db,dict(row,chat=fx.CHAT-1)))
        room_history.clear(self.c.db,fx.CHAT)
        self.assertFalse(room_history.reply_context(self.c.db,row))
        self.assertFalse(self.c.db.execute("SELECT 1 FROM roy_room_refs").fetchone())

    def test_followup_keeps_the_root_but_does_not_quote_it_again(self):
        c=self.c
        self.query()
        updated="Второй пункт уточнён. Сначала сопоставляем значения датчиков."
        self.generate.return_value=({"subject":"general","answer":updated},"")
        self.assertTrue(dialogue.respond(c.db,c.core,c.api))
        c.mid+=1
        c.api.send.return_value=c.mid
        c.bot.flush()
        child={**self.parent,"message_id":c.mid,"message_thread_id":self.root,"text":updated}
        c.send("Рой, теперь сравни первый пункт",message_thread_id=self.root)
        self.assertTrue(dialogue.respond(c.db,c.core,c.api))
        packet=self.generate.call_args.args[1]
        self.assertNotIn("reply_to",packet)
        self.assertEqual(packet["context"][-1]["text"],updated)
        self.assertIn(LIST,[r["text"] for r in packet["context"]])
        self.query(child)
        self.assertTrue(dialogue.respond(c.db,c.core,c.api))
        self.assertEqual(self.generate.call_args.args[1]["reply_to"],updated)
        forged=self.query({**child,"text":"Другая реплика"})
        self.assertEqual(room_history.reply_context(c.db,forged),[])

    def test_verified_root_with_telegram_thread_metadata(self):
        row=self.query({**self.parent,"message_thread_id":self.root})
        self.assertEqual([x["text"] for x in room_history.reply_context(self.c.db,row)][-1:], [LIST])

    def test_forgery_and_forum_never_link(self):
        for changes in ({"message_id":55},{"text":"Подмена"},{"forward_date":123},
                        {"chat":{"id":fx.CHAT-1}},{"chat":{"id":fx.CHAT,"is_forum":True}}):
            row=self.query({**self.parent,**changes})
            self.assertFalse(room_history.reply_context(self.c.db,row))
        self.assertFalse(room_history.reply_context(self.c.db,self.query(is_topic_message=True)))

    def test_chosen_point_is_checked_without_sending_context(self):
        with patch.object(chronology,"pinned",return_value=[{"text":"Источник"}]) as get:
            excerpt,_=chronology.correction({"question":"Тут ошибка во 2 пункте","reply_to":DATES,
                              "context":[{"author":"roy","text":DATES}]},lambda:True)
            self.assertIn("опричнина",excerpt)
            self.assertNotIn("Казани",excerpt)
            self.assertEqual(get.call_args.args[0],excerpt)

    def test_event_range_comes_from_the_same_noun_and_not_an_adjacent_date(self):
        pages=[{"text":"Другая политика (1610–1613). Период опричнины (1565–1572).","url":"https://example.org/a"}]
        with patch.object(chronology,"pinned",return_value=pages):
            reply,link=chronology.recheck("local",{"question":"Ты ошибся во 2 пункте","reply_to":DATES,
                    "context":[{"author":"roy","text":DATES}]},lambda:True)
        self.assertIn("1565–1572",reply)
        self.assertNotIn("1610",reply)
        self.assertIn("example.org",link)

    def test_ordinary_conversation_does_not_inherit_date_check(self):
        with patch.object(chronology,"pinned") as get:
            self.assertIsNone(chronology.correction({"question":"Ты тут?",
                              "context":[{"author":"roy","text":DATES}]},lambda:True))
            get.assert_not_called()
