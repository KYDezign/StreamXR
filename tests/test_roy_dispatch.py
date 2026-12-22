from unittest import TestCase
from unittest.mock import patch, Mock
from tests import test_roy_goals as fixture
from streamxr.roy import dispatch,goals
from streamxr.roy.core import CoreError
from streamxr.roy.executor import DispatchCancelled
import threading
import sqlite3


class Handoff(TestCase):
    def setUp(self):
        f=self.f=fixture.GoalTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.planner.plan.return_value=[fixture._ACTION]
        f.command()
        f.runner.tick()
        f.worker.result.return_value=fixture.receipt("готово",facts=["сверено"])

    def test_stop_after_selection_and_before_claim(self):
        f=self.f
        def interleave(step):
            f.command("/stop","1")
        with patch.object(goals.governance,"require_profiles",side_effect=interleave):
            f.runner.tick()
        f.worker.submit.assert_not_called()
        self.assertEqual(f.step()['state'],'ready')
        self.assertIsNone(dispatch.latest(f.db,1,1))

    def test_two_workers_claim_only_once(self):
        f=self.f
        row=f.goal()
        step=goals.governance.schedule(f.db,row)[0]
        barrier=threading.Barrier(2)
        results=[]
        def race():
            db=sqlite3.connect(f.path,timeout=4)
            db.row_factory=sqlite3.Row
            try:
                worker=goals.Runner(db,f.core,f.worker,f.planner,f.stop,clock=lambda:f.now)
                barrier.wait(timeout=4)
                results.append(bool(dispatch.claim(worker,row,step)))
            finally:
                db.close()
        threads=[threading.Thread(target=race) for _ in range(2)]
        for t in threads:t.start()
        for t in threads:t.join(6)
        self.assertEqual(sorted(results),[False,True])

    def test_stop_during_preparation_fences_publish_even_after_resume(self):
        f=self.f
        def interrupt(*args,can_submit):
            self.assertTrue(can_submit())
            f.command("/pause","1")
            self.assertFalse(can_submit.begin_publish())
            raise DispatchCancelled()
        f.worker.submit.side_effect=interrupt
        f.runner.tick()
        self.assertEqual(f.step()['attempts'],0)
        self.assertEqual(dispatch.latest(f.db,1,1)['phase'],'cancelled')
        self.assertEqual(f.goal()['state'],'paused')

    def test_stop_after_acceptance_waits_for_terminal_receipt(self):
        f=self.f
        f.runner.tick()
        f.command("/stop","1")
        self.assertEqual(f.goal()['state'],'stopping')
        f.worker.result.return_value={'status':'pending'}
        f.runner.tick()
        self.assertEqual(f.goal()['state'],'stopping')
        f.now+=5
        f.worker.result.return_value=fixture.receipt()
        f.runner.tick()
        self.assertEqual(f.goal()['state'],'stopped')
        f.worker.submit.assert_called_once()
        f.planner.review.assert_not_called()

    def test_stop_cannot_announce_success_when_receipt_is_lost(self):
        f=self.f
        f.runner.tick()
        f.command("/stop","1")
        f.now+=120
        f.runner.tick()
        self.assertEqual(f.goal()['state'],'unconfirmed')
        f.command("/resume","1")
        self.assertFalse(f.runner.tick())
        f.worker.submit.assert_called_once()

    @staticmethod
    def remote(project,body,step,context,*,can_submit):
        assert can_submit.begin_publish()
        return step['operation_id']

    def test_lost_http_response_after_dispatch_no_second_write(self):
        f=self.f
        def lost(*args,**kw):
            self.remote(*args,**kw)
            raise CoreError("timeout")
        f.worker.submit.side_effect=lost
        f.runner.tick()
        op=dispatch.latest(f.db,1,1)
        self.assertEqual(f.step()['state'],'unknown')
        self.assertEqual(f.step()['job'],op['operation_id'])
        f.restart()
        self.assertEqual(f.drive(),'done')
        f.worker.submit.assert_called_once()
        f.worker.result.assert_called_once_with("one",op["operation_id"],idempotency_key=op["idempotency_key"])
        saved=dispatch.latest(f.db,1,1)
        self.assertEqual(saved['phase'],'received')
        self.assertEqual(len(saved['receipt_hash']),64)

    def test_crash_before_ack_restores_only_receipt_poll(self):
        f=self.f
        def crash(*args,**kw):
            self.remote(*args,**kw)
            raise SystemExit
        f.worker.submit.side_effect=crash
        with self.assertRaises(SystemExit):
            f.runner.tick()
        op=dispatch.latest(f.db,1,1)
        f.restart()
        self.assertEqual(f.step()['job'],op['operation_id'])
        self.assertEqual(f.drive(),'done')
        f.worker.submit.assert_called_once()

    def test_timeout_without_editor_progress_and_explicit_reconciliation(self):
        f=self.f
        f.worker.submit.side_effect=self.remote
        start=f.now
        f.runner.tick()
        job=f.step()['job']
        f.worker.result.return_value={'status':'pending','state':'accepted','projectId':'one','progress':'active'}
        with patch.object(dispatch,'editor_progress',return_value=0):
            for delay in (30,60,90,120):
                f.now=start+delay
                f.runner.tick()
        self.assertEqual(f.messages().count('30 с'),1)
        self.assertEqual(f.step()['state'],'lost')
        self.assertEqual(f.goal()['state'],'blocked')
        f.worker.result.return_value=fixture.receipt('прочитано',facts=['факт'])
        f.command('/resume','1')
        self.assertEqual(f.drive(),'done')
        self.assertEqual(f.step()['job'],job)
        f.worker.submit.assert_called_once()

    def test_progress_extends_once_and_never_renews_from_poll(self):
        f=self.f
        f.worker.submit.side_effect=self.remote
        f.worker.result.return_value={'status':'pending','state':'accepted','projectId':'one'}
        start=f.now
        f.runner.tick()
        with patch.object(dispatch,'editor_progress',return_value=(start+70)*1000):
            for delay in (71,110,155):
                f.now=start+delay
                f.runner.tick()
                self.assertEqual(dispatch.latest(f.db,1,1)['lease_until'],start+190)
            f.now=start+190
            f.runner.tick()
        self.assertEqual(f.events().count('editor.progress'),1)
        self.assertEqual(f.step()['state'],'lost')
        f.worker.submit.assert_called_once()

    def test_old_lease_expires_even_when_project_offline(self):
        f=self.f
        f.runner.tick()
        f.selected=fixture._OTHER
        f.now+=120
        f.runner.tick()
        self.assertEqual(f.step()['state'],'lost')
        f.worker.submit.assert_called_once()
