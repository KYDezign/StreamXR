"""Интеграция планирования, очереди и приёмки на изолированной SQLite."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from streamxr.roy import goals, governance, planning
from streamxr.roy.core import CoreError


SCENE = {"work_type": "unreal_scene", "task": "Проверь открытую сцену.",
         "criterion": "Указан фактический уровень.", "depends_on": []}
REPORT = {"work_type": "document", "task": "Подготовь краткое описание.",
          "criterion": "В тексте присутствует название уровня.", "depends_on": [1]}
PASS = {"verdict": "pass", "reason": "Критерий подтверждён."}
RETRY = {"verdict": "retry", "reason": "Исправь описание."}
JOB = "a" * 32
FACT = "ue_session · уровень /Game/Example"
ANSWER = "Открыт уровень Example."


class GovernanceTests(unittest.TestCase):
    def setUp(self):
        # require_profiles проверяет местный skills.json даже при подмене _agent.
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(Path(root).resolve())))
        db = self.db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
            INSERT INTO meta VALUES('owner','101'),('rights','{"p":"submit"}');
            CREATE TABLE outbox(id INTEGER PRIMARY KEY, owner INTEGER, body TEXT, buttons TEXT);
        """)
        goals.install(db)
        with db:
            db.execute("INSERT INTO goals(id,owner,project,title,body,created) VALUES(1,101,'p','Тест',?,1)",
                       ("Узнай уровень и опиши его.",))
        self.now = 1800000000
        self.core = Mock(spec=["status"])
        self.core.status.return_value = {"model": "fixture:1b", "ready": True, "actions": True}
        self.worker = Mock(spec=["enabled_roles", "kind", "safe_retry", "submit", "result"])
        self.worker.enabled_roles.return_value = {"roy", "unreal", "office", "verifier", "reviewer"}
        self.worker.kind.side_effect = lambda step: "action" if step["work_type"] == "unreal_scene" else "answer"
        self.worker.safe_retry.side_effect = lambda step: step["kind"] == "answer"
        self.worker.submit.side_effect = [JOB, "b" * 32, "c" * 32]
        self.worker.result.return_value = {"projectId": "p", "status": "answered",
                                           "summary": ANSWER, "evidence": [FACT]}
        self.planner = Mock(spec=["semantic_plan", "review"])
        self.planner.semantic_plan.side_effect = planning.semantic_plan
        self.planner.review.return_value = PASS
        self.dialog = self.enterContext(patch.object(planning, "_dialog"))
        self.agent = self.enterContext(patch("streamxr.roy.executor._agent", return_value=("fixture", "Методика")))
        self.enterContext(patch.object(goals.escalation, "request", return_value=False))
        # Отдельный синтетический источник. Журнал исполнителя не подтверждает сцену.
        self.scene_level = "/Game/Example"
        self.readback = self.enterContext(patch.object(goals.readback, "observe", side_effect=self.observe_scene))
        self.runner = goals.Runner(db, self.core, self.worker, self.planner, threading.Event(), clock=lambda: self.now)

    def observe_scene(self, core, project, step):
        self.assertIs(core,self.core)
        self.assertEqual((project,step["work_type"]),("p","unreal_scene"))
        self.assertEqual(step["state"],"verifying")
        if step["evidence"] != "ue_session · уровень " + self.scene_level:
            return None
        record = {"id":"d"*32, "source":"ue_session", "time":self.now, "quality":"verified",
                  "revision":hashlib.sha256(self.scene_level.encode()).hexdigest(),
                  "metric":"levels", "value":1, "unit":"1", "dimension":"count"}
        record["hash"] = goals.readback._hash([record,project,step["job"],step["answer"],step["evidence"]])
        return record

    def goal(self):
        return self.db.execute("SELECT * FROM goals WHERE id=1").fetchone()

    def records(self):
        return governance.schedule(self.db, self.goal())

    def tick(self):
        self.now = max(self.now, self.goal()["due"])
        self.assertTrue(self.runner.tick())

    def plan(self, *items):
        # semantic_plan enriches the returned dictionaries in place.
        self.dialog.return_value = {"steps": [dict(s) for s in (items or (SCENE, REPORT))]}
        self.tick()
        self.assertEqual(self.goal()["phase"], "steps")

    def reviewed_action(self):
        self.plan()
        self.tick()  # отправка
        self.tick()  # квитанция
        self.tick()  # независимый вердикт

    def test_graph_survives_reopen_and_contains_no_raw_goal_or_criteria(self):
        self.plan()
        raw, revision = self.db.execute("SELECT graph,revision FROM roy_plans WHERE goal=1").fetchone()
        self.assertEqual(hashlib.sha256(raw.encode()).hexdigest(), revision)
        for private in (SCENE["task"], SCENE["criterion"], self.goal()["body"]):
            self.assertNotIn(private, raw)
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        self.db.backup(db)
        goals.install(db)
        a, b = governance.schedule(db, self.goal())
        self.assertEqual((a["work_type"], a["role"], a["reviewer"], a["skill_id"]),
                         ("unreal_scene", "unreal", "verifier", "ue-scene"))
        self.assertRegex(a["skill_hash"], r"^[0-9a-f]{64}$")
        self.assertEqual(b["depends_on"], [1])
        self.assertNotEqual(b["role"], b["reviewer"])
        self.assertEqual(governance.choose([b, a])["seq"], 1)
        self.worker.submit.assert_not_called()

    def test_saved_plan_cannot_be_substituted_or_moved_between_projects(self):
        self.plan()
        with self.assertRaises(governance.InvalidBinding):
            governance.restore(self.db, dict(self.goal(), project="other"))
        self.db.execute("UPDATE roy_plans SET graph=graph||' '")
        self.tick()
        self.assertEqual(self.goal()["state"], "blocked")
        self.worker.submit.assert_not_called()

    def test_skill_revision_is_checked_even_after_graph_digest_is_recomputed(self):
        self.plan()
        graph = governance.restore(self.db, self.goal())
        graph["nodes"]["skill:ue-scene"]["sha256"] = "0"*64
        raw = json.dumps(graph, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        self.db.execute("UPDATE roy_plans SET graph=?,revision=?", (raw, hashlib.sha256(raw.encode()).hexdigest()))
        with self.assertRaises(governance.InvalidBinding):
            self.records()

    def test_step_binding_includes_task_criterion_kind_role_goal_and_completeness(self):
        self.plan()
        graph = governance.restore(self.db, self.goal())
        first = self.records()[0]
        for field, value in (("task", "Подмена"), ("criterion", "Иной критерий"), ("kind", "answer"),
                             ("role", "office"), ("goal", 2)):
            with self.subTest(field=field), self.assertRaises(governance.InvalidBinding):
                governance.resolve(graph, {**first, field: value})
        self.db.execute("DELETE FROM steps WHERE seq=2")
        with self.assertRaises(governance.InvalidBinding):
            self.records()

    def test_pending_call_takes_priority_over_unrelated_ready_work(self):
        self.plan(SCENE, dict(REPORT, depends_on=[]))
        self.tick()
        self.worker.result.return_value = {"status": "pending", "projectId": "", "summary": ""}
        self.tick()
        self.tick()
        self.assertEqual([s["state"] for s in self.records()], ["pending", "ready"])
        self.worker.submit.assert_called_once()
        self.planner.review.assert_not_called()

    def test_acceptance_binds_receipt_to_job_attempt_reviewer_and_proof(self):
        self.reviewed_action()
        first = self.records()[0]
        self.assertTrue(governance.verified(self.db, self.goal(), first))
        review = self.db.execute("SELECT * FROM roy_reviews").fetchone()
        self.assertEqual((review["source"], review["reviewer"], review["verdict"]), ("receipt", "verifier", "pass"))
        self.assertNotIn(FACT, str(dict(review)))
        for key, value in (("job", "d"*32), ("attempts", 9), ("reviewer", "reviewer"), ("evidence", "Подмена")):
            with self.subTest(field=key):
                self.assertFalse(governance.verified(self.db, self.goal(), {**first, key: value}))
        self.tick()
        context = json.loads(self.worker.submit.call_args.args[3])
        self.assertEqual(context["verified"], [{"task": SCENE["task"], "answer": ANSWER}])
        self.worker.result.return_value = {"projectId": "p", "status": "answered",
                                           "summary": "Описание уровня Example.", "evidence": []}
        self.tick()
        self.tick()
        self.tick()
        self.tick()
        self.assertEqual(self.goal()["state"], "done")
        self.assertEqual(self.db.execute("SELECT source FROM roy_reviews WHERE seq=2").fetchone()[0], "answer")

    def test_reviewer_receives_observation_bound_to_operation(self):
        self.reviewed_action()
        self.readback.assert_called_once()
        saved = self.db.execute("""SELECT b.*,o.job FROM roy_readbacks b
                                  JOIN roy_operations o USING(operation_id)""").fetchone()
        self.assertEqual(saved["job"],JOB)
        self.assertEqual(json.loads(saved["observation"])["hash"],saved["hash"])
        self.assertIn(saved["hash"],self.planner.review.call_args.args[3])
        self.assertNotIn(FACT, saved["observation"])
        for table, field in (("roy_readbacks","hash"),("roy_readbacks","observation_id"),
                             ("roy_operations","receipt_hash"),("roy_operations","operation_id"),
                             ("steps","answer")):
            with self.subTest(field=field):
                self.db.execute("SAVEPOINT change")
                self.db.execute(f"UPDATE {table} SET {field}='other'")
                self.assertFalse(governance.verified(self.db,self.goal(),self.records()[0]))
                self.db.execute("ROLLBACK TO change")
                self.db.execute("RELEASE change")
        self.db.execute("DELETE FROM roy_readbacks")
        self.tick()
        self.assertEqual(self.goal()["state"],"blocked")
        self.worker.submit.assert_called_once()

    def test_same_report_different_actual_level_blocks_without_resubmitting(self):
        self.scene_level = "/Game/Different"
        self.worker.safe_retry.return_value = True
        self.reviewed_action()
        self.assertEqual(self.goal()["state"],"blocked")
        self.planner.review.assert_not_called()
        self.assertFalse(governance.verified(self.db,self.goal(),self.records()[0]))
        self.worker.submit.assert_called_once()
        self.assertEqual(self.db.execute("SELECT verdict FROM roy_reviews").fetchone()[0],"blocked")

    def test_receipt_substitution_before_review_blocks_without_read(self):
        self.plan()
        self.tick()
        self.tick()
        self.db.execute("UPDATE steps SET answer='Подмена' WHERE seq=1")
        self.tick()
        self.assertEqual(self.goal()["state"],"blocked")
        self.readback.assert_not_called()
        self.planner.review.assert_not_called()

    def test_fake_hash_cannot_unlock_action(self):
        def stale(core, project, step):
            value = self.observe_scene(core,project,step)
            value["hash"] = "0"*64
            return value
        self.readback.side_effect = stale
        self.reviewed_action()
        self.assertEqual(self.goal()["state"],"blocked")
        self.planner.review.assert_not_called()
        self.worker.submit.assert_called_once()

    def test_unmodified_observation_from_before_receipt_blocks(self):
        def old_snapshot(core, project, step):
            value = self.observe_scene(core,project,step)
            value.pop("hash")
            value["time"] = 1
            value["hash"] = goals.readback._hash([value,project,step["job"],step["answer"],step["evidence"]])
            return value
        self.readback.side_effect = old_snapshot
        self.reviewed_action()
        self.assertEqual(self.goal()["state"],"blocked")
        self.planner.review.assert_not_called()

    def test_final_review_cannot_pass_after_observation_is_removed(self):
        self.plan(SCENE)
        for _ in range(4):
            self.tick()
        self.assertEqual(self.goal()["phase"],"check")
        def changed(*args):
            with self.db:
                self.db.execute("DELETE FROM roy_readbacks")
            return PASS
        self.planner.review.side_effect = changed
        self.tick()
        self.assertEqual(self.goal()["state"],"blocked")
        self.worker.submit.assert_called_once()

    def test_unrelated_step_receives_no_context_from_the_preceding_task(self):
        self.plan(SCENE, dict(REPORT, depends_on=[]))
        for _ in range(4):
            self.tick()
        self.assertEqual(json.loads(self.worker.submit.call_args.args[3])["verified"], [])

    def test_pass_flag_without_bound_review_cannot_unlock_the_next_step(self):
        self.plan()
        self.db.execute("UPDATE steps SET state='pass',answer=?,evidence=? WHERE seq=1", (ANSWER, FACT))
        self.tick()
        self.assertEqual(self.goal()["state"], "blocked")
        self.worker.submit.assert_not_called()

    def test_missing_receipt_facts_override_optimistic_review(self):
        self.worker.result.return_value["evidence"] = []
        self.reviewed_action()
        self.assertEqual(self.goal()["state"], "blocked")
        self.assertFalse(governance.verified(self.db, self.goal(), self.records()[0]))
        self.assertEqual(self.db.execute("SELECT verdict FROM roy_reviews").fetchone()[0], "blocked")
        self.worker.submit.assert_called_once()

    def test_foreign_receipt_is_not_recorded_or_reviewed(self):
        self.plan()
        self.tick()
        self.worker.result.return_value["projectId"] = "q"
        self.tick()
        self.assertEqual(self.goal()["state"], "blocked")
        self.planner.review.assert_not_called()
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM roy_reviews").fetchone()[0], 0)
        self.assertEqual(self.records()[0]["answer"], "")

    def test_retry_cannot_redispatch_an_action(self):
        self.planner.review.return_value = RETRY
        self.reviewed_action()
        self.assertEqual(self.goal()["state"], "blocked")
        self.assertEqual(self.db.execute("SELECT verdict FROM roy_reviews").fetchone()[0], "retry")
        self.worker.submit.assert_called_once()
        self.assertFalse(governance.verified(self.db, self.goal(), self.records()[0]))

    def test_safe_correction_keeps_rejection_and_the_new_verdict_separate(self):
        self.plan(dict(REPORT, depends_on=[]))
        self.planner.review.side_effect = [RETRY, PASS]
        for _ in range(6):
            self.tick()
        rows = self.db.execute("SELECT attempt,job,verdict FROM roy_reviews ORDER BY attempt").fetchall()
        self.assertEqual([tuple(r) for r in rows], [(1, JOB, "retry"), (2, "b"*32, "pass")])
        self.assertEqual(json.loads(self.worker.submit.call_args.args[3])["correction"], RETRY["reason"])
        self.assertTrue(governance.verified(self.db, self.goal(), self.records()[0]))
        self.assertEqual(tuple(self.db.execute("SELECT accepted,rejected FROM roy_experience").fetchone()), (1, 1))

    def test_unavailable_reviewer_and_self_review_prevent_dispatch(self):
        self.plan()
        with self.assertRaises(governance.InvalidBinding):
            governance.require_profiles(dict(self.records()[0], reviewer="unreal"))
        def unavailable(key):
            if key == "verifier":
                raise CoreError("Профиль отключён.")
            return key, "Методика"
        self.agent.side_effect = unavailable
        self.tick()
        self.assertEqual(self.goal()["state"], "blocked")
        self.worker.submit.assert_not_called()

    def test_revocation_after_planning_prevents_dispatch(self):
        self.plan()
        self.db.execute("""UPDATE meta SET v='{"p":"read"}' WHERE k='rights'""")
        self.tick()
        self.assertEqual(self.goal()["state"], "paused")
        self.worker.submit.assert_not_called()

    def test_final_verdict_needs_a_matching_review_of_every_step(self):
        self.plan(SCENE)
        for _ in range(4):
            self.tick()
        self.assertEqual(self.goal()["phase"], "check")
        self.db.execute("UPDATE steps SET evidence='Изменённый результат'")
        self.tick()
        self.assertEqual(self.goal()["state"], "blocked")
        self.planner.review.assert_called_once()
