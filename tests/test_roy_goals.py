"""Цели Роя. Два соединения с временной SQLite, ручные часы и подставные клиенты."""

import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import Mock

from streamxr.roy import goals
from streamxr.roy.bot import Roy
from streamxr.roy.core import CoreError
from streamxr.roy.executor import DispatchCancelled, Executor


_OWNER = 123
_PROJECT = "one"
_OTHER = "two"
_GOAL = "Вычисли 180-174 и объясни результат."
_FIRST = {"role": "verifier", "task": "Вычисли 180-174.", "criterion": "Указана разность."}
_SECOND = {"role": "office", "task": "Объясни вычисление.", "criterion": "Названы исходные числа."}
_ACTION = {"role": "coder", "task": "Измени файл отчёта.", "criterion": "Проверено содержимое файла."}
_PASS = {"verdict": "pass", "reason": "Совпадает с критерием."}
_RETRY = {"verdict": "retry", "reason": "Пересчитай разность."}
_BLOCKED = {"verdict": "blocked", "reason": "Недостаточно данных."}


def receipt(answer="6", project=_PROJECT, facts=None, status="answered"):
    return {"projectId": project, "status": status, "summary": answer, "evidence": facts or []}


class GoalTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.sqlite"
        self.now = 1_800_000_000
        self.stop = threading.Event()
        self.selected = _PROJECT
        self.api = Mock()
        self.core = Mock()
        self.core.projects.return_value = [{"id": _PROJECT, "name": "Первый"}, {"id": _OTHER, "name": "Второй"}]
        self.core.status.side_effect = self.status
        self.planner = Mock()
        self.planner.plan.return_value = [_FIRST]
        self.planner.review.return_value = _PASS
        self.worker = Mock()
        self.worker.kind = Executor.kind
        self.worker.safe_retry = Executor.safe_retry
        self.worker.submit.side_effect = [f"{i:032x}" for i in range(1, 21)]
        self.worker.result.return_value = receipt()
        self.open_db()
        self.addCleanup(self.close_db)
        with self.bot.db:
            self.bot.put("owner", _OWNER)
        self.permissions({_PROJECT: "submit"})

    def status(self, project_id=None):
        if project_id is not None and project_id != self.selected:
            raise CoreError("Выбран другой проект.")
        return {"ready": True, "actions": True, "project": "Первый" if self.selected == _PROJECT else "Второй",
                "model": "fixture:1b"}

    def open_db(self):
        self.bot = Roy(self.path, self.api, self.core, 456, clock=lambda: self.now)
        self.db = sqlite3.connect(self.path, timeout=1)
        self.db.row_factory = sqlite3.Row
        self.runner = goals.Runner(self.db, self.core, self.worker, self.planner, self.stop, clock=lambda: self.now)

    def close_db(self):
        self.db.close()
        self.bot.db.close()

    def restart(self):
        self.close_db()
        self.open_db()

    def permissions(self, rights):
        self.bot.set_permissions(rights)

    def command(self, cmd="/goal", arg=_GOAL):
        with self.bot.db:
            self.bot.route(f"{cmd} {arg}".strip())

    def goal(self, n=1):
        return self.db.execute("SELECT * FROM goals WHERE id=?", (n,)).fetchone()

    def step(self, seq=1):
        return self.db.execute("SELECT * FROM steps WHERE goal=1 AND seq=?", (seq,)).fetchone()

    def events(self):
        return [r[0] for r in self.db.execute("SELECT event FROM goal_log WHERE goal=1 ORDER BY rowid")]

    def messages(self):
        return "\n".join(r[0] for r in self.db.execute("SELECT body FROM outbox ORDER BY id"))

    def drive(self, limit=24):
        for _ in range(limit):
            goal = self.goal()
            if goal["state"] != "active":
                return goal["state"]
            self.now = max(self.now, goal["due"])
            self.assertTrue(self.runner.tick())
        self.fail(f"Цель не завершилась за {limit} шагов. События {self.events()}")

    def incoming(self, uid, text="", user=_OWNER, callback=None):
        sender = {"id": user, "is_bot": False}
        msg = {"text": text, "date": self.now, "chat": {"type": "private", "id": user}}
        if callback is not None:
            msg["from"] = {"id": 456, "is_bot": True}
            data = {"callback_query": {"id": str(uid), "message": msg, "from": sender, "data": callback}}
        else:
            data = {"message": {**msg, "from": sender}}
        self.bot.handle({"update_id": uid, **data})

    def test_private_owner_starts_without_draft_and_controls_via_callbacks(self):
        self.incoming(10, "/goal " + _GOAL, user=999)
        self.assertIsNone(self.goal())
        self.incoming(11, "/goal " + _GOAL)
        self.assertEqual(self.goal()["state"], "active")
        self.assertEqual(self.goal()["phase"], "plan")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM work").fetchone()[0], 0)
        self.incoming(11, "/goal Новая цель с повторным идентификатором обновления.")
        self.incoming(12, "Цель: " + _GOAL)
        self.assertIsNone(self.goal(2))
        self.incoming(13, user=999, callback="stop:1")
        self.assertEqual(self.goal()["state"], "active")
        for uid, action, state in [(14, "pause:1", "paused"), (15, "resume:1", "active"), (16, "stop:1", "stopped")]:
            self.incoming(uid, callback=action)
            self.assertEqual(self.goal()["state"], state)
        self.assertEqual(self.api.answer.call_count, 3)
        self.worker.submit.assert_not_called()
        self.api.send.assert_not_called()

    def test_long_owner_goal_preserves_tail(self):
        text="Проверь журнал. "*130+"Сверь итог."
        self.incoming(100,"/goal "+text)
        self.assertEqual(self.goal()["body"],text)

    def test_invalid_input_is_not_saved_as_goal_or_regular_task(self):
        for uid, text in enumerate(("/goal", "/goal " + "x" * 4401, "/goal " + "f" * 64), 100):
            self.incoming(uid, text)
        self.assertIsNone(self.goal())
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM work").fetchone()[0], 0)
        self.assertNotIn("f" * 64, self.messages())
        self.incoming(104, "Рой, цель — " + _GOAL)
        self.assertEqual(self.goal()["body"], _GOAL)

    def test_sequential_goal_includes_verified_context_and_final_check(self):
        self.planner.plan.return_value = [_FIRST, _SECOND]
        self.worker.result.side_effect = [receipt(), receipt("180 минус 174 равно 6.")]
        self.command()
        self.assertEqual(self.drive(), "done")
        self.assertEqual(self.worker.submit.call_count, 2)
        self.assertEqual(self.planner.review.call_count, 3)
        first, second = [call.args for call in self.worker.submit.call_args_list]
        self.assertEqual([first[2]["role"], second[2]["role"]], ["verifier", "office"])
        self.assertEqual(json.loads(first[3])["verified"], [])
        self.assertEqual(json.loads(second[3])["verified"], [{"task": _FIRST["task"], "answer": "6"}])
        final = self.planner.review.call_args.args
        self.assertEqual(final[0], _GOAL)
        self.assertIn("180 минус 174", final[2])
        self.assertEqual(self.events()[-1], "final.pass")
        self.assertFalse(self.runner.tick())
        self.command("/goals", "1")
        self.assertIn("180 минус 174", self.messages())
        self.api.send.assert_not_called()

    def test_text_review_receives_the_owner_constraints(self):
        request = "Только текст. Опиши план проверки с явным критерием."
        self.command(arg=request)
        self.assertEqual(self.drive(),"done")
        self.assertEqual(self.planner.review.call_args_list[0].args[0],request)

    def test_final_verdict_can_block_even_after_all_steps_pass(self):
        self.planner.review.side_effect = [_PASS, _BLOCKED]
        self.command()
        self.assertEqual(self.drive(), "blocked")
        self.assertEqual(self.step()["state"], "pass")
        self.assertNotIn("final.pass", self.events())
        self.assertIn("final.blocked", self.events())
        self.worker.submit.assert_called_once()

    def test_unverified_action_is_blocked_even_if_reviewer_returns_pass(self):
        self.planner.plan.return_value = [_ACTION]
        self.worker.result.return_value = receipt("Изменения внесены.")
        self.command()
        self.assertEqual(self.drive(), "blocked")
        self.assertEqual(self.step()["kind"], "action")
        self.assertNotEqual(self.step()["state"], "pass")
        self.assertNotIn("final.pass", self.events())
        self.worker.submit.assert_called_once()

    def test_evidence_reaches_both_checks_for_actions(self):
        self.planner.plan.return_value = [_ACTION]
        self.worker.result.return_value = receipt("Записано.", facts=["ID объекта 22", "Прочитано значение 6"])
        self.command()
        self.assertEqual(self.drive(), "done")
        self.assertEqual(self.planner.review.call_count, 2)
        for call in self.planner.review.call_args_list:
            self.assertEqual(call.args[1]["kind"], "action")
            self.assertEqual(call.args[3], "ID объекта 22\nПрочитано значение 6")

    def test_unsafe_action_is_not_replayed_on_retry_or_resume(self):
        self.planner.plan.return_value = [_ACTION]
        self.worker.result.return_value = receipt("Создано.", facts=["Чтение не подтвердило результат."])
        self.planner.review.return_value = _RETRY
        self.command()
        self.assertEqual(self.drive(), "blocked")
        self.command("/resume", "1")
        self.assertEqual(self.drive(), "blocked")
        self.worker.submit.assert_called_once()

    def test_final_feedback_reworks_last_safe_answer_without_repeating_action(self):
        self.planner.plan.return_value = [_FIRST, _SECOND, _ACTION]
        self.worker.result.side_effect = [receipt(), receipt("Кратко"), receipt("Записано", facts=["A1 = 6"]),
                                          receipt("180 минус 174 равно 6.")]
        self.planner.review.side_effect = [_PASS, _PASS, _PASS, _RETRY, _PASS, _PASS]
        self.command()
        self.assertEqual(self.drive(), "done")
        self.assertEqual([call.args[2]["seq"] for call in self.worker.submit.call_args_list], [1, 2, 3, 2])
        feedback = json.loads(self.worker.submit.call_args.args[3])
        self.assertEqual(feedback["previous"], "Кратко")
        self.assertIn(_RETRY["reason"], feedback["correction"])
        self.assertIn("180 минус 174", self.planner.review.call_args.args[2])

    def test_final_retries_are_bounded(self):
        self.planner.review.side_effect = [_PASS, _RETRY] * 3
        self.command()
        self.assertEqual(self.drive(), "blocked")
        self.assertEqual(self.worker.submit.call_count, 3)
        self.assertEqual(self.events().count("final.rework"), 2)

    def test_final_retry_for_action_only_stops_immediately(self):
        self.planner.plan.return_value = [_ACTION]
        self.worker.result.return_value = receipt("Изменено", facts=["A1 = 6"])
        self.planner.review.side_effect = [_PASS, _RETRY]
        self.command()
        self.assertEqual(self.drive(), "blocked")
        self.worker.submit.assert_called_once()

    def test_pre_dispatch_cancellation_is_recoverable_without_ambiguous_retry(self):
        self.planner.plan.return_value = [_ACTION]
        self.command()
        self.runner.tick()

        def before_submit(*args, can_submit):
            self.assertTrue(can_submit())
            interrupt()
            self.assertFalse(can_submit())
            raise DispatchCancelled()

        self.worker.submit.side_effect = before_submit
        for interrupt in (self.stop.set, lambda: self.command("/pause", "1"),
                          lambda: self.permissions({}), lambda: self.command("/stop", "1")):
            self.runner.tick()
            self.assertEqual(self.step()["state"], "ready")
            self.assertEqual(self.step()["attempts"], 0)
            self.assertIsNone(self.step()["job"])
            self.stop.clear()
            self.permissions({_PROJECT: "submit"})
            if self.goal()["state"] == "paused":
                self.command("/resume", "1")
        self.assertEqual(self.goal()["state"], "stopped")
        self.assertEqual(self.events().count("dispatch.cancelled"), 4)
        self.worker.result.assert_not_called()

    def test_safe_retry_has_feedback_and_backoff(self):
        self.planner.review.side_effect = [_RETRY, _PASS, _PASS]
        self.worker.result.side_effect = [receipt("5"), receipt("6")]
        self.command()
        for _ in range(4):
            self.runner.tick()
        self.assertEqual(self.step()["state"], "ready")
        self.assertGreater(self.goal()["due"], self.now)
        self.assertFalse(self.runner.tick())
        self.assertEqual(self.drive(), "done")
        self.assertEqual(self.worker.submit.call_count, 2)
        followup = json.loads(self.worker.submit.call_args.args[3])
        self.assertEqual(followup["previous"], "5")
        self.assertEqual(followup["correction"], _RETRY["reason"])

    def test_read_permission_is_insufficient_and_revocation_pauses(self):
        self.permissions({_PROJECT: "read"})
        with self.assertRaises(CoreError):
            self.command()
        self.assertIsNone(self.goal())
        self.permissions({_PROJECT: "submit"})
        self.command()
        self.runner.tick()
        self.permissions({_PROJECT: "read"})
        self.assertEqual(self.goal()["state"], "paused")
        self.assertIn("permission.revoked", self.events())
        with self.assertRaises(CoreError):
            self.command("/resume", "1")
        self.permissions({})
        self.command("/goals", "1")
        self.assertNotIn(_GOAL, self.messages())
        self.permissions({_PROJECT: "submit"})
        self.assertFalse(self.runner.tick())
        self.worker.submit.assert_not_called()
        self.command("/resume", "1")
        self.assertEqual(self.drive(), "done")

    def test_changed_owner_cannot_view_or_run_predecessors_goal(self):
        self.command()
        with self.bot.db:
            self.bot.put("owner", _OWNER + 1)
            self.bot.db.execute("DELETE FROM outbox")
        self.command("/goals", "1")
        self.assertNotIn(_GOAL, self.messages())
        self.runner.tick()
        self.assertEqual(self.goal()["state"], "paused")
        self.planner.plan.assert_not_called()

    def test_duplicates_and_ambiguous_controls(self):
        self.command()
        self.command()
        self.command("/pause", "1")
        self.command()
        self.assertIsNone(self.goal(2))
        self.command("/goal", "Отдельный вопрос.")
        self.command("/stop", "")
        self.assertEqual(self.goal()["state"], "paused")
        self.assertEqual(self.goal(2)["state"], "active")
        self.command("/stop", "№2")
        self.assertEqual(self.goal(2)["state"], "stopped")
        self.assertEqual(self.events().count("accepted"), 1)

    def test_pause_resume_and_stop_do_not_reissue_an_accepted_job(self):
        self.command()
        self.runner.tick()
        self.runner.tick()
        self.assertEqual(self.step()["state"], "pending")
        self.command("/pause", "1")
        self.assertFalse(self.runner.tick())
        self.worker.result.assert_not_called()
        self.command("/resume", "1")
        self.assertTrue(self.runner.tick())
        self.assertEqual(self.step()["state"], "verifying")
        self.command("/stop", "1")
        self.command("/resume", "1")
        self.assertEqual(self.goal()["state"], "stopped")
        self.assertFalse(self.runner.tick())
        self.planner.review.assert_not_called()
        self.worker.submit.assert_called_once()

    def test_pause_while_planner_is_running_prevents_dispatch(self):
        def pause(*_):
            self.assertFalse(self.db.in_transaction)
            self.command("/pause", "1")
            return [_ACTION]

        self.planner.plan.side_effect = pause
        self.command()
        self.runner.tick()
        self.assertEqual(self.goal()["state"], "paused")
        self.assertIsNone(self.step())
        self.worker.submit.assert_not_called()

    def test_switch_waits_for_original_project_and_ignores_foreign_receipt(self):
        self.permissions({_PROJECT: "submit", _OTHER: "submit"})
        self.command()
        self.runner.tick()
        self.selected = _OTHER
        self.runner.tick()
        self.worker.submit.assert_not_called()
        self.assertGreater(self.goal()["due"], self.now)
        self.selected = _PROJECT
        self.worker.result.return_value = receipt("Чужая сводка", project=_OTHER)
        self.assertEqual(self.drive(), "blocked")
        self.assertEqual(self.worker.submit.call_args.args[0], _PROJECT)
        self.assertNotIn("Чужая сводка", self.messages())
        self.assertFalse(self.step()["answer"])
        self.planner.review.assert_not_called()

    def test_crash_after_claim_never_reissues_an_unconfirmed_action(self):
        self.planner.plan.return_value = [_ACTION]
        self.worker.submit.side_effect = SystemExit
        self.command()
        self.runner.tick()
        with self.assertRaises(SystemExit):
            self.runner.tick()
        self.assertEqual(self.step()["state"], "sending")
        self.restart()
        self.assertEqual(self.goal()["state"], "blocked")
        self.command("/resume", "1")
        self.assertFalse(self.runner.tick())
        self.worker.submit.assert_called_once()

    def test_crash_after_job_receipt_resumes_polling_the_same_job(self):
        self.command()
        self.runner.tick()
        self.runner.tick()
        job = self.step()["job"]
        self.worker.result.side_effect = [{"status": "pending"}, receipt()]
        self.restart()
        self.assertEqual(self.drive(), "done")
        self.assertEqual([c.args for c in self.worker.result.call_args_list], [(_PROJECT, job)] * 2)
        self.worker.submit.assert_called_once()
        self.planner.plan.assert_called_once()

    def test_duplicate_job_cannot_certify_the_next_action(self):
        self.planner.plan.return_value = [_FIRST, _ACTION]
        self.worker.submit.side_effect = ["a" * 32] * 2
        self.command()
        self.assertEqual(self.drive(), "blocked")
        self.assertEqual(self.step(1)["state"], "pass")
        self.assertIsNone(self.step(2)["job"])
        self.worker.result.assert_called_once()

    def test_shutdown_before_dispatch_preserves_the_plan(self):
        self.command()
        self.runner.tick()
        self.stop.set()
        self.assertFalse(self.runner.tick())
        self.worker.submit.assert_not_called()
        self.assertEqual(self.step()["state"], "ready")

    def test_planner_failure_can_recover_without_leaking_diagnostics(self):
        self.planner.plan.side_effect = [ValueError("Внутренний сбой"), [_FIRST]]
        self.command()
        self.runner.tick()
        self.assertGreater(self.goal()["due"], self.now)
        self.assertNotIn("Внутренний сбой", self.messages())
        self.assertEqual(self.drive(), "done")
        self.worker.submit.assert_called_once()


if __name__ == "__main__":
    unittest.main()
