"""Telegram-to-goal coordination with a temporary store, fake clock and no providers."""
import json
import os
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from streamxr.roy import core, executor, goals, governance, planning
from tests import test_roy_goals as fixture


class CoordinationTests(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=root))
        self.enterContext(patch.object(goals.escalation, "request", return_value=False))
        f = self.f = fixture.GoalTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.assertIs(core.Core.supports_goal_plans, True)
        f.core.supports_goal_plans = core.Core.supports_goal_plans
        f.core.submit.side_effect = AssertionError("Unexpected direct submission")

    def draft(self, body=fixture._GOAL):
        f = self.f
        f.incoming(10, "/task " + body)
        row = f.db.execute("SELECT * FROM work WHERE state='draft'").fetchone()
        self.assertEqual((row["role"], row["body"]), ("roy", body))
        buttons = f.db.execute("SELECT buttons FROM outbox ORDER BY id DESC LIMIT 1").fetchone()[0]
        callback = json.loads(buttons)[0][0][1]
        self.assertEqual(callback, "go:" + row["nonce"])
        return callback

    def last(self):
        return self.f.db.execute("SELECT body FROM outbox ORDER BY id DESC LIMIT 1").fetchone()[0]

    def test_equal_deadline_goals_all_advance_before_first_one_can_finish(self):
        f = self.f
        bodies = [f"Вычисли 180-174. Пример {i}." for i in range(4)]
        for body in bodies:
            f.command("/goal", body)
        with f.db:
            f.db.execute("UPDATE goals SET due=? WHERE id=2", (f.now + 15,))
        ready = [bodies[i] for i in (0, 2, 3)]
        for _ in ready:
            self.assertTrue(f.runner.tick())
        self.assertEqual([c.args[0] for c in f.planner.plan.call_args_list], ready)
        # All three now have exactly the same due time, including after each tick.
        for _ in ready:
            self.assertTrue(f.runner.tick())
        self.assertEqual([c.args[1] for c in f.worker.submit.call_args_list], ready)
        f.worker.result.assert_not_called()
        self.assertEqual(f.goal(2)["phase"], "plan")
        f.now += 15
        for _ in bodies:
            self.assertTrue(f.runner.tick())
        self.assertEqual(f.goal(2)["phase"], "steps")
        self.assertEqual(f.worker.result.call_count, 3)

    def test_confirm_once_then_show_checked_result_by_original_task_number(self):
        f = self.f
        button = self.draft()
        f.incoming(11, user=999, callback=button)
        self.assertIsNone(f.goal())
        f.incoming(12, callback=button)
        f.incoming(13, callback=button)
        self.assertEqual(f.goal()["body"], fixture._GOAL)
        self.assertIsNone(f.goal(2))
        self.assertEqual(tuple(f.db.execute("SELECT n,goal FROM roy_task_goals").fetchone()), (1, 1))
        row = f.db.execute("SELECT state,body,nonce,operation_id FROM work WHERE n=1").fetchone()
        self.assertEqual(tuple(row), ("planned", None, None, None))
        f.worker.submit.assert_not_called()
        self.assertEqual(f.drive(), "done")
        f.incoming(14, "/result 1")
        self.assertIn("Проверено", self.last())
        self.assertIn(fixture._FIRST["task"], self.last())
        self.assertIn("\n6", self.last())
        f.worker.submit.assert_called_once()
        f.core.submit.assert_not_called()
        f.core.result.assert_not_called()

    def test_result_and_stop_use_link_not_coinciding_goal_number(self):
        f = self.f
        f.command("/goal", "Отдельная цель.")
        button = self.draft()
        f.incoming(11, callback=button)
        f.incoming(12, "/result 1")
        self.assertIn("Цель №2", self.last())
        self.assertIn(fixture._GOAL, self.last())
        f.incoming(13, "/stop task 1")
        self.assertEqual(f.goal(2)["state"], "stopped")
        self.assertEqual(f.goal(1)["state"], "active")
        f.incoming(14, "/result 1")
        self.assertIn("Остановлена", self.last())
        self.assertTrue(f.runner.tick())
        f.planner.plan.assert_called_once()
        self.assertEqual(f.planner.plan.call_args.args[0], "Отдельная цель.")
        f.worker.submit.assert_not_called()

    def test_project_change_between_confirm_and_enqueue_does_not_redirect(self):
        f = self.f
        f.permissions({"one": "submit", "two": "submit"})
        button = self.draft()
        initial = f.status()
        changed = dict(initial, project="Второй")
        f.core.status.side_effect = [initial, changed]
        f.incoming(11, callback=button)
        self.assertIn("Сменился проект", self.last())
        self.assertIsNone(f.goal())
        self.assertFalse(f.db.execute("SELECT 1 FROM roy_task_goals").fetchone())
        self.assertFalse(f.runner.tick())
        f.core.submit.assert_not_called()

    def test_disabled_method_absent_from_catalog_and_rejected_even_if_returned(self):
        f = self.f
        f.runner.planner = planning
        f.runner.executor = executor.Executor(f.core)
        self.enterContext(patch.object(executor, "_agent", return_value=("fixture", "method")))
        self.enterContext(patch.object(executor, "_read", return_value='[{"id":"ue-scene","enabled":false}]'))
        dialog = self.enterContext(patch.object(planning, "_dialog", return_value={"steps": [
            dict(work_type="unreal_scene", task="Проверь уровень.", criterion="Указано имя.", depends_on=[])
        ], "remaining": ""}))
        f.command("/goal", "Проверь уровень в редакторе.")
        self.assertTrue(f.runner.tick())
        dialog.assert_called_once()
        _, prompt, _, schema, _ = dialog.call_args.args
        options = schema["properties"]["steps"]["items"]["properties"]["work_type"]["enum"]
        self.assertNotIn("ue-scene", prompt)
        self.assertNotIn("unreal_scene", prompt)
        self.assertNotIn("unreal_scene", options)
        self.assertIn("blender_model", options)
        self.assertEqual(f.goal()["state"], "blocked")
        self.assertIsNone(f.step())
        self.assertIsNone(governance.restore(f.db, f.goal()))
        f.core.submit.assert_not_called()
