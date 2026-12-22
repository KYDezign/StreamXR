"""Исправление проверенных чтений. Только временная SQLite и локальные подмены."""
import json
from unittest import TestCase
from unittest.mock import Mock, patch

from streamxr.roy import dispatch, governance, planning, practice, readback, roster
from streamxr.roy.executor import Executor
from tests import test_roy_governance as fixture


STATUS = {"work_type": "project_status", "task": "Проверь готовность проекта.",
          "criterion": "Указаны проект и версия.", "depends_on": []}
BACKLOG = {"work_type": "backlog", "task": "Перечисли открытые задачи.",
           "criterion": "Указаны номера и статусы.", "depends_on": []}
SUMMARY = {"work_type": "document", "task": "Сформулируй вывод.",
           "criterion": "Вывод опирается на проверенные данные.", "depends_on": [1]}
RETRY = {"verdict": "retry", "reason": "Добавь недостающие сведения."}
PASS = fixture.PASS


class GoalProgressTests(TestCase):
    def setUp(self):
        observe = readback.observe
        f = self.f = fixture.GovernanceTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        # Используем настоящую независимую проверку чтения на локальных данных.
        f.readback.side_effect = observe
        self.enterContext(patch.object(readback.time, "time", side_effect=lambda: f.now))
        f.core = f.runner.core = Mock(spec=["status", "backlog"])
        f.core.status.return_value = {"model": "fixture:1b", "ready": True, "actions": True,
                                      "project": "Демо", "version": "1", "provider": "local"}
        f.core.backlog.return_value = "B11 · открыта · Первая"
        f.worker.enabled_roles.return_value = set(roster.ROSTER)
        f.worker.kind.side_effect = Executor.kind
        f.worker.safe_retry.side_effect = Executor.safe_retry
        f.worker.result.return_value = self.status_receipt("Проект готов.")
        with f.db:
            f.db.execute("UPDATE goals SET body='Проверь проект и открытые задачи.'")

    @staticmethod
    def status_receipt(answer, version="1"):
        facts = f"sx_desktop · проект Демо · готов · версия {version} · local · модель fixture:1b"
        return {"projectId": "p", "status": "answered", "summary": answer, "evidence": [facts]}

    def run_ticks(self, count):
        for _ in range(count):
            self.f.tick()

    def test_only_native_planner_receives_verified_preferences_for_current_project(self):
        f = self.f
        f.runner.planner = planning
        preferences = {"project_status": "mcp-connectors"}
        with patch.object(practice, "preferences", return_value=preferences) as select, \
                patch.object(planning, "semantic_plan", wraps=planning.semantic_plan) as plan:
            f.plan(STATUS)
        select.assert_called_once_with(f.db, "p")
        self.assertEqual(plan.call_args.kwargs, {"preferences": preferences})
        self.assertNotEqual(f.records()[0]["role"], f.records()[0]["reviewer"])

    def test_no_preferences_preserves_planner_contract(self):
        f = self.f
        f.runner.planner = planning
        with patch.object(planning, "semantic_plan", wraps=planning.semantic_plan) as plan:
            f.plan(STATUS)
        self.assertEqual(plan.call_args.kwargs, {})

    def test_retry_rechecks_current_project_then_unlocks_dependent_summary(self):
        f = self.f
        f.plan(STATUS, SUMMARY)
        f.planner.review.side_effect = [RETRY, PASS, PASS, PASS]
        self.run_ticks(3)
        self.assertEqual((f.goal()["state"], f.records()[0]["state"]), ("active", "ready"))
        self.assertFalse(f.runner.tick())
        first = dispatch.latest(f.db, 1, 1)
        f.core.status.return_value["version"] = "2"
        f.worker.result.return_value = self.status_receipt("Проект Демо, версия 2.", "2")
        self.run_ticks(3)
        second = dispatch.latest(f.db, 1, 1)
        for key in ("operation_id", "idempotency_key", "job"):
            self.assertNotEqual(first[key], second[key])
        self.assertEqual(f.readback.call_count, 2)
        self.assertTrue(governance.verified(f.db, f.goal(), f.records()[0]))
        reviews = f.db.execute("SELECT attempt,verdict FROM roy_reviews WHERE seq=1 ORDER BY attempt")
        self.assertEqual([tuple(r) for r in reviews], [(1, "retry"), (2, "pass")])
        self.assertEqual(f.db.execute("SELECT COUNT(DISTINCT hash) FROM roy_readbacks").fetchone()[0], 2)
        f.worker.result.return_value = {"projectId": "p", "status": "answered", "summary": "Демо готов."}
        self.run_ticks(5)
        self.assertEqual(f.goal()["state"], "done")
        self.assertEqual([c.args[2]["seq"] for c in f.worker.submit.call_args_list], [1, 1, 2])
        retry = json.loads(f.worker.submit.call_args_list[1].args[3])
        self.assertEqual(retry["correction"], RETRY["reason"])
        self.assertEqual(retry["previous"], "Проект готов.")
        checked = json.loads(f.worker.submit.call_args.args[3])["verified"]
        self.assertEqual([s["answer"] for s in checked], ["Проект Демо, версия 2."])

    def test_final_feedback_can_correct_a_local_backlog_read(self):
        f = self.f
        f.plan(BACKLOG)
        f.worker.result.return_value = {"projectId": "p", "status": "answered", "summary": "B11",
                                        "evidence": ["list_tasks · открытые задачи, до восьми\nB11 · открыта · Первая"]}
        f.planner.review.side_effect = [PASS, RETRY, PASS, PASS]
        self.run_ticks(5)
        self.assertEqual((f.goal()["state"], f.goal()["phase"]), ("active", "steps"))
        f.worker.result.return_value["summary"] = "B11 · открыта"
        self.run_ticks(5)
        self.assertEqual(f.goal()["state"], "done")
        self.assertEqual(f.core.backlog.call_count, 2)
        self.assertEqual(f.worker.submit.call_count, 2)

    def test_no_retry_for_mutation_even_if_step_is_labelled_as_read(self):
        f = self.f
        f.plan(STATUS)
        self.run_ticks(2)
        with f.db:
            f.db.execute("UPDATE roy_operations SET side_effect_class='mutation'")
        f.planner.review.return_value = RETRY
        f.tick()
        self.assertEqual(f.goal()["state"], "blocked")
        f.worker.submit.assert_called_once()

    def test_failed_independent_check_never_reissues_the_step(self):
        f = self.f
        f.plan(STATUS)
        f.core.status.return_value["version"] = "3"
        self.run_ticks(3)
        self.assertEqual(f.goal()["state"], "blocked")
        f.worker.submit.assert_called_once()
        f.planner.review.assert_not_called()

    def test_correction_cannot_be_rerouted_to_a_write(self):
        f = self.f
        f.plan(STATUS)
        f.planner.review.return_value = RETRY
        self.run_ticks(3)
        self.assertEqual(f.records()[0]["state"], "ready")
        f.worker.safe_retry.side_effect = None
        f.worker.safe_retry.return_value = False
        f.tick()
        self.assertEqual(f.goal()["state"], "blocked")
        f.worker.submit.assert_called_once()

    def test_review_started_before_pause_cannot_trigger_rework_after_resume(self):
        f = self.f
        f.plan(STATUS)
        self.run_ticks(2)
        def pause_and_resume(*args):
            with f.db:
                dispatch.fence(f.db, 1)
                f.db.execute("UPDATE goals SET state='paused' WHERE id=1")
                f.db.execute("UPDATE goals SET state='active' WHERE id=1")
            return RETRY
        f.planner.review.side_effect = pause_and_resume
        f.tick()
        self.assertEqual(f.records()[0]["state"], "verifying")
        self.assertFalse(f.db.execute("SELECT 1 FROM roy_reviews").fetchone())
        f.planner.review.side_effect = None
        self.run_ticks(3)
        self.assertEqual(f.goal()["state"], "done")
        f.worker.submit.assert_called_once()

    def test_repeated_read_corrections_obey_the_attempt_limit(self):
        f = self.f
        f.plan(STATUS)
        f.planner.review.return_value = RETRY
        self.run_ticks(3 * dispatch.MAX_ATTEMPTS)
        self.assertEqual(f.goal()["state"], "blocked")
        self.assertEqual(f.worker.submit.call_count, dispatch.MAX_ATTEMPTS)
        self.assertFalse(f.runner.tick())

    def test_final_text_acceptance_revalidates_proof_before_completion(self):
        f = self.f
        f.plan(dict(SUMMARY, depends_on=[]))
        self.run_ticks(4)
        def lose_proof(*args):
            with f.db:
                f.db.execute("DELETE FROM roy_reviews")
            return PASS
        f.planner.review.side_effect = lose_proof
        f.tick()
        self.assertEqual(f.goal()["state"], "blocked")
        self.assertFalse(f.db.execute("SELECT 1 FROM goal_log WHERE event='final.pass'").fetchone())
        f.worker.submit.assert_called_once()
