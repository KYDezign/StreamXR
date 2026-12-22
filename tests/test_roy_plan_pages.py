"""Multi-stage plans, receipt binding and recovery. Synthetic data only."""
from unittest import TestCase
from unittest.mock import Mock, patch
from pathlib import Path
import json
import sqlite3
import tempfile
import threading

from streamxr.roy import dispatch, goals, governance, planning
from tests import test_roy_governance as fixture


def page(start, size, remaining=""):
    return {"remaining":remaining, "steps":[
        {"work_type":"document", "task":f"Опиши пункт {start+i}.",
         "criterion":f"Есть вывод по пункту {start+i}.", "depends_on":[i] if i else []}
        for i in range(size)]}


class PlanPages(TestCase):
    def setUp(self):
        f=self.f=fixture.GovernanceTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.worker.submit.side_effect=[f"{n:032x}" for n in range(1,70)]
        f.worker.result.side_effect=lambda _,job: {
            "projectId":"p", "summary":f"Ответ {int(job,16)}", "status":"answered"}
        f.dialog.side_effect=[page(1,8,"Пункты 9 и 10."), page(9,2)]
        with f.db:
            f.db.execute("UPDATE goals SET body='Опиши 10 пунктов.'")

    def ticks(self, count):
        for _ in range(count):
            self.f.tick()

    def reopen(self):
        f=self.f
        directory=self.enterContext(tempfile.TemporaryDirectory())
        db=sqlite3.connect(Path(directory)/"test.db")
        self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        f.db.backup(db)
        goals.install(db)
        f.db=db
        f.runner=goals.Runner(db,f.core,f.worker,f.planner,threading.Event(),clock=lambda:f.now)

    def test_checkpoint_survives_crash_and_preserves_numbers_and_dependencies(self):
        f=self.f
        self.ticks(25)
        self.assertEqual(f.records().remaining,"Пункты 9 и 10.")
        self.reopen()
        f.tick()
        self.assertEqual(len(f.records()),10)
        self.assertEqual(f.records()[9]["depends_on"],list(range(1,10)))
        self.assertEqual(f.dialog.call_args.args[2]["completed"][-1]["answer"],"Ответ 8")
        self.reopen()
        self.ticks(8)
        self.assertEqual(f.goal()["state"],"done")
        self.assertEqual(f.worker.submit.call_count,10)
        self.assertEqual(f.planner.review.call_count,11)
        self.assertEqual(f.dialog.call_count,2)
        self.assertEqual(len(json.loads(f.worker.submit.call_args.args[3])["verified"]),9)
        self.assertNotEqual(dispatch.latest(f.db,1,1)["plan_revision"],
                            dispatch.latest(f.db,1,9)["plan_revision"])

    def test_altered_handoff_or_deleted_page_blocks_execution(self):
        f=self.f
        self.ticks(26)
        for sql in ("UPDATE steps SET answer='Иное' WHERE seq=3",
                    "UPDATE goals SET body='Иная цель'",
                    "UPDATE roy_plan_pages SET remaining='' WHERE skipped=0",
                    "DELETE FROM roy_plan_pages WHERE skipped=8",
                    "DELETE FROM goal_log WHERE event='planned.page'"):
            with self.subTest(sql=sql):
                f.db.execute(sql)
                with self.assertRaises(governance.InvalidBinding):
                    f.records()
                f.db.rollback()
        with f.db:
            f.db.execute("DELETE FROM roy_reviews WHERE seq=1")
        f.tick()
        self.assertEqual(f.goal()["state"],"blocked")
        self.assertEqual(f.worker.submit.call_count,8)

    def test_pause_resume_during_planning_discards_stale_page(self):
        f=self.f
        self.ticks(25)
        def fenced(*args):
            with f.db:
                dispatch.fence(f.db,1)
            return page(9,2)
        f.dialog.side_effect=fenced
        f.tick()
        self.assertEqual(len(f.records()),8)
        self.assertEqual(f.worker.submit.call_count,8)
        f.dialog.side_effect=[page(9,2)]
        f.tick()
        self.assertEqual(len(f.records()),10)

    def test_pending_continuation_can_never_report_success(self):
        f=self.f
        self.ticks(25)
        with f.db:
            f.db.execute("UPDATE goals SET phase='check'")
        f.tick()
        self.assertEqual(f.goal()["state"],"blocked")
        self.assertEqual(f.planner.review.call_count,8)

    def test_limit_with_unfinished_work_cannot_return_pass(self):
        f=self.f
        self.ticks(25)
        with patch.object(governance,"MAX_STEPS",8):
            f.tick()
        self.assertEqual(f.goal()["state"],"blocked")
        self.assertIn("Лимит",f.goal()["note"])
        self.assertEqual(f.planner.review.call_count,8)

    def test_missing_original_receipt_prevents_handoff(self):
        f=self.f
        self.ticks(25)
        with f.db:
            f.db.execute("UPDATE roy_operations SET receipt_hash=NULL WHERE seq=3")
        f.tick()
        self.assertEqual(f.goal()["state"],"blocked")
        self.assertEqual(f.dialog.call_count,1)
        self.assertEqual(f.worker.submit.call_count,8)

    def test_count_contradiction_blocks_even_with_valid_report_hash(self):
        f=self.f
        def actors(*args):
            record=f.observe_scene(*args)
            step=args[2]
            record.pop("hash")
            record.update(metric="actors",value=3)
            record["hash"]=goals.readback._hash([record,"p",step["job"],step["answer"],step["evidence"]])
            return record
        f.dialog.side_effect=[{"steps":[dict(fixture.SCENE)]}]
        f.worker.result.side_effect=None
        f.worker.result.return_value["summary"]="Уровень Example · акторов 30."
        f.readback.side_effect=actors
        self.ticks(4)
        self.assertEqual(f.goal()["state"],"blocked")
        f.planner.review.assert_not_called()
        f.worker.submit.assert_called_once()

    def test_second_page_accepts_independent_editor_readback(self):
        f=self.f
        f.dialog.side_effect=[page(1,8,"Узнай текущий уровень."),{"steps":[dict(fixture.SCENE)]}]
        self.ticks(26)
        f.worker.result.side_effect=None
        self.ticks(5)
        self.assertEqual(f.goal()["state"],"done")
        self.assertTrue(governance.verified(f.db,f.goal(),f.records()[-1]))
        f.readback.assert_called_once()

    def resume(self):
        f=self.f
        roy=Mock(owner=101,db=f.db,now=lambda:f.now)
        roy.rights.return_value={"p":"submit"}
        goals.command(roy,"/resume","1")

    def test_resume_rechecks_missing_observation_without_reissuing(self):
        f=self.f
        f.dialog.side_effect=[{"steps":[dict(fixture.SCENE)]}]
        f.worker.result.side_effect=None
        f.readback.side_effect=[None]
        self.ticks(4)
        self.assertEqual(f.goal()["state"],"blocked")
        self.assertFalse(f.db.execute("SELECT * FROM roy_experience").fetchone())
        self.reopen()
        f.readback.side_effect=f.observe_scene
        self.resume()
        self.ticks(3)
        self.assertEqual(f.goal()["state"],"done")
        f.worker.submit.assert_called_once()
        f.worker.result.assert_called_once()
        self.assertEqual(f.readback.call_count,2)
        self.assertTrue(governance.verified(f.db,f.goal(),f.records()[0]))
        self.assertEqual(tuple(f.db.execute("SELECT accepted,rejected FROM roy_experience").fetchone()),(1,0))
        detail=f.db.execute("SELECT detail FROM goal_log WHERE event='review.reopen_read'").fetchone()[0]
        self.assertEqual(json.loads(detail)["verdict"],"blocked")

    def test_resume_cannot_clear_a_review_with_a_measurement(self):
        f=self.f
        f.dialog.side_effect=[{"steps":[dict(fixture.SCENE)]}]
        f.worker.result.side_effect=None
        f.planner.review.return_value={"verdict":"blocked","reason":"Конфликт данных."}
        self.ticks(4)
        self.resume()
        self.assertEqual(f.db.execute("SELECT verdict FROM roy_reviews").fetchone()[0],"blocked")
        self.assertFalse(f.db.execute("SELECT 1 FROM goal_log WHERE event='review.reopen_read'").fetchone())
        f.worker.submit.assert_called_once()

    def test_resume_missing_readback_rejects_tampered_receipt(self):
        f=self.f
        f.dialog.side_effect=[{"steps":[dict(fixture.SCENE)]}]
        f.worker.result.side_effect=None
        f.readback.side_effect=[None]
        self.ticks(4)
        with f.db:
            f.db.execute("UPDATE steps SET answer='Иное'")
        self.resume()
        self.assertEqual(f.goal()["state"],"blocked")
        self.assertEqual(f.db.execute("SELECT verdict FROM roy_reviews").fetchone()[0],"blocked")
        f.worker.submit.assert_called_once()

    def test_planner_cannot_repeat_old_step_or_continue_partial_batch(self):
        f=self.f
        f.dialog.side_effect=[page(1,2,"Дальше"),page(1,8,"Остаток"),page(1,1)]
        enabled=f.worker.enabled_roles()
        with self.assertRaises(ValueError):
            planning.semantic_plan("Цель","fixture",enabled)
        self.ticks(25)
        with self.assertRaises(ValueError):
            planning.semantic_plan("Цель","fixture",enabled,remaining="Остаток",completed=f.records())

    def test_only_local_read_can_recover_after_crash_before_publishing(self):
        f=self.f
        f.tick()
        step=f.records()[0]
        op=dispatch.claim(f.runner,f.goal(),step)
        self.assertTrue(dispatch.live_claim(f.runner,op))
        self.reopen()
        self.assertEqual(f.records()[0]["state"],"ready")
        self.assertEqual(f.records()[0]["attempts"],1)
        self.assertFalse(dispatch.live_claim(f.runner,op))
        self.ticks(3)
        self.assertEqual(f.records()[0]["state"],"pass")
        self.assertEqual(f.records()[0]["attempts"],2)

    def test_proof_revoked_after_claim_prevents_publication(self):
        f=self.f
        self.ticks(4)
        op=dispatch.claim(f.runner,f.goal(),f.records()[1])
        self.assertTrue(dispatch.live_claim(f.runner,op))
        with f.db:
            f.db.execute("DELETE FROM roy_reviews")
        self.assertFalse(dispatch.publishing(f.runner,op))
