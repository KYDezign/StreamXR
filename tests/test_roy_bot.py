"""Рой с временной SQLite, ручными часами и имитацией обоих клиентов."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, create_autospec

from streamxr.roy.bot import Roy
from streamxr.roy.core import Core, CoreError
from streamxr.roy.transport import Telegram, TransportError


OWNER = 101
BOT = 900
FIRST = "project-a"
SECOND = "project-b"
JOB = "7" * 32


class RoyBotTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "roy.sqlite"
        self.now = 1_800_000_000
        self.seq = 0
        self.api = create_autospec(Telegram, instance=True, spec_set=True)
        self.core = create_autospec(Core, instance=True, spec_set=True)
        self.core.status.return_value = {
            "ready": True, "actions": True, "project": "Первый", "version": "0.55.1",
            "model": "Модель", "provider": "Локальный",
        }
        self.core.projects.return_value = [
            {"id": FIRST, "name": "Первый"}, {"id": SECOND, "name": "Второй"},
        ]
        self.core.jobs.return_value = "В очереди 0"
        self.core.backlog.return_value = "Сверить список"
        self.core.submit.return_value = JOB
        self.core.result.return_value = {"status": "pending", "projectId": "", "summary": ""}
        self.bot = self.open_bot()
        self.addCleanup(lambda: self.bot.db.close())
        self.bot.set_permissions({FIRST: "submit"})

    def open_bot(self):
        return Roy(self.path, self.api, self.core, BOT, clock=lambda: self.now)

    def restart(self):
        self.bot.db.close()
        self.bot = self.open_bot()

    def update(self, text="", *, user=OWNER, chat=None, kind="private", callback=None,
               bot=False, **fields):
        self.seq += 1
        actor = {"id": user, "is_bot": bot}
        message = {"message_id": self.seq, "date": self.now, "text": text,
                   "chat": {"id": user if chat is None else chat, "type": kind}, **fields}
        if callback is None:
            message["from"] = actor
            return {"update_id": self.seq, "message": message}
        message["from"] = {"id": BOT, "is_bot": True}
        return {"update_id": self.seq, "callback_query": {
            "id": str(self.seq), "from": actor, "message": message, "data": callback,
        }}

    def deliver(self, *args, **kwargs):
        update = self.update(*args, **kwargs)
        self.bot.handle(update)
        self.bot.flush()
        return update

    def link(self):
        self.deliver("/start " + self.bot.pair())
        self.assertEqual(self.bot.owner, OWNER)
        self.api.reset_mock()
        self.core.reset_mock()

    def work(self, n=1):
        return self.bot.db.execute("SELECT * FROM work WHERE n=?", (n,)).fetchone()

    def sent(self):
        return "\n".join(call.args[1] for call in self.api.send.call_args_list)

    def draft(self, body="/task Проверь сцену Unreal"):
        self.deliver(body)
        buttons = self.api.send.call_args.kwargs["buttons"]
        return next(data for row in buttons for _, data in row if data.startswith("go:"))

    def test_api_link_secret_never_becomes_a_draft_or_reply(self):
        self.link()
        for separator in (":", "%3A"):
            key = "12345678" + separator + "Z" * 34
            self.deliver("/task Посмотри https://api.telegram.org/bot" + key + "/getMe")
            self.assertNotIn(key, self.api.send.call_args.args[1])
            self.assertEqual(self.bot.db.execute("SELECT COUNT(*) FROM work").fetchone()[0], 0)
            with self.bot.db:
                self.bot.queue("https://api.telegram.org/bot" + key + "/test")
            self.bot.flush()
            self.assertNotIn(key, self.api.send.call_args.args[1])
            self.assertNotIn(key.encode(), self.path.read_bytes())

    def test_pairing_expires_rotates_and_binds_one_owner_and_bot(self):
        old = self.bot.pair()
        fresh = self.bot.pair()
        self.assertFalse(fresh in self.bot.get("challenge"))
        self.deliver("/start " + old)
        self.assertFalse(self.bot.owner)
        self.now += 300
        self.deliver("/start " + fresh)
        self.assertFalse(self.bot.owner)
        self.api.send.assert_not_called()
        key = self.bot.pair()
        self.deliver("/start " + key)
        self.assertEqual(self.bot.owner, OWNER)
        self.assertFalse(self.bot.get("challenge"))
        self.assertFalse(key in self.sent())
        with self.assertRaises(ValueError):
            self.bot.pair()
        self.restart()
        self.deliver("/start " + key, user=202)
        self.assertEqual(self.bot.owner, OWNER)
        self.api.send.assert_called_once()
        with self.assertRaises(ValueError):
            Roy(self.path, self.api, self.core, BOT + 1)

    def test_pairing_only_in_direct_personal_messages(self):
        start = "/start " + self.bot.pair()
        for fields in ({"kind": "group"}, {"chat": 404}, {"bot": True}, {"sender_chat": {}},
                       {"forward_origin": {}}, {"forward_date": self.now}, {"via_bot": {}},
                       {"business_connection_id": "demo"}, {"callback": "status"}):
            self.deliver(start, **fields)
            self.assertFalse(self.bot.owner)
        self.api.send.assert_not_called()
        self.assertFalse(self.core.mock_calls)
        self.deliver(start)
        self.assertEqual(self.bot.owner, OWNER)

    def test_foreign_updates_and_forwarded_or_old_messages_are_silent(self):
        self.link()
        for fields in ({"user": 202}, {"chat": 202}, {"kind": "supergroup"}, {"bot": True},
                       {"forward_origin": {}}, {"date": self.now - 901},
                       {"callback": "status", "user": 202}):
            self.deliver("/status", **fields)
        self.assertFalse(self.core.mock_calls)
        self.assertFalse(self.api.mock_calls)
        self.assertIsNone(self.work())
        self.assertEqual(self.bot.offset, self.seq + 1)

    def test_project_change_or_revoked_permission_blocks_confirmation(self):
        self.link()
        self.bot.set_permissions({FIRST: "submit", SECOND: "submit"})
        confirm = self.draft()
        self.core.status.return_value["project"] = "Второй"
        self.deliver(callback=confirm)
        self.core.submit.assert_not_called()
        self.core.status.return_value["project"] = "Первый"
        self.bot.set_permissions({FIRST: "read"})
        self.deliver(callback=confirm)
        self.core.submit.assert_not_called()
        self.assertFalse(self.work()["job"])

    def test_denied_and_read_only_projects_cannot_submit(self):
        self.link()
        for grants in ({}, {FIRST: "read"}):
            self.bot.set_permissions(grants)
            self.restart()
            self.deliver("/task Собери проект")
            self.deliver("Собери проект")
            self.assertIsNone(self.work())
            self.core.submit.assert_not_called()
        self.api.reset_mock()
        self.deliver("/ask Что в работе?")
        self.core.backlog.assert_called_once_with(FIRST)
        self.assertIn("Сверить список", self.sent())
        self.core.submit.assert_not_called()
        self.assertIsNone(self.work())

    def test_ask_uses_only_readable_project_summary_and_never_queues_work(self):
        self.link()
        self.bot.set_permissions({FIRST: "read"})
        self.bot.analyst = Mock(return_value="Ответ по сводке")
        self.deliver("/ask Что в работе?")
        self.assertIn("Ответ по сводке", self.sent())
        self.bot.analyst.assert_called_once()
        question, summary, model = self.bot.analyst.call_args.args
        self.assertEqual(question, "Что в работе?")
        self.assertEqual(model, "Модель")
        self.assertEqual(summary.splitlines()[:2], [
            "Активный проект · Первый · Готов к работе",
            "Модель · Локальный · Модель",
        ])
        self.assertIn("Сверить список", summary)
        self.assertNotIn("Второй", summary)
        self.core.status.return_value["project"] = "Второй"
        self.deliver("/ask Какие задачи открыты?")
        self.bot.analyst.assert_called_once()
        self.core.backlog.assert_called_once_with(FIRST)
        self.core.submit.assert_not_called()
        self.assertIsNone(self.work())

    def test_ask_discards_overview_if_project_or_model_changes_during_read(self):
        self.link()
        self.bot.set_permissions({FIRST: "read", SECOND: "read"})
        self.bot.analyst = Mock()
        initial = self.core.status.return_value
        for changes in ({"project": "Второй"}, {"model": "Другая"}, {"provider": "Другой"}):
            self.core.status.side_effect = [initial, dict(initial, **changes)]
            self.deliver("/ask Что в работе?")
        self.bot.analyst.assert_not_called()
        self.assertNotIn("Сверить список", self.sent())
        self.core.submit.assert_not_called()

    def test_revocation_removes_queued_answers_and_stops_polling(self):
        self.link()
        self.deliver(callback=self.draft())
        self.now += 2
        self.core.result.return_value = {"status": "answered", "projectId": FIRST, "summary": "Проверка 94"}
        self.bot.tick()
        self.assertEqual(self.work()["state"], "answered")
        self.bot.set_permissions({})
        self.api.reset_mock()
        self.restart()
        self.deliver(callback="result:1")
        self.deliver("/tasks")
        self.deliver("/status")
        self.assertNotIn("Первый", self.sent())
        self.assertNotIn("Проверка 94", self.sent())
        self.assertNotIn(JOB, self.sent())
        self.bot.set_permissions({FIRST: "submit"})
        self.core.submit.return_value = "8" * 32
        self.deliver(callback=self.draft())
        self.bot.set_permissions({})
        self.now += 3
        self.bot.tick()
        self.core.result.assert_called_once_with(JOB)

    def test_status_backlog_and_private_project_listing(self):
        self.link()
        self.deliver(callback="projects")
        self.assertIn("Первый", self.sent())
        self.assertNotIn("Второй", self.sent())
        self.deliver("/backlog")
        self.core.backlog.assert_called_once_with(FIRST)
        self.assertIn("Сверить список", self.sent())
        self.deliver(callback="status")
        self.assertIn("0.55.1", self.sent())
        self.assertTrue(all(call.args[0] == OWNER for call in self.api.send.call_args_list))

    def test_ambiguous_name_cannot_reveal_status_or_mark_a_project_active(self):
        self.link()
        self.core.projects.return_value.append({"id": "closed", "name": "Первый"})
        self.deliver("/status")
        self.core.jobs.assert_not_called()
        self.assertNotIn("Первый", self.sent())
        self.assertNotIn("Модель", self.sent())
        self.assertNotIn("0.55.1", self.sent())
        self.deliver("/projects")
        self.assertEqual(self.sent().count("Первый"), 1)
        self.assertNotIn("●", self.sent())
        self.assertIn("однозначно", self.sent())

    def test_project_list_marks_only_the_visible_active_id_and_reports_empty_access(self):
        self.link()
        self.bot.set_permissions({FIRST: "submit", SECOND: "read"})
        self.deliver("/projects")
        self.assertEqual(self.sent().count("●"), 1)
        self.assertIn("● Первый · Чтение и поручения", self.sent())
        self.assertIn("· Второй · Только чтение", self.sent())
        self.api.reset_mock()
        self.bot.set_permissions({SECOND: "read"})
        self.deliver("/projects")
        self.assertNotIn("●", self.sent())
        self.assertNotIn("Первый", self.sent())
        self.assertIn("Текущий проект закрыт", self.sent())
        self.assertIn("Второй", self.sent())
        self.api.reset_mock()
        self.bot.set_permissions({})
        self.deliver("/projects")
        self.assertIn("Нет доступных проектов", self.sent())
        self.assertNotIn("●", self.sent())
        self.assertNotIn("Первый", self.sent())
        self.assertNotIn("Второй", self.sent())

    def test_unavailable_or_ambiguous_project_never_creates_work(self):
        self.link()
        self.core.status.return_value["actions"] = False
        self.deliver("/task Сверь проект")
        self.core.status.return_value["actions"] = True
        self.core.projects.return_value.append({"id": "other", "name": "Первый"})
        self.deliver("/task Сверь проект")
        self.assertIsNone(self.work())
        self.core.submit.assert_not_called()

    def test_confirm_is_consumed_once_across_duplicate_updates_and_restart(self):
        self.link()
        confirm = self.draft("Проверь сцену Unreal")
        self.core.submit.assert_not_called()
        self.deliver(callback=confirm, user=202)
        self.deliver(callback=confirm, kind="group")
        self.core.submit.assert_not_called()
        approved = self.deliver(callback=confirm)
        self.assertEqual(self.work()["state"], "pending")
        self.assertIsNone(self.work()["body"])
        self.assertIsNone(self.work()["nonce"])
        self.assertEqual(self.work()["job"], JOB)
        self.restart()
        self.bot.handle(approved)
        self.deliver(callback=confirm)
        self.core.submit.assert_called_once()
        project, request = self.core.submit.call_args.args
        self.assertEqual(project, FIRST)
        self.assertIn("Проверь сцену Unreal", request)
        self.assertIn("unreal", request.lower())

    def test_replaced_cancelled_and_expired_buttons_are_inert(self):
        self.link()
        old = self.draft()
        new = self.draft("/task Проверь Blender")
        self.deliver(callback=old)
        self.deliver(callback=new.replace("go:", "no:"))
        self.deliver(callback=new)
        late = self.draft()
        self.now += 600
        self.deliver(callback=late)
        self.assertEqual([self.work(n)["state"] for n in (1, 2, 3)], ["cancelled", "cancelled", "expired"])
        for n in (1, 2, 3):
            self.assertIsNone(self.work(n)["nonce"])
            self.assertIsNone(self.work(n)["body"])
        self.core.submit.assert_not_called()

    def test_crash_during_submit_preserves_offset_and_never_resends(self):
        self.link()
        confirm = self.draft()
        approved = self.update(callback=confirm)
        self.core.submit.side_effect = SystemExit
        with self.assertRaises(SystemExit):
            self.bot.handle(approved)
        self.restart()
        self.assertGreater(self.bot.offset, approved["update_id"])
        self.assertEqual(self.work()["state"], "unknown")
        self.assertIsNone(self.work()["body"])
        self.bot.handle(approved)
        self.deliver(callback=confirm)
        self.bot.tick()
        self.core.submit.assert_called_once()
        self.core.result.assert_not_called()

    def test_duplicate_job_id_leaves_first_work_intact_and_second_unconfirmed(self):
        self.link()
        self.deliver(callback=self.draft("/task Чертёж"))
        second = self.draft("/task Сверь список")
        self.api.reset_mock()
        self.deliver(callback=second)
        self.assertEqual(self.work(1)["state"], "pending")
        self.assertEqual(self.work(1)["job"], JOB)
        self.assertEqual(self.work(2)["state"], "unknown")
        self.assertIsNone(self.work(2)["job"])
        self.assertIsNone(self.work(2)["body"])
        self.assertIsNone(self.work(2)["nonce"])
        self.assertIn("Передача не подтверждена", self.sent())
        self.assertNotIn(JOB, self.sent())
        self.restart()
        self.deliver(callback=second)
        self.assertEqual(self.core.submit.call_count, 2)
        self.core.result.return_value = {"status": "answered", "projectId": FIRST, "summary": "Чертёж готов"}
        self.now += 3
        self.bot.tick()
        self.core.result.assert_called_once_with(JOB)
        self.assertEqual(self.work(1)["summary"], "Чертёж готов")
        self.assertIsNone(self.work(2)["summary"])

    def test_unconfirmed_delivery_does_not_retry_or_claim_success(self):
        self.link()
        self.core.submit.side_effect = CoreError("Нет подтверждения")
        self.deliver(callback=self.draft())
        self.now += 300
        self.bot.tick()
        self.assertEqual(self.work()["state"], "unknown")
        self.assertIsNone(self.work()["job"])
        self.assertIsNone(self.work()["body"])
        self.core.submit.assert_called_once()

    def test_wrong_project_is_ignored_then_valid_result_is_saved_and_delivered(self):
        self.link()
        self.deliver(callback=self.draft())
        self.restart()
        self.core.result.side_effect = [
            {"status": "answered", "projectId": SECOND, "summary": "Чужой результат"},
            {"status": "answered", "projectId": FIRST, "summary": "Сцена проверена"},
        ]
        self.now += 2
        self.bot.tick()
        self.bot.flush()
        self.assertEqual(self.work()["state"], "pending")
        self.assertIsNone(self.work()["summary"])
        self.assertNotIn("Чужой результат", self.sent())
        self.now += 6
        self.bot.tick()
        self.restart()
        self.bot.flush()
        self.assertEqual(self.work()["state"], "answered")
        self.assertEqual(self.sent().count("Сцена проверена"), 1)
        self.assertTrue(all(call.args == (JOB,) for call in self.core.result.call_args_list))
        self.now += 7 * 86400 + 1
        self.bot.tick()
        self.assertIsNone(self.work()["summary"])
        self.core.submit.assert_called_once()

    def test_terminal_core_errors_end_polling(self):
        self.link()
        for n, state in enumerate(("error", "blocked", "interrupted"), 1):
            self.core.submit.return_value = f"{n:032x}"
            self.deliver(callback=self.draft())
            self.core.result.return_value = {"projectId": FIRST, "status": state, "summary": "Остановлено"}
            self.now += 2
            self.bot.tick()
            self.assertEqual(self.work(n)["state"], "failed", state)
        self.now += 300
        self.bot.tick()
        self.assertEqual(self.core.result.call_count, 3)

    def test_offline_core_and_waiting_timeout_do_not_duplicate_work(self):
        self.link()
        self.deliver(callback=self.draft())
        self.core.result.side_effect = CoreError("Нет связи")
        self.now += 30
        self.bot.tick()
        self.assertEqual(self.work()["state"], "waiting")
        self.now += 86400
        self.bot.tick()
        self.assertEqual(self.work()["state"], "unknown")
        self.core.submit.assert_called_once()

    def test_callback_acknowledgement_failure_does_not_repeat_or_lose_submission(self):
        self.link()
        self.api.answer.side_effect = TransportError(400)
        confirm = self.draft()
        self.deliver(callback=confirm)
        self.restart()
        self.deliver(callback=confirm)
        self.core.submit.assert_called_once()
        self.assertEqual(self.work()["state"], "pending")
        events = self.bot.db.execute("SELECT COUNT(*) FROM events WHERE kind='callback.ack_failed'").fetchone()
        self.assertEqual(events[0], 2)

    def test_expired_draft_is_not_delivered_after_outage(self):
        self.link()
        self.bot.handle(self.update("/task Проверить чертёж"))
        self.assertEqual(self.work()["state"], "draft")
        self.now += 600
        self.restart()
        self.bot.flush()
        self.api.send.assert_not_called()
        self.core.submit.assert_not_called()
        self.assertEqual(self.work()["state"], "expired")

    def test_outbox_respects_retry_delay_and_survives_restart(self):
        self.link()
        self.api.send.side_effect = [TransportError(429, 30), 1]
        self.bot.handle(self.update("/help"))
        with self.assertRaises(TransportError):
            self.bot.flush()
        self.restart()
        self.now += 29
        self.bot.flush()
        self.api.send.assert_called_once()
        self.now += 1
        self.bot.flush()
        self.bot.flush()
        self.assertEqual(self.api.send.call_count, 2)
        self.assertEqual(self.api.send.call_args_list[0], self.api.send.call_args_list[1])

    def test_input_secrets_are_rejected_without_storage_or_forwarding(self):
        self.link()
        samples = ["123456:" + "A" * 35, "1:" + "z" * 35, "sk-" + "x" * 24,
                   "Bearer " + "y" * 25, "пароль=" + "demo" * 6, "a9" * 32]
        for sample in samples:
            self.deliver("/task Проверь " + sample)
        self.assertIsNone(self.work())
        self.assertFalse(any(value in self.sent() for value in samples))
        self.assertFalse(any(value.encode() in self.path.read_bytes() for value in samples))
        self.core.submit.assert_not_called()

    def test_results_are_filtered_before_persistence_and_delivery(self):
        self.link()
        self.deliver(callback=self.draft())
        private = ["123456:" + "X" * 35, "Bearer " + "y" * 25, "a4" * 32, r"C:\Users\Example"]
        self.core.result.return_value = {
            "status": "answered", "projectId": FIRST, "summary": "Ответ " + "\n".join(private),
        }
        self.now += 2
        self.bot.tick()
        self.assertEqual(self.work()["state"], "answered")
        self.assertFalse(any(value in self.work()["summary"] for value in private))
        self.bot.flush()
        self.assertIn("Ответ", self.sent())
        self.assertFalse(any(value in self.sent() for value in private))


if __name__ == "__main__":
    unittest.main()
