"""Replay the exact queue guard SQL against two isolated desktop/worker connections."""
from pathlib import Path
import re
import sqlite3
import unittest

from streamxr.roy import dispatch
from tests import test_roy_dispatch


class EditorGuard(unittest.TestCase):
    def setUp(self):
        helper = test_roy_dispatch.Handoff()
        helper.setUp()
        self.addCleanup(helper.doCleanups)
        self.f = helper.f
        self.f.worker.submit.side_effect = helper.remote
        source = (Path(__file__).resolve().parents[1] / "frontend/src-tauri/src/roy_editor_guard.rs")
        self.sql = re.search(r'const CHECK: &str = r#"(.*?)"#;', source.read_text(encoding="utf-8"), re.S)[1]
        self.f.runner.tick()
        self.operation = self.f.step()["job"]
        self.assertTrue(self.allowed())

    def allowed(self, project="one", operation=None):
        db = sqlite3.connect(self.f.path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            return bool(db.execute(self.sql, (operation or self.operation, project, self.f.now)).fetchone()[0])
        finally:
            db.close()

    def test_stop_during_queue_wait(self):
        self.f.command("/stop","1")
        self.assertFalse(self.allowed())

    def test_pause_resume_never_reactivates_old_editor_command(self):
        self.f.command("/pause","1")
        self.f.command("/resume","1")
        self.assertEqual(self.f.goal()["state"], "active")
        self.assertFalse(self.allowed())

    def test_renewing_receipt_only_after_loss_does_not_restore_execution(self):
        self.f.now += dispatch.LEASE_SECONDS
        self.assertFalse(self.allowed())
        self.f.runner.tick()
        self.f.restart()
        self.f.command("/resume","1")
        self.assertEqual(self.f.step()["state"],"pending")
        self.assertFalse(self.allowed())
        self.assertEqual(self.f.step()["job"], self.operation)
        self.f.worker.submit.assert_called_once()

    def test_another_operation_or_project_and_revoked_permission(self):
        self.assertFalse(self.allowed(project="two"))
        self.assertFalse(self.allowed(operation="a"*32))
        with self.f.db:
            self.f.db.execute("UPDATE meta SET v=? WHERE k='rights'", ('{"one":"read"}',))
        self.assertFalse(self.allowed())

    def test_owner_change_fences_direct_work_too(self):
        other = "a"*32
        with self.f.db:
            self.f.db.execute("""INSERT INTO work(owner,project,title,started,state,operation_id,job,receipt_until)
                              VALUES(123,'one','demo',?,'pending',?,?,?)""",
                              (self.f.now, other, other, self.f.now+60))
        self.assertTrue(self.allowed(operation=other))
        with self.f.db:
            self.f.db.execute("UPDATE meta SET v='456' WHERE k='owner'")
        self.assertFalse(self.allowed())
        self.assertFalse(self.allowed(operation=other))

    def test_ambiguous_binding_denied(self):
        with self.f.db:
            self.f.db.execute("""INSERT INTO work(owner,project,title,started,state,operation_id)
                              VALUES(123,'one','old',?,'stopped',?)""",(self.f.now,self.operation))
        self.assertFalse(self.allowed())
