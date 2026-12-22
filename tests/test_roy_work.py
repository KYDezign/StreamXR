"""Разовые поручения владельца. Подставные клиенты, часы и временная SQLite."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from streamxr.roy import dispatch
from streamxr.roy.bot import Roy
from streamxr.roy.core import CoreError


class WorkReceiptTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "roy.sqlite"
        self.now = 1800000000
        self.uid = 0
        self.core = Mock(supports_operation_id=True)
        self.core.status.return_value = {"ready": True, "actions": True, "project": "Первый"}
        self.core.projects.return_value = [{"id": "one", "name": "Первый"}]
        self.core.submit.side_effect = lambda project, request, **opts: opts["operation_id"]
        self.core.result.return_value = {"status": "pending"}
        self.api = Mock()
        self.open_db()
        self.addCleanup(lambda: self.bot.db.close())
        with self.bot.db:
            self.bot.put("owner", 12)
        self.bot.set_permissions({"one":"submit"})

    def open_db(self):
        self.bot = Roy(self.path, self.api, self.core, 55, clock=lambda: self.now)

    def send(self, text="", callback=None):
        self.uid += 1
        actor = {"id": 12, "is_bot": False}
        msg = {"text": text, "message_id": self.uid, "from": actor, "date": self.now,
               "chat": {"type":"private", "id":12}}
        if callback:
            msg["from"] = {"id":55, "is_bot":True}
            payload = {"callback_query": {"id":str(self.uid), "from":actor, "data":callback, "message":msg}}
        else:
            payload = {"message":msg}
        self.bot.handle({"update_id":self.uid, **payload})

    def work(self):
        return self.bot.db.execute("SELECT * FROM work WHERE n=1").fetchone()

    def draft(self):
        self.send("/task Сверь форму")
        return "go:" + self.work()["nonce"]

    def test_identity_survives_crash_and_reconciles_without_resubmitting(self):
        button = self.draft()
        self.core.submit.side_effect = SystemExit
        with self.assertRaises(SystemExit):
            self.send(callback=button)
        opts = self.core.submit.call_args.kwargs
        op, key = opts["operation_id"], opts["idempotency_key"]
        self.assertRegex(op,r"^[0-9a-f]{32}$")
        self.assertRegex(key,r"^[0-9a-f]{64}$")
        self.bot.db.close()
        self.open_db()
        self.assertEqual(self.work()["state"], "unknown")
        self.assertIsNone(self.work()["body"])
        self.assertEqual(self.work()["operation_id"], op)
        self.assertEqual(self.work()["idempotency_key"], key)
        self.send(callback=button)
        self.now += 3
        self.core.result.return_value = {"projectId":"one","status":"answered","summary":"Подтверждено"}
        self.bot.tick()
        self.core.result.assert_called_once_with(op, idempotency_key=key, project_id="one")
        self.core.submit.assert_called_once()
        self.assertEqual(self.work()["state"], "answered")
        self.assertEqual(self.work()["job"], op)
        self.assertNotIn(key, "\n".join(r[0] for r in self.bot.db.execute("SELECT body FROM outbox")))

    def test_unknown_submission_only_reconciles_until_lease_from_send(self):
        button = self.draft()
        self.now += 550
        self.core.submit.side_effect = CoreError("Таймаут")
        self.send(callback=button)
        self.assertEqual(self.work()["receipt_until"], self.now+dispatch.LEASE_SECONDS)
        self.now += dispatch.LEASE_SECONDS-1
        self.bot.tick()
        self.core.result.assert_called_once()
        self.now += 1
        self.bot.tick()
        self.assertEqual(self.work()["state"], "unknown")
        self.assertIsNone(self.work()["receipt_until"])
        self.send("/result 1")
        self.bot.tick()
        self.core.result.assert_called_once()
        self.core.submit.assert_called_once()

    def test_warning_is_once_and_ordinary_pending_never_renews(self):
        self.send(callback=self.draft())
        sent = self.now
        self.now += dispatch.WARN_SECONDS-1
        self.bot.tick()
        self.assertEqual(self.work()["due"],sent+dispatch.WARN_SECONDS)
        self.now += 1
        self.bot.tick()
        self.assertEqual(self.work()["state"],"waiting")
        self.bot.db.close()
        self.open_db()
        for _ in range(3):
            self.assertLessEqual(self.work()["due"],self.now+10)
            self.now = self.work()["due"]
            self.bot.tick()
        warnings = self.bot.db.execute("SELECT COUNT(*) FROM outbox WHERE body LIKE '%Ответа ещё нет%'")
        self.assertEqual(warnings.fetchone()[0],1)
        self.assertEqual(self.work()["receipt_until"],sent+dispatch.LEASE_SECONDS)
        self.now = sent+dispatch.LEASE_SECONDS
        self.bot.tick()
        self.assertEqual(self.work()["state"],"unknown")
        self.core.submit.assert_called_once()

    @patch.object(dispatch, "editor_progress", return_value=0)
    def test_active_transport_is_not_editor_progress(self, progress):
        self.send(callback=self.draft())
        start = self.now
        self.core.result.return_value = {"status":"pending","state":"accepted","projectId":"one","progress":"active"}
        self.now += dispatch.LEASE_SECONDS-1
        self.bot.tick()
        self.assertEqual(self.work()["receipt_until"],start+dispatch.LEASE_SECONDS)
        self.assertEqual(self.work()["due"],start+dispatch.LEASE_SECONDS)
        self.now += 1
        self.bot.tick()
        self.assertEqual(self.work()["state"],"unknown")

    @patch.object(dispatch, "editor_progress", return_value=15)
    def test_only_new_editor_events_renew_and_total_time_is_bounded(self, progress):
        self.send(callback=self.draft())
        start = self.now
        op = self.work()["operation_id"]
        self.core.result.return_value = {"status":"pending","state":"accepted","projectId":"one","progress":"active"}
        self.now += 90
        self.bot.tick()
        progress.assert_called_once_with(op,"one",start,0,self.now)
        renewed = self.now+dispatch.LEASE_SECONDS
        self.assertEqual(self.work()["receipt_until"],renewed)
        self.bot.db.close()
        self.open_db()
        for stale in (15,14,0):
            self.now += 12
            progress.return_value = stale
            self.bot.tick()
            self.assertEqual(progress.call_args.args[3],15)
            self.assertEqual(self.work()["receipt_until"],renewed)
        for seq in range(16,21):
            self.now = self.work()["receipt_until"] - 1
            progress.return_value = seq
            self.bot.tick()
            self.assertLessEqual(self.work()["receipt_until"],start+dispatch.MAX_SECONDS)
            if self.work()["receipt_until"] == start+dispatch.MAX_SECONDS:
                break
        self.assertEqual(self.work()["receipt_until"],start+dispatch.MAX_SECONDS)
        self.now = start+dispatch.MAX_SECONDS
        self.bot.tick()
        self.assertEqual(self.work()["state"],"unknown")

    @patch.object(dispatch, "editor_progress", return_value=4)
    def test_progress_requires_a_bound_project_and_operation(self, progress):
        self.send(callback=self.draft())
        original = self.work()["receipt_until"]
        for patch_fields in ({"projectId":"two"}, {"id":"a"*32}, {"state":"missing","projectId":""}):
            self.core.result.return_value = {"status":"pending","state":"accepted","progress":"active",
                                             "projectId":"one", **patch_fields}
            self.now += 12
            self.bot.tick()
        progress.assert_not_called()
        self.assertEqual(self.work()["receipt_until"],original)

    def test_mismatched_submission_or_receipt_never_confirms_another_operation(self):
        self.core.submit.side_effect = None
        self.core.submit.return_value = "a"*32
        self.send(callback=self.draft())
        op = self.work()["operation_id"]
        self.assertEqual(self.work()["state"], "unknown")
        for job, project in (("a"*32, "one"), (op,"two")):
            self.core.result.return_value = {"id":job, "projectId":project, "status":"answered", "summary":"Чужое"}
            self.now += 7
            self.bot.tick()
            self.assertIsNone(self.work()["summary"])
            self.assertEqual(self.core.result.call_args.args,(op,))
        self.core.submit.assert_called_once()

    def test_stop_goal_does_not_consume_a_task_with_the_same_number(self):
        button = self.draft()
        self.send("/stop 1")
        self.assertEqual(self.work()["state"],"draft")
        self.send("/stop task 1")
        self.send(callback=button)
        self.assertEqual(self.work()["state"],"cancelled")
        self.core.submit.assert_not_called()

    def test_stop_during_callback_ack_prevents_submission(self):
        self.api.answer.side_effect = lambda *_: self.send("/stop task 1")
        self.send(callback=self.draft())
        self.core.submit.assert_not_called()
        self.core.cancel_submission.assert_not_called()
        self.assertEqual(self.work()["state"], "stopped")

    def test_cancellation_uses_stored_identity_and_ignores_late_receipt(self):
        self.send(callback=self.draft())
        row = self.work()
        self.core.cancel_submission.return_value = False

        def late(*args, **kwargs):
            self.send("/stop task 1")
            return {"projectId":"one","status":"answered","summary":"Поздний ответ"}

        self.core.result.side_effect = late
        self.now += 3
        self.bot.tick()
        self.bot.tick()
        self.assertEqual(self.work()["state"], "stopped")
        self.assertIn("не подтверждена", self.work()["summary"])
        self.core.cancel_submission.assert_called_once_with("one", row["operation_id"], row["idempotency_key"])
        self.core.result.assert_called_once()

    def test_confirmed_cancellation_is_distinct_from_unknown_outcome(self):
        self.send(callback=self.draft())
        self.core.cancel_submission.return_value = True
        self.send(callback="stopwork:1")
        self.send(callback="stopwork:1")
        self.core.cancel_submission.assert_called_once()
        self.assertIn("Отменено до передачи", self.work()["summary"])
        self.assertEqual(self.work()["state"], "stopped")
