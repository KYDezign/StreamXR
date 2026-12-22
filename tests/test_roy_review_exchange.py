"""Transmission from Roy to one pre-approved group. Fake Telegram endpoints only."""
from hashlib import sha256
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from streamxr.roy import review_exchange as exchange, rooms, same_chat, transport
from streamxr.roy.bot import Roy

OWNER, PEER, BOT, GROUP = 100, 200, 300, -400
TITLE = "Review team"


class Exchange(unittest.TestCase):
    def setUp(self):
        self.now = 1800000000
        self.enterContext(patch.object(exchange.time, "time", side_effect=lambda: self.now))
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(exchange, "FOLDER", folder))
        self.api = Mock()
        self.group = dict(type="group", id=GROUP, title=TITLE)
        self.user = dict(id=PEER, username="R2D2_V20_bot", is_bot=True)
        self.api._call.side_effect = lambda method, _: (
            {"status":"administrator", "user":self.user} if method=="getChatMember" else self.group)
        self.api.send_review_document.return_value = 90
        self.stop = threading.Event()
        self.roy = Roy(folder / "test.db", self.api, Mock(), BOT, clock=lambda:self.now)
        self.db = self.roy.db
        self.addCleanup(self.db.close)
        with self.db:
            for k, v in dict(owner=OWNER, username="ExampleRoyBot", group=GROUP, group_since=self.now-100,
                             peer=PEER, peer_group=GROUP, peer_name=self.user["username"]).items():
                self.roy.put(k, v)
            rooms.install(self.db)
            rooms._switch(self.roy, GROUP, "talk")
            self.db.execute("""INSERT INTO dialogue(chat,mid,actor,owner,peer,stamp,state,body)
                               VALUES(?,51,?,?,1,?,'done','review')""", (GROUP, PEER, OWNER, self.now))
        self.archive = folder / "Roy-0.55.6-abcdeff.zip"
        data = b"PK\x03\x04example"
        self.archive.write_bytes(data)
        self.digest = sha256(data).hexdigest()

    def queue(self):
        exchange.enqueue(self.db, self.archive.name, self.digest, TITLE, 51)

    def send(self):
        self.assertTrue(exchange.process(self.db,self.api,self.stop))
        self.assertFalse(exchange.process(self.db,self.api,self.stop))
        return self.db.execute("SELECT state FROM roy_review_delivery").fetchone()[0]

    def test_sent_once_and_linked_to_exact_message(self):
        self.queue()
        self.assertEqual(self.send(),"sent")
        self.api.send_review_document.assert_called_once()
        args, kwargs = self.api.send_review_document.call_args
        self.assertEqual(args[:3], (GROUP, self.archive.name, self.archive.read_bytes()))
        self.assertIn(self.digest,args[3])
        self.assertTrue(args[3].startswith("@R2D2_V20_bot "))
        self.assertEqual(kwargs, {"reply_to":51})
        self.assertIn("ожидаю ответа", same_chat.reviews(self.roy))
        with self.assertRaises(ValueError):
            self.queue()
        for seq, origin in ((91, 77), (92, 90)):
            self.roy.handle({"update_id":seq,"message":{"message_id":seq, "date":self.now,
                "chat":self.group, "from":self.user, "text":"Рой, получил, сверяю "+str(seq),
                "reply_to_message":{"message_id":origin, "from":{"id":BOT,"is_bot":True}}}})
            status=same_chat.reviews(self.roy)
            self.assertIn("ожидаю ответа" if origin==77 else "получен ответ",status)
        self.assertFalse(self.db.execute("SELECT 1 FROM goals").fetchone())

    def _reply(self, **fields):
        parent={"message_id":90,"from":{"id":BOT,"is_bot":True},"chat":self.group,
                "document":{"file_name":self.archive.name},"caption":self.api.send_review_document.call_args.args[3]}
        msg={"message_id":96,"date":self.now,"from":self.user,"chat":self.group,
             "reply_to_message":parent,**fields}
        self.roy.handle({"update_id":msg["message_id"],"message":msg})

    def _report(self):
        return (f"Подтверждаю архив {self.archive.name}. SHA-256 совпал ({self.digest}), "
                f"код ROY-{self.digest[:12]}, 22 теста падали. Замечания (/stop, таймаут) проверены.")

    def test_digest_reply_not_dropped_as_a_secret(self):
        from streamxr.roy import room_history
        self.queue()
        self.send()
        self._reply(text=self._report(),message_thread_id=51)
        self.assertIn("получен ответ",same_chat.reviews(self.roy))
        data=self.db.execute("SELECT body,peer,state FROM dialogue WHERE mid=96").fetchone()
        self.assertEqual(tuple(data)[1:],(1,"queued"))
        self.assertIn("22 теста",data[0])
        self.assertNotIn(self.digest,data[0])
        row=dict(mid=96,owner=OWNER,chat=GROUP,topic=51)
        self.assertEqual(room_history.recipient(self.db,row),"roy")
        history=room_history.context(self.db,dict(row,topic=0,mid=101,body="Какие замечания?"))
        self.assertTrue(any("22 теста" in entry["text"] and entry.get("peer") for entry in history))
        self.assertFalse(self.db.execute("SELECT 1 FROM goals").fetchone())

    def test_owner_can_discuss_the_verified_reply_in_the_same_chat(self):
        self.queue()
        self.send()
        self._reply(text=self._report())
        parent={"chat":self.group,"from":self.user,"message_id":96,"text":self._report()}
        self._reply(message_id=98,text="Рой, как это проверить?",reply_to_message=parent,
                    **{"from":{"id":OWNER,"is_bot":False}})
        row=self.db.execute("SELECT body,quote_kind FROM dialogue WHERE mid=98").fetchone()
        self.assertIn("22 теста",row[0])
        self.assertNotIn(self.digest,row[0])
        self.assertEqual(row[1],"Нолик")
        self.assertFalse(self.db.execute("SELECT 1 FROM goals").fetchone())

    def test_caption_acknowledged_even_for_unsupported_document(self):
        self.queue()
        self.send()
        self._reply(caption=self._report(),document={"file_name":"report.exe","file_id":"ignored"})
        self.assertIn("получен ответ",same_chat.reviews(self.roy))
        self.assertFalse(self.db.execute("SELECT 1 FROM peer_files").fetchone())
        stored=self.db.execute("SELECT body FROM roy_room_lines WHERE mid=96").fetchone()
        self.assertIn("22 теста",stored[0])

    def test_foreign_digest_and_secret_still_redacted(self):
        self.queue()
        self.send()
        self._reply(text=self._report()+" ключ " + "c"*64)
        self.assertFalse(self.db.execute("SELECT 1 FROM dialogue WHERE mid=96").fetchone())
        self.assertFalse(self.db.execute("SELECT 1 FROM roy_room_lines WHERE mid=96").fetchone())
        self.assertIn("получен ответ",same_chat.reviews(self.roy))

    def test_code_only_and_mismatched_sender_thread(self):
        self.queue()
        self.send()
        key="ROY-"+self.digest[:12]
        for i,extra in enumerate(({"message_thread_id":89},{"from":{"id":PEER+1,"is_bot":True}},
                {"from":{"id":PEER,"is_bot":False}},{"forward_date":self.now},
                {"is_topic_message":True,"message_thread_id":90},{"has_protected_content":True},
                {"reply_to_message":{"message_id":90,"from":{"id":BOT,"is_bot":True},"chat":{"id":GROUP-1}}})):
            self._reply(text=key,message_id=91+i,**extra)
            self.assertIn("ожидаю ответа",same_chat.reviews(self.roy))
        self._reply(text="Выводы по "+key+" готовы.",message_id=99,reply_to_message=None)
        self.assertIn("получен ответ",same_chat.reviews(self.roy))
        self.assertTrue(self.db.execute("SELECT 1 FROM dialogue WHERE mid=99 AND peer=1").fetchone())

    def test_desktop_note_never_replays_a_message(self):
        from streamxr.roy import room_history
        self.queue()
        self.send()
        with self.assertRaises(ValueError):
            exchange.record_desktop(self.db,self.digest,"Other",self._report())
        with self.assertRaises(ValueError):
            exchange.record_desktop(self.db,self.digest,TITLE,self._report().replace(self.digest,"d"*64))
        self.assertTrue(exchange.record_desktop(self.db,self.digest,TITLE,self._report()))
        self.assertFalse(exchange.record_desktop(self.db,self.digest,TITLE,self._report()))
        self.assertIn("Telegram Desktop",same_chat.reviews(self.roy))
        self.assertIsNone(self.db.execute("SELECT answered FROM roy_review_delivery").fetchone()[0])
        row=dict(chat=GROUP,topic=0,mid=101,body="Проверка",owner=OWNER)
        self.assertIn("22 теста",room_history.context(self.db,row)[0]["text"])
        self.assertIsNone(exchange.desktop_context(self.db,dict(row,topic=8)))
        self.assertFalse(self.db.execute("SELECT 1 FROM outbox").fetchone())
        room_history.clear(self.db,GROUP)
        self.assertNotIn("Telegram Desktop",same_chat.reviews(self.roy))

    def test_scoped_question_only_after_local_verification(self):
        self.queue()
        self.send()
        self.assertFalse(exchange.request_report(self.db,self.digest))
        with self.db:
            self.assertTrue(exchange.record_desktop(self.db,self.digest,TITLE,self._report()))
        self.assertTrue(exchange.request_report(self.db,self.digest))
        self.api.send.return_value=95
        self.assertTrue(exchange.process(self.db,self.api,self.stop))
        self.assertFalse(exchange.request_report(self.db,self.digest))
        self.assertFalse(exchange.process(self.db,self.api,self.stop))
        self.api.send.assert_called_once()
        args,kwargs=self.api.send.call_args
        self.assertEqual(args[0],GROUP)
        self.assertEqual(kwargs,{"reply_to":90})
        self.assertNotIn("22 теста",args[1])
        self.assertNotIn(self.digest,args[1])
        parent={"chat":self.group,"from":{"id":BOT,"is_bot":True},"message_id":95,
                "has_protected_content":True}
        self._reply(text="Это весь разбор.",reply_to_message=parent,message_thread_id=90)
        self.assertEqual(self.db.execute("SELECT answered FROM roy_review_delivery").fetchone()[0],96)
        from streamxr.roy import room_history
        self.assertEqual(room_history.recipient(self.db,dict(chat=GROUP,owner=OWNER,topic=90,mid=96)),"roy")
        self.assertIn("22 теста",same_chat.reviews(self.roy))

    def test_new_response_cancels_pending_follow_up(self):
        self.queue()
        self.send()
        with self.db:
            exchange.record_desktop(self.db,self.digest,TITLE,self._report())
        self.assertTrue(exchange.request_report(self.db,self.digest))
        self._reply(text="Подробности приложу отдельно.")
        self.assertTrue(exchange.process(self.db,self.api,self.stop))
        self.api.send.assert_not_called()

    def test_report_request_is_not_sent_if_access_changed(self):
        self.queue()
        self.send()
        with self.db:
            exchange.record_desktop(self.db,self.digest,TITLE,self._report())
        self.assertTrue(exchange.request_report(self.db,self.digest))
        with self.db:
            self.roy.put("peer",PEER+1)
        self.assertTrue(exchange.process(self.db,self.api,self.stop))
        self.api.send.assert_not_called()
        self.assertFalse(exchange.process(self.db,self.api,self.stop))

    def _separate_report(self, *, mismatch=False, forum=False, gap=1):
        from streamxr.roy import peer_files
        self.db.execute("UPDATE dialogue SET topic=2 WHERE mid=51")
        self.db.commit()
        self.queue()
        self.send()
        with self.db:
            exchange.record_desktop(self.db,self.digest,TITLE,self._report())
        self.assertTrue(exchange.request_report(self.db,self.digest))
        self.api.send.return_value=95
        self.assertTrue(exchange.process(self.db,self.api,self.stop))
        content=b"# Report\nCONDITIONAL\n"
        self.api.document.return_value=b"# Other\n" if mismatch else content
        parent={"chat":self.group,"from":{"id":BOT,"is_bot":True},"message_id":95,
                "has_protected_content":True,"message_thread_id":2}
        self._reply(text=f"Приложил полный разбор файлом, sha256 {sha256(content).hexdigest()}. "
                         f"Код проверки ROY-{self.digest[:12]}.",
                    reply_to_message=parent,message_thread_id=2)
        self.assertEqual(self.db.execute("SELECT answered FROM roy_review_delivery").fetchone()[0],96)
        self.assertTrue(self.db.execute("SELECT 1 FROM dialogue WHERE mid=96 AND topic=2").fetchone())
        doc={"file_name":"report.md","file_id":"fixture","mime_type":"text/markdown"}
        msg=dict(message_id=96+gap,chat=self.group,date=self.now,document=doc)
        if forum:
            msg.update(message_thread_id=3,is_topic_message=True)
        self.roy.handle({"update_id":100,"message":dict(msg,**{"from":self.user})})
        return peer_files.process(self.db,self.api,self.stop)

    def test_verified_report_in_previous_thread_with_detached_file(self):
        from streamxr.roy import room_history
        self.assertTrue(self._separate_report())
        self.assertIn("CONDITIONAL",same_chat.reviews(self.roy))
        self.assertEqual(room_history.recipient(self.db,dict(owner=OWNER,chat=GROUP,topic=2,mid=96)),"roy")
        history=room_history.context(self.db,dict(owner=OWNER,chat=GROUP,topic=0,mid=110,body="Отчёт?"))
        self.assertTrue(any("полный разбор" in v["text"] for v in history))
        self.assertTrue(any("CONDITIONAL" in v["text"] for v in history))
        self.api.document.assert_called_once_with("fixture")

    def test_declared_file_digest_must_match(self):
        self.assertTrue(self._separate_report(mismatch=True))
        self.assertNotIn("CONDITIONAL",same_chat.reviews(self.roy))
        self.assertEqual(self.db.execute("SELECT state FROM peer_files").fetchone()[0],"failed")

    def test_file_cannot_cross_a_forum_boundary(self):
        self.assertFalse(self._separate_report(forum=True))
        self.api.document.assert_not_called()

    def test_non_adjacent_file_is_not_credited_to_a_review(self):
        self.assertFalse(self._separate_report(gap=2))
        self.api.document.assert_not_called()

    def test_existing_pair_recovery_is_scoped_verified_and_idempotent(self):
        from streamxr.roy import review_parts, room_history
        self.db.execute("UPDATE dialogue SET topic=2 WHERE mid=51")
        self.db.commit()
        self.queue()
        self.send()
        with self.db:
            exchange.record_desktop(self.db,self.digest,TITLE,self._report())
        self.assertTrue(exchange.request_report(self.db,self.digest))
        self.api.send.return_value=95
        self.assertTrue(exchange.process(self.db,self.api,self.stop))
        content=b"# Report\nCONDITIONAL\n"
        text=f"Приложил файл, sha256 {sha256(content).hexdigest()}. Код ROY-{self.digest[:12]}."
        with self.db:
            for mid,fields in [(96,dict(text=text,message_thread_id=2)),(97,dict(document=dict(file_name="report.md")))]:
                msg={"chat":self.group,"from":self.user,"message_id":mid,"date":self.now,**fields}
                self.assertTrue(room_history.capture(self.roy,msg))
            with self.assertRaises(ValueError):
                review_parts.restore(self.db,self.digest,96,97,text,b"# Other",ack=True)
            self.assertTrue(review_parts.restore(self.db,self.digest,96,97,text,content,ack=True))
            self.assertFalse(review_parts.restore(self.db,self.digest,96,97,text,content,ack=True))
        self.assertIn("CONDITIONAL",same_chat.reviews(self.roy))
        self.assertEqual(self.db.execute("SELECT owner,reply_mid FROM outbox").fetchone()[:],(GROUP,97))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0],1)
        self.assertFalse(self.db.execute("SELECT 1 FROM goals").fetchone())

    def test_peer_changed(self):
        self.queue()
        self.user["id"] = PEER+1
        self.assertEqual(self.send(),"cancelled")
        self.api.send_review_document.assert_not_called()

    def test_group_changed(self):
        self.queue()
        self.group["title"] = "Another team"
        self.assertEqual(self.send(),"cancelled")
        self.api.send_review_document.assert_not_called()

    def test_wrong_anchor_or_path(self):
        for name, mid in ((self.archive.name,50), ("../"+self.archive.name,51)):
            with self.assertRaises(ValueError):
                exchange.enqueue(self.db,name,self.digest,TITLE,mid)

    def test_replaced_archive(self):
        self.queue()
        self.archive.write_bytes(b"PK\x03\x04changed")
        self.assertEqual(self.send(),"cancelled")
        self.api.send_review_document.assert_not_called()

    def test_revocation_then_regrant(self):
        self.queue()
        with self.db:
            self.roy.put("peer",0)
            self.roy.put("peer",PEER)
        self.assertFalse(exchange.process(self.db,self.api,self.stop))
        self.api.send_review_document.assert_not_called()

    def test_queue_expires(self):
        self.queue()
        self.now += 300
        self.assertEqual(self.send(),"cancelled")
        self.api.send_review_document.assert_not_called()

    def test_uncertain_receipt_never_retried(self):
        self.queue()
        self.api.send_review_document.side_effect = transport.ReviewDeliveryUnknown()
        self.assertEqual(self.send(),"unknown")
        self.api.send_review_document.assert_called_once()
        with self.assertRaises(ValueError):
            self.queue()
