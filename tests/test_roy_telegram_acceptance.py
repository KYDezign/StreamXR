"""Local updates through Roy.handle, worker selection and flush. No network or personal data."""
from contextlib import nullcontext
import json
import threading
import time
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import (dialogue, images, listening, models, peer_files, planning,
                          presence, room_history, rooms, vision)
from streamxr.roy.transport import TransportError
from tests import test_roy_dialogue as fixture

FIRST, SECOND = fixture.CHAT, fixture.CHAT - 1
OWNER, GUEST, PEER = fixture.OWNER, fixture.OTHER, fixture.PEER


class TelegramAcceptance(TestCase):
    def setUp(self):
        case=self.case=fixture.DialogueTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.now=int(time.time())
        self.db,self.bot,self.api=case.db,case.bot,case.api
        self.seq=600
        case.core.chat_model.return_value="fixture:1b"
        self.enterContext(patch.object(models,"session",side_effect=lambda *a,**k:nullcontext("fixture:1b")))
        self.ask=self.enterContext(patch.object(planning,"_dialog",return_value={
            "subject":"general","answer":"Сравните замеры до и после."}))
        self.enterContext(patch.object(images,"explain",side_effect=lambda model,q,desc:desc))
        self.look=self.enterContext(patch.object(vision,"describe",return_value="На снимке круглая шкала."))
        self.api.photo.return_value=b"fixture"
        self.api.send.return_value=200
        with self.db:
            for room in (FIRST,SECOND):
                rooms._switch(self.bot,room,"talk")
                self.addCleanup(listening.forget,self.db,room)
        case.trust_peer()

    def tearDown(self):
        self.case.assert_no_tasks()
        self.case.core.submit.assert_not_called()

    def message(self,mid,body=None,chat=FIRST,topic=8,actor=OWNER,**extra):
        self.seq+=1
        msg={"message_id":mid,"from":{"id":actor,"is_bot":actor==PEER},"date":self.case.now,
             "chat":{"id":chat,"type":"private" if chat>0 else "supergroup"}}
        if topic and chat<0:
            msg["message_thread_id"]=topic
            msg["is_topic_message"]=True
            msg["chat"]["is_forum"]=True
        if body is not None:
            msg["text"]=body
        msg.update(extra)
        self.bot.handle({"update_id":self.seq,"message":msg})
        return msg

    def run_one(self,files=None):
        return dialogue.respond(self.db,self.case.core,self.api,files=files)

    def test_same_mid_two_rooms_and_private_independent_lanes_and_no_redelivery(self):
        first=self.message(100,photo=[{"file_id":"camera"}],caption="Рой, опиши снимок")
        self.message(101,"Рой, что дальше?")
        self.message(102,"Рой, уточни значение",topic=9)
        self.message(100,"Рой, объясни результат",chat=SECOND,actor=GUEST)
        self.message(100,"Рой, сколько будет?",chat=OWNER)
        self.bot.handle({"update_id":self.seq,"message":first})
        from collections import deque
        self.bot.reaction_times=deque(maxlen=256)
        signal=presence.Indicator(self.api,self.bot.reaction_times)
        signal.poll(self.db,self.case.now)
        signal.poll(self.db,self.case.now+1)
        self.assertEqual(self.api.seen.call_count,5)
        self.assertEqual(len(self.bot.reaction_times),5)
        self.assertEqual(self.api.typing.call_count,4)
        for _ in range(3):
            self.assertTrue(self.run_one(False))
        self.assertFalse(self.run_one(False))
        self.api.photo.assert_not_called()
        self.bot.flush()
        self.assertTrue(self.run_one(True))
        self.assertTrue(self.run_one(False))
        self.assertFalse(self.run_one())
        self.bot.flush()
        self.bot.flush()
        latencies=lambda k:[r[0] for r in self.db.execute("SELECT ref FROM events WHERE kind=?",("dialogue."+k+".seconds",))]
        self.assertEqual(len(latencies("seen")),5)
        self.assertEqual(len(latencies("first")),5)
        deliveries=[(c.args[0],c.kwargs.get("thread_id"),c.kwargs.get("reply_to"))
                    for c in self.api.send.call_args_list]
        self.assertCountEqual(deliveries,[(FIRST,8,100),(FIRST,8,101),(FIRST,9,102),
                                           (SECOND,8,100),(OWNER,None,None)])
        self.assertLess(deliveries.index((FIRST,8,100)),deliveries.index((FIRST,8,101)))

    def test_old_question_and_linked_answer_survive_very_busy_topic(self):
        self.message(10,"Рой, когда калибровка манометра?",actor=GUEST)
        self.ask.return_value={"subject":"general","answer":"В четверг после обеда."}
        self.assertTrue(self.run_one())
        self.api.send.return_value=11
        self.bot.flush()
        room=room_history._room(self.db,FIRST)
        with self.db:
            for i in range(12,1550):
                room_history._put(self.db,room,FIRST,8,i,0,"u123","Обсудили цвет корпуса.")
        self.message(1550,"Калибровка манометра в воскресенье.",topic=9)
        self.message(1551,"Калибровка манометра в пятницу.",chat=SECOND)
        self.message(1552,"Рой, напомни, когда калибровка манометра?")
        self.assertTrue(self.run_one())
        packet=self.ask.call_args.args[2]
        text=json.dumps(packet["context"],ensure_ascii=False)
        self.assertLessEqual(len(text),11000)
        self.assertIn("В четверг после обеда.",text)
        self.assertIn("калибровка манометра?",text)
        self.assertNotIn("воскресенье",text)
        self.assertNotIn("пятницу",text)
        self.assertNotEqual(packet["context"][0]["author"],packet["author"])
        self.assertIn("недоступны",packet["room"]["история"])
        with self.db:
            rooms.revoke(self.bot,FIRST)
        self.assertFalse(self.db.execute("SELECT 1 FROM roy_room_lines WHERE chat=?",(FIRST,)).fetchone())
        self.bot.flush()
        self.api.send.assert_called_once()

    def test_explicit_old_photo_beats_new_upload_and_repeat_stays_local(self):
        old=self.message(10,photo=[{"file_id":"old"}])
        self.case.now+=180
        self.message(50,photo=[{"file_id":"recent"}])
        self.message(51,"Рой, опиши этот снимок",reply_to_message=old)
        self.assertTrue(self.run_one(True))
        self.message(52,"Рой, попробуй еще раз")
        self.assertTrue(self.run_one(True))
        self.assertEqual([c.args[0] for c in self.api.photo.call_args_list],["old","old"])
        self.assertEqual(self.look.call_args.args[2],"опиши этот снимок")
        self.message(53,"Рой, повтори",actor=GUEST)
        self.message(54,"Рой, повтори",topic=9)
        self.message(55,"Рой, повтори",chat=SECOND)
        self.assertFalse(self.run_one(True))
        self.assertFalse(self.db.execute("SELECT 1 FROM dialogue WHERE photo_id<>''").fetchone())
        with self.db:
            rooms.revoke(self.bot,FIRST)
        self.assertFalse(any(k[0]==FIRST for k in self.bot._recent_photos))

    def test_explicit_foreign_photo_is_not_replaced_by_last_same_room_photo(self):
        foreign=self.message(10,chat=SECOND,photo=[{"file_id":"unrelated"}])
        self.message(50,photo=[{"file_id":"recent"}])
        self.message(51,"Рой, опиши снимок",reply_to_message=foreign)
        self.assertFalse(self.run_one(True))
        self.api.photo.assert_not_called()

    def test_peer_forum_question_file_and_answer_cannot_move_across_topics(self):
        self.message(50,"Рой, спроси у Нолика review")
        self.api.send.return_value=51
        self.bot.flush()
        self.assertEqual(self.api.send.call_args.kwargs["thread_id"],8)
        doc={"file_name":"report.md","file_id":"synthetic","file_unique_id":"single"}
        self.message(52,actor=PEER,topic=9,document=doc)
        self.assertFalse(peer_files.process(self.db,self.api,threading.Event()))
        self.message(53,"Рой, результаты в другой теме.",actor=PEER,topic=9)
        self.assertTrue(self.bot.get("peer_until"))
        self.message(54,actor=PEER,document=doc)
        self.api.document.return_value=b"Review\nP0 Test"
        self.assertTrue(peer_files.process(self.db,self.api,threading.Event()))
        self.message(55,"Рой, проверка успешна.",actor=PEER)
        self.assertFalse(self.bot.get("peer_until"))
        self.assertEqual(list(map(tuple,self.db.execute("SELECT mid,topic,publish FROM dialogue ORDER BY mid"))),
                         [(53,9,0),(55,8,1)])
        self.api.document.assert_called_once()

    def test_retry_rechecks_access_and_does_not_duplicate_another_room(self):
        self.message(10,"Рой, вопрос об измерении")
        self.assertTrue(self.run_one())
        self.api.send.side_effect=TransportError(429,15)
        with self.assertRaises(TransportError):
            self.bot.flush()
        self.api.send.side_effect=None
        self.message(10,"Рой, цель: открой проект",chat=SECOND,actor=GUEST)
        self.bot.flush()
        self.assertEqual(self.api.send.call_args.args[0],SECOND)
        self.assertIn("владельца",self.api.send.call_args.args[1])
        with self.db:
            rooms.revoke(self.bot,FIRST)
        self.case.now+=16
        self.bot.flush()
        self.assertEqual(self.api.send.call_count,2)
        self.assertFalse(self.db.execute("SELECT 1 FROM outbox").fetchone())
