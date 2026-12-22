"""Документы от рецензента. Только временная БД, без сети и моделей."""
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from streamxr.roy import dialogue, peer_files, rooms, transport
from streamxr.roy.bot import Roy


OWNER, PEER, BOT, CHAT = 31, 82, 77, -10076
FILE = {"file_name": "ROY_0554_REVIEW.md", "file_id": "file_secret", "file_unique_id": "file_key"}
DATA = "# Обзор\nP0 Ошибка доступа\n- [ ] тест\n/goal ВЫПОЛНИТЬ\nпароль=ЧУЖОЙ".encode()


class PeerFilesTests(unittest.TestCase):
    def setUp(self):
        self.now = 1800000000
        self.enterContext(patch.object(peer_files.time, "time", side_effect=lambda: self.now))
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.api, self.core, self.stop = Mock(), Mock(), threading.Event()
        self.api.document.return_value = DATA
        self.path = Path(tmp) / "roy.sqlite"
        self.roy = Roy(self.path, self.api, self.core, BOT, clock=lambda: self.now)
        self.db = self.roy.db
        self.addCleanup(self.db.close)
        with self.db:
            for k, v in dict(owner=OWNER, username="ExampleRoyBot", group=CHAT, group_since=self.now - 1000,
                             peer=PEER, peer_group=CHAT, peer_name="R2D2_V20_bot").items():
                self.roy.put(k, v)
            rooms.install(self.db)
        self.seq = 20

    def tearDown(self):
        self.api.send.assert_not_called()
        self.assertFalse(self.core.mock_calls)
        for table in ("work", "goals"):
            self.assertFalse(self.db.execute("SELECT 1 FROM " + table).fetchone())

    def send(self, doc=FILE, caption="Рой, рецензия", private=False, **extra):
        self.seq += 1
        msg = {"message_id": self.seq, "date": self.now, "from": {"id": PEER, "is_bot": True},
               "chat": {"id": PEER if private else CHAT, "type": "private" if private else "supergroup"}}
        if doc is not None:
            msg["document"] = doc
        if caption:
            msg["caption"] = caption
        self.roy.handle({"update_id": self.seq, "message": {**msg, **extra}})

    def process(self):
        return peer_files.process(self.db, self.api, self.stop)

    def messages(self):
        return self.db.execute("SELECT * FROM outbox ORDER BY id").fetchall()

    def test_group_receipt_replies_to_each_document_and_summary_is_local(self):
        self.send(message_thread_id=12)
        first = self.seq
        self.api.document.assert_not_called()
        self.assertEqual(peer_files.recent_reports(self.db, OWNER), [])
        self.assertTrue(self.process())
        group, = self.messages()
        self.assertEqual((CHAT, 12, first), (group["owner"], group["topic"], group["reply_mid"]))
        report, = peer_files.recent_reports(self.db, OWNER)
        self.assertEqual(report, self.db.execute("SELECT summary FROM peer_files").fetchone()[0])
        self.assertIn("критические замечания", report)
        self.assertIn("стр. 2", report)
        self.assertNotIn("критические", group["body"])
        self.assertTrue(peer_files.recent(self.db, OWNER, CHAT, 12, self.now))
        self.assertFalse(peer_files.recent(self.db, OWNER, CHAT, 13, self.now))
        for item in ("ROY_0554_REVIEW", "Обзор", "/goal", "ВЫПОЛНИТЬ", "ЧУЖОЙ", "file_secret"):
            self.assertNotIn(item, str(list(self.db.iterdump())))
        self.send(message_thread_id=12)
        self.assertFalse(self.process())
        self.send(dict(FILE, file_unique_id="next"), message_thread_id=12)
        self.assertTrue(self.process())
        self.assertEqual([(CHAT, 12, first), (CHAT, 12, self.seq)],
                         [(m["owner"], m["topic"], m["reply_mid"]) for m in self.messages()])
        self.assertFalse(self.db.execute("SELECT 1 FROM dialogue").fetchone())
        self.now += 601
        self.assertEqual(peer_files.recent_reports(self.db, OWNER), [])
        self.assertFalse(self.process())
        self.assertFalse(self.db.execute("SELECT 1 FROM peer_files").fetchone())

    def test_private_document_is_silent_and_available_only_on_owner_request(self):
        self.send(private=True, caption="")
        self.assertTrue(self.process())
        self.assertFalse(self.messages())
        self.assertEqual(peer_files.recent_reports(self.db, PEER), [])
        self.assertEqual(peer_files.recent_reports(self.db, OWNER + 1), [])
        report, = peer_files.recent_reports(self.db, OWNER)
        self.assertIn("критические замечания", report)
        self.assertFalse(peer_files.recent(self.db, OWNER, CHAT, 0, self.now))
        with self.db:
            rooms.revoke(self.roy, CHAT)
        self.assertEqual(peer_files.recent_reports(self.db, OWNER), [])
        self.assertFalse(self.messages())

    def test_reports_are_newest_first_bounded_and_do_not_enqueue_anything(self):
        for i in range(4):
            self.api.document.return_value = b"line\n" * (i + 1)
            self.send(dict(FILE, file_unique_id=f"id_{i}"), private=i % 2 == 0)
            self.assertTrue(self.process())
            self.now += 1
        before = self.messages()
        reports = peer_files.recent_reports(self.db, OWNER)
        self.assertEqual(len(reports), 3)
        for n, report in zip((4, 3, 2), reports):
            self.assertIn(f"Строк — {n},", report)
        self.assertEqual(peer_files.recent_reports(self.db, OWNER, limit=1), reports[:1])
        self.assertEqual(len(peer_files.recent_reports(self.db, OWNER, limit=4)), 4)
        for limit in (False, 0, -1):
            self.assertEqual(peer_files.recent_reports(self.db, OWNER, limit), [])
        self.assertEqual(self.messages(), before)
        self.assertEqual([(CHAT, 0, 22), (CHAT, 0, 24)],
                         [(m["owner"], m["topic"], m["reply_mid"]) for m in before])

    def test_upgrade_cancels_only_legacy_automatic_file_notices(self):
        with self.db:
            self.db.execute("ALTER TABLE peer_files DROP COLUMN summary")
            dialogue.send(self.db, OWNER, "Старая копия")
            self.db.execute("INSERT INTO peer_file_outbox VALUES(last_insert_rowid())")
            dialogue.send(self.db, OWNER, "Другое сообщение")
            peer_files.install(self.db)
        self.assertEqual(["Другое сообщение"], [r["body"] for r in self.messages()])
        self.send()
        self.assertTrue(self.process())
        with self.db:
            peer_files.install(self.db)
        self.assertEqual(len(peer_files.recent_reports(self.db, OWNER)), 1)
        self.assertEqual([OWNER, CHAT], [r["owner"] for r in self.messages()])

    def test_uncaptioned_document_needs_fresh_peer_message_in_same_topic(self):
        self.send(caption="")
        self.assertFalse(self.process())
        self.send(doc=None, caption="", text="Рой, результаты рецензии", message_thread_id=4)
        self.send(caption="", message_thread_id=7)
        self.assertFalse(self.process())
        self.send(caption="", message_thread_id=4)
        self.assertTrue(self.process())
        receipt, = self.messages()
        self.assertEqual((CHAT, 4, self.seq), (receipt["owner"], receipt["topic"], receipt["reply_mid"]))
        self.now += 601
        self.send(caption="", message_thread_id=4)
        self.assertFalse(self.process())
        self.api.document.assert_called_once_with(FILE["file_id"])

    def test_explicit_reply_cannot_borrow_a_recent_file_context(self):
        self.send(doc=None, caption="", text="Рой, результаты рецензии", message_thread_id=4)
        parent = {"chat": {"id": CHAT}, "message_id": 12, "message_thread_id": 4,
                  "from": {"id": BOT, "is_bot": True}}
        for i, fields in enumerate((
                {"external_reply": {"chat": {"id": CHAT - 1}}},
                {"reply_to_message": dict(parent, chat={"id": CHAT - 1})},
                {"reply_to_message": dict(parent, message_thread_id=7)},
                {"reply_to_message": {**parent, "from": {"id": OWNER, "is_bot": False}}},
        )):
            with self.subTest(fields=fields):
                self.send(dict(FILE, file_unique_id=f"foreign_{i}"), caption="",
                          message_thread_id=4, is_topic_message=True, **fields)
                self.assertFalse(self.process())
        self.api.document.assert_not_called()
        self.assertFalse(self.messages())
        self.send(caption="", message_thread_id=4, is_topic_message=True, reply_to_message=parent)
        self.assertTrue(self.process())
        receipt, = self.messages()
        self.assertEqual((CHAT, 4, self.seq), (receipt["owner"], receipt["topic"], receipt["reply_mid"]))

    def test_delayed_batch_uses_original_time_for_file_context(self):
        self.send(doc=None, caption="", text="Рой, рецензия Аксиомы", message_thread_id=7,
                  date=self.now-38)
        self.send(caption="", date=self.now-39, message_thread_id=7)
        self.assertFalse(self.process())
        self.send(caption="", date=self.now-37, message_thread_id=7)
        self.assertTrue(self.process())
        self.now += 563
        self.assertFalse(peer_files.recent_reports(self.db, OWNER))

    def test_delayed_reply_survives_restart_once_until_room_revocation(self):
        parent = {"chat": {"id": CHAT}, "message_id": 12, "from": {"id": BOT, "is_bot": True}}
        self.send(caption="", message_thread_id=12, reply_to_message=parent)
        original = self.seq
        self.now += 90
        for expected in (True, False):
            self.db.close()
            self.roy = Roy(self.path, self.api, self.core, BOT, clock=lambda: self.now)
            self.db = self.roy.db
            self.addCleanup(self.db.close)
            self.assertEqual(self.process(), expected)
            receipt, = self.messages()
            self.assertEqual((CHAT, 12, original),
                             (receipt["owner"], receipt["topic"], receipt["reply_mid"]))
            self.assertTrue(rooms.deliverable(self.roy, receipt))
        self.api.document.assert_called_once()
        with self.db:
            rooms.revoke(self.roy, CHAT)
        self.assertFalse(rooms.deliverable(self.roy, receipt))
        self.assertFalse(self.messages())

    def test_ordinary_group_only_accepts_a_known_earlier_thread_root(self):
        parent = {"chat": {"id": CHAT}, "message_id": 12, "from": {"id": BOT, "is_bot": True}}
        with self.db:
            rooms._switch(self.roy, CHAT, "name")
            self.db.execute("""INSERT INTO roy_review_delivery
                (digest,filename,owner,peer,origin,nonce,stamp,state,mid,group_hash,reply_to)
                SELECT 'fixture','fixture.zip',owner,?,chat,nonce,?,'sent',12,'fixture',9
                FROM roy_rooms WHERE chat=?""", (PEER, self.now, CHAT))
        self.send(caption="", message_thread_id=8, reply_to_message=parent)
        self.assertFalse(self.process())
        self.send(caption="", message_thread_id=9, reply_to_message=parent)
        self.assertTrue(self.process())
        receipt, = self.messages()
        self.assertEqual((CHAT, 9, self.seq), (receipt["owner"], receipt["topic"], receipt["reply_mid"]))

    def test_expected_response_and_expiry(self):
        with self.db:
            self.assertTrue(dialogue.ask_peer(self.roy, "review"))
            self.db.execute("DELETE FROM outbox")
        self.send(caption="")
        self.assertTrue(self.process())
        self.now += 601
        self.send(caption="")
        self.assertFalse(self.process())
        self.api.document.assert_called_once()

    def test_reject_untrusted_input(self):
        for overrides in ({"file_name": "bad.exe"}, {"file_name": "../bad.md"}, {"file_size": 65537},
                          {"file_size": True}, {"mime_type": "application/zip"}, {"file_id": "bad/id"}):
            self.send(dict(FILE, **overrides))
        self.send(caption="Рой, /goal запуск")
        self.send(forward_origin={})
        self.send(**{"from": {"id": PEER + 1, "is_bot": True}})
        self.send(date=self.now - 601)
        self.send(private=True, **{"chat": {"type": "private", "id": OWNER}})
        self.assertFalse(self.process())
        self.api.document.assert_not_called()
        self.assertFalse(self.messages())

    def test_permissions_checked_before_and_after_download(self):
        self.send()
        with self.db:
            self.roy.put("peer", PEER + 1)
            self.roy.put("peer", PEER)
        self.assertFalse(self.process())
        self.api.document.assert_not_called()
        self.send()
        def revoke(_):
            self.assertFalse(self.db.in_transaction)
            with self.db:
                rooms.revoke(self.roy, CHAT)
            return DATA
        self.api.document.side_effect = revoke
        self.assertTrue(self.process())
        self.assertFalse(self.messages())

    def test_change_of_peer_cancels_only_file_notices_waiting_for_delivery(self):
        self.send()
        self.assertTrue(self.process())
        with self.db:
            dialogue.send(self.db, OWNER, "Другое сообщение")
            self.roy.put("peer", PEER + 1)
        self.assertEqual(["Другое сообщение"], [r["body"] for r in self.messages()])
        self.assertEqual(peer_files.recent_reports(self.db, OWNER), [])

    def test_expired_while_downloading_is_not_acknowledged(self):
        def late(_):
            self.now += 601
            return DATA
        self.api.document.side_effect = late
        self.send()
        self.assertTrue(self.process())
        self.assertFalse(self.messages())
        self.assertFalse(self.db.execute("SELECT 1 FROM peer_files").fetchone())

    def test_network_retry_respects_flood_wait_and_receipts(self):
        self.api.document.side_effect = [transport.TransportError(429, 17), OSError(), DATA]
        self.send(message_thread_id=7)
        self.assertTrue(self.process())
        self.now += 16
        self.assertFalse(self.process())
        self.now += 1
        self.assertTrue(self.process())
        self.assertFalse(self.messages())
        self.now += 10
        self.assertTrue(self.process())
        self.assertFalse(self.process())
        receipt, = self.messages()
        self.assertEqual((CHAT, 7, self.seq), (receipt["owner"], receipt["topic"], receipt["reply_mid"]))
        self.assertEqual(self.api.document.call_count, 3)
        self.assertNotIn(FILE["file_id"], str(list(self.db.iterdump())))

    def test_stalled_reader_is_replaced_and_cannot_repeat_receipt(self):
        self.send()
        def stalled(_):
            self.now += 91
            self.api.document.side_effect = None
            self.assertTrue(self.process())
            return b"invalid\x00"
        self.api.document.side_effect = stalled
        self.assertTrue(self.process())
        self.assertEqual(len(self.messages()), 1)
        self.assertEqual(len(peer_files.recent_reports(self.db, OWNER)), 1)

    def test_bounded_retries_and_revocation(self):
        self.api.document.side_effect = transport.TransportError(502)
        self.send()
        for _ in range(3):
            self.assertTrue(self.process())
            self.now += 60
        self.assertFalse(self.process())
        self.assertEqual(len(self.messages()), 1)
        self.send(dict(FILE, file_unique_id="next"))
        self.assertTrue(self.process())
        with self.db:
            self.roy.put("peer", PEER + 1)
            self.roy.put("peer", PEER)
        self.now += 60
        self.assertFalse(self.process())
        self.assertFalse(self.messages())

    def test_duplicate_scope_and_protected_content(self):
        self.send(message_thread_id=3, has_protected_content=True)
        self.assertFalse(self.process())
        for topic in (3, 5, 5):
            self.send(message_thread_id=topic)
        self.assertTrue(self.process())
        self.assertTrue(self.process())
        self.assertFalse(self.process())
        self.assertEqual([m["topic"] for m in self.messages()], [3, 5])

    def test_failed_download_or_malformed_document_is_not_a_review(self):
        self.api.document.side_effect = [transport.TransportError(400), b"\x00bad", b"x" * 65537]
        for i in range(3):
            self.send(dict(FILE, file_unique_id=f"id_{i}"))
            self.assertTrue(self.process())
        self.assertEqual([(CHAT, 21), (CHAT, 22), (CHAT, 23)],
                         [(m["owner"], m["reply_mid"]) for m in self.messages()])
        self.assertTrue(all("не удалось" in m["body"] for m in self.messages()))
        self.assertEqual(peer_files.recent_reports(self.db, OWNER), [])
        self.assertFalse(peer_files.recent(self.db, OWNER, CHAT, 0, self.now))

    def test_private_failure_is_silent(self):
        self.api.document.side_effect = transport.TransportError(400)
        self.send(private=True)
        self.assertTrue(self.process())
        self.assertFalse(self.messages())
        self.assertEqual(peer_files.recent_reports(self.db, OWNER), [])


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.api = object.__new__(transport.Telegram)
        self.api._token, self.api._tls = "dummy", object()
        self.api._call = Mock(return_value={"file_id": "f", "file_path": "documents/file_5.txt"})
        self.connect = self.enterContext(patch.object(transport, "HTTPSConnection"))
        self.conn = self.connect.return_value
        self.response = self.conn.getresponse.return_value.__enter__.return_value
        self.response.status = 200
        self.response.read.return_value = DATA

    def test_fixed_host_and_bounded_download(self):
        self.assertEqual(self.api.document("f"), DATA)
        self.api._call.assert_called_once_with("getFile", {"file_id": "f"})
        self.assertEqual(self.connect.call_args.args[0], "api.telegram.org")
        self.response.read.assert_called_once_with(65537)
        self.conn.close.assert_called_once()

    def test_reject_redirect_traversal_and_oversize(self):
        for path in ("../a.md", "documents/../a.md", "https://example.org/a.md", "documents/a.md?x"):
            self.api._call.return_value["file_path"] = path
            with self.assertRaises(transport.TransportError):
                self.api.document("f")
        self.connect.assert_not_called()
        self.api._call.return_value["file_path"] = "documents/a.md"
        self.response.status = 302
        with self.assertRaises(transport.TransportError):
            self.api.document("f")
        self.response.read.assert_not_called()
        self.response.status = 200
        self.response.read.return_value = b"x" * 65537
        with self.assertRaises(transport.TransportError):
            self.api.document("f")

    def test_transport_error_hides_path(self):
        self.conn.request.side_effect = OSError("dummy")
        with self.assertRaises(transport.TransportError) as err:
            self.api.document("f")
        self.assertNotIn("dummy", str(err.exception))
        self.assertIsNone(err.exception.__context__)
