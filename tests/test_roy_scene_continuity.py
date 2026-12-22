"""Продолжение поручений и повторы MCP. Вся очередь в памяти, внешние вызовы подменены."""
import json
import sqlite3
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from streamxr.roy import brain, brain_mcp, dispatch, executor, goals, scene_layout
from streamxr.roy import scene_order as order, scene_plan as plan, scene_worker as worker


QWEN = dict(provider="qwen", model="qwen4-max", effort="xhigh")


class SceneContinuity(unittest.TestCase):
    def setUp(self):
        db = self.db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
            INSERT INTO meta VALUES('owner','7'),('rights','{"sample":"submit"}');
            CREATE TABLE outbox(id INTEGER PRIMARY KEY, owner INTEGER, body TEXT, buttons TEXT, due INTEGER);
        """)
        goals.install(db)
        brain.install(db)
        order.install(db)
        with db:
            db.execute("INSERT INTO roy_brain VALUES(7,'qwen','qwen4-max','xhigh',1,0)")
        self.core = Mock()
        self.core.status.return_value = dict(ready=True, actions=True, project="Sample")
        self.now = 100
        self.runner = goals.Runner(db, self.core, Mock(), Mock(), Event(), clock=lambda: self.now)
        self.enterContext(patch.object(executor, "_agent"))
        self.output = self.enterContext(patch.object(order, "output"))
        self.output.return_value.is_dir.return_value = True
        self.output.return_value.exists.return_value = False
        self.call = self.enterContext(patch.object(brain_mcp, "call", return_value={"value": "ok"}))
        # Выполняем реальную проверку полномочий по обе стороны запроса, без расчёта сцены.
        self.enterContext(patch.object(scene_layout, "arrange",
            side_effect=lambda *_: plan.request("Test", {}, {"value": 8})))

    def goal(self, n):
        return self.db.execute("SELECT * FROM goals WHERE id=?", (n,)).fetchone()

    def state(self, n):
        return json.loads(worker.entry(self.db, n)["state_json"])

    def seed(self, stage="done", *, audit=False, bound=True):
        cfg = dict(id="original", project="sample", title="Sample", audit=audit)
        if bound:
            cfg.update(selected_mcp=True, model_profile=brain.snapshot(self.db))
        else:
            cfg.update(public_qwen_xhigh=True)
        data = {"attempt": 0}
        if stage == "done":
            data.update(attempt=2, sources=[{"id": "sample"}])
            if audit:
                data["report"] = {"score": 5}
            else:
                data["build"] = {"hashes": {"sample": "a" * 64}, "temporary": True}
        raw = json.dumps(cfg)
        with self.db:
            n = self.db.execute("""INSERT INTO goals(owner,project,title,body,created,state)
                VALUES(7,'sample','Sample','Test',1,?)""",
                ("done" if stage == "done" else "active",)).lastrowid
            self.db.execute("""INSERT INTO roy_scene_jobs(goal,config,binding,stage,state_json)
                VALUES(?,?,?,?,?)""", (n, raw, order.binding(self.goal(n), raw), stage, json.dumps(data)))
        return n

    def revise(self, n):
        return order.revise(self.db, self.core, n, "sample")

    def change_profile(self):
        with self.db:
            self.db.execute("""UPDATE roy_brain SET provider='codex', model='fixture',
                effort='high', revision=revision+1 WHERE owner=7""")

    def test_revision_is_unique_and_keeps_parent_and_profile_immutable(self):
        for audit in (True, False):
            with self.subTest(audit=audit):
                n = self.seed(audit=audit)
                original = dict(worker.entry(self.db, n))
                child = self.revise(n)
                self.assertNotEqual(n, child)
                self.assertEqual(self.revise(n), child)
                self.assertEqual(dict(worker.entry(self.db, n)), original)
                self.assertEqual(self.goal(n)["state"], "done")
                row = worker.entry(self.db, child)
                self.assertEqual((row["stage"], self.goal(child)["state"]), ("revisit", "active"))
                cfg = json.loads(row["config"])
                self.assertEqual(cfg.pop("parent"), n)
                self.assertNotEqual(cfg["id"], "original")
                self.assertEqual(dict(cfg, id="original"), json.loads(original["config"]))
                self.assertEqual(row["binding"], order.binding(self.goal(child), row["config"]))
                expected = dict(attempt=0, sources=[{"id": "sample"}])
                if audit:
                    expected["previous_report"] = {"score": 5}
                else:
                    expected["previous_render"] = {"sample": "a" * 64}
                self.assertEqual(self.state(child), expected)
                self.assertEqual(self.db.execute("""SELECT count(*) FROM goal_log
                    WHERE goal=? AND event='scene.followup'""", (child,)).fetchone()[0], 1)
        self.call.assert_not_called()

    def test_revision_rejects_reselected_profile_and_changed_permissions(self):
        n = self.seed()
        with self.db:
            self.db.execute("UPDATE roy_brain SET revision=revision+1")
        with self.assertRaises(ValueError):
            self.revise(n)
        n = self.seed()
        with self.db:
            self.db.execute("UPDATE meta SET v='{}' WHERE k='rights'")
        with self.assertRaises(PermissionError):
            self.revise(n)
        self.output.assert_not_called()
        self.assertEqual(self.db.execute("SELECT count(*) FROM goals").fetchone()[0], 2)

    def test_repeated_revision_does_not_restart_a_cancelled_child(self):
        parent = self.seed()
        child = self.revise(parent)
        with self.db:
            self.db.execute("UPDATE goals SET state='stopped' WHERE id=?", (child,))
        self.assertEqual(self.revise(parent), child)
        self.assertEqual(self.goal(child)["state"], "stopped")
        self.assertFalse(self.runner.tick())
        self.assertEqual(self.db.execute("SELECT count(*) FROM roy_scene_jobs").fetchone()[0], 2)

    def test_profile_change_blocks_bound_job_before_dispatch(self):
        n = self.seed("layout")
        self.change_profile()
        self.assertTrue(self.runner.tick())
        self.assertEqual(self.goal(n)["state"], "blocked")
        self.assertFalse(self.runner.tick())
        self.call.assert_not_called()

    def test_explicit_qwen_is_independent_of_unrelated_default(self):
        n = self.seed("layout", bound=False)
        self.change_profile()
        self.assertTrue(self.runner.tick())
        self.call.assert_called_once()
        args = self.call.call_args.args[0]
        self.assertEqual({key: args[key] for key in QWEN}, QWEN)
        self.assertEqual(worker.entry(self.db, n)["stage"], "build")
        self.assertEqual(self.state(n)["layout"], {"value": "ok"})
        with self.assertRaises(RuntimeError):
            plan.current_model()

    def test_profile_change_during_inference_discards_late_result(self):
        n = self.seed("layout")
        self.call.side_effect = lambda _: self.change_profile() or {"value": "late"}
        self.assertTrue(self.runner.tick())
        self.assertEqual(self.state(n), {"attempt": 0})
        self.assertIsNone(worker.entry(self.db, n)["token"])
        self.assertTrue(self.runner.tick())
        self.assertEqual(self.goal(n)["state"], "blocked")
        self.call.assert_called_once()

    def test_stop_during_inference_prevents_commit_retry_and_revision(self):
        n = self.seed("layout")
        roy = SimpleNamespace(db=self.db, owner=7, core=self.core, queue=Mock(),
                              rights=lambda: {"sample": "submit"})

        def stop(_):
            goals.command(roy, "/stop", str(n))
            return {"value": "late"}

        self.call.side_effect = stop
        self.assertTrue(self.runner.tick())
        self.assertEqual(dispatch.epoch(self.db, n), 1)
        self.assertEqual(self.goal(n)["state"], "stopped")
        job = worker.entry(self.db, n)
        self.assertEqual((job["stage"], job["token"], job["lease"]), ("layout", None, 0))
        self.assertEqual(self.state(n), {"attempt": 0})
        with self.assertRaises(PermissionError):
            order.recover(self.db, self.core, n, "sample")
        with self.assertRaises(PermissionError):
            self.revise(n)
        self.assertFalse(self.runner.tick())
        self.call.assert_called_once()

    def test_mcp_validation_and_catalog_failures_do_not_retry(self):
        for phase in ("validation", "catalog"):
            with self.subTest(phase=phase):
                n = self.seed("layout")
                self.call.reset_mock()
                self.call.side_effect = brain_mcp.CallError(phase)
                self.assertTrue(self.runner.tick())
                self.assertEqual(self.goal(n)["state"], "blocked")
                self.now += 3600
                self.assertFalse(self.runner.tick())
                self.call.assert_called_once()

    def test_timeout_then_success_preserves_choice_and_clears_retry_state(self):
        n = self.seed("layout")
        self.call.side_effect = [brain_mcp.CallError("timeout"), {"value": "ok"}]
        self.assertTrue(self.runner.tick())
        self.assertEqual(self.state(n), {"attempt": 1})
        self.now = self.goal(n)["due"]
        self.assertTrue(self.runner.tick())
        self.assertEqual(self.call.call_count, 2)
        for request in self.call.call_args_list:
            self.assertEqual({key: request.args[0][key] for key in QWEN}, QWEN)
        self.assertEqual(worker.entry(self.db, n)["stage"], "build")
        self.assertEqual(self.state(n), {"attempt": 0, "layout": {"value": "ok"}})
        self.assertEqual(self.goal(n)["due"], 0)

    def test_recoverable_mcp_errors_retry_with_bounded_delays(self):
        for phase in ("timeout", "provider", "receipt", "schema"):
            with self.subTest(phase=phase):
                n = self.seed("layout")
                self.call.reset_mock()
                self.call.side_effect = brain_mcp.CallError(phase)
                for attempt, delay in enumerate((10, 30, 90), 1):
                    self.assertTrue(self.runner.tick())
                    self.assertEqual(self.goal(n)["due"], self.now + delay)
                    self.assertEqual(self.state(n)["attempt"], attempt)
                    self.assertIsNone(worker.entry(self.db, n)["token"])
                    self.now += delay - 1
                    self.assertFalse(self.runner.tick())
                    self.now += 1
                self.assertTrue(self.runner.tick())
                self.assertEqual(self.goal(n)["state"], "blocked")
                self.now += 3600
                self.assertFalse(self.runner.tick())
                self.assertEqual(self.call.call_count, 4)
