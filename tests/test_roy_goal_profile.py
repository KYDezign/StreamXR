"""In-memory checks only. No CLI, model, editor or service needed."""
import sqlite3
import unittest

from streamxr.roy import brain, dispatch, goal_profile


class GoalProfileTests(unittest.TestCase):
    def setUp(self):
        db = self.db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE goals(id INTEGER PRIMARY KEY, owner INTEGER, project TEXT, body TEXT);
            CREATE TABLE roy_group_goals(goal INTEGER PRIMARY KEY);
            CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
            INSERT INTO meta VALUES('owner','18');
            INSERT INTO goals VALUES(7,18,'example','Синтетическое задание');
            INSERT INTO goals VALUES(8,18,'other','Другой запрос');
        """)
        brain.install(db)
        with db:
            db.execute("INSERT INTO roy_brain VALUES(18,'qwen','model-a','high',3,0)")
        self.row = self.load()

    def load(self, n=7):
        return self.db.execute("SELECT * FROM goals WHERE id=?", (n,)).fetchone()

    def pin(self):
        with goal_profile.bound(self.db, self.row, private=True) as selected:
            self.assertFalse(self.db.in_transaction)
            self.assertEqual(selected, brain.remote())
            self.assertEqual(selected, dict(provider="qwen", model="model-a", effort="high", revision=3))
        self.assertIsNone(brain.remote())

    def test_existing_unbound_goal_can_start_and_resume(self):
        self.assertTrue(goal_profile.current(self.db, self.row))
        self.pin()
        self.pin()
        self.assertTrue(goal_profile.current(self.db, self.load(8)))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM roy_goal_profiles").fetchone()[0], 1)

    def test_no_silent_switch_or_repin(self):
        self.pin()
        for field, value in (("provider", "local"), ("model", "model-b"), ("effort", "low"), ("revision", 4)):
            with self.subTest(field=field):
                self.db.execute(f"UPDATE roy_brain SET {field}=?", (value,))
                with dispatch.locked(self.db):
                    self.assertFalse(goal_profile.current(self.db, self.row))
                with self.assertRaises(goal_profile.ProfileChanged):
                    self.pin()
                self.db.rollback()
                self.pin()

    def test_owner_project_request_and_channel_are_bound(self):
        self.pin()
        for sql in ("UPDATE meta SET v='22'", "UPDATE goals SET project='elsewhere'",
                    "UPDATE goals SET owner=22", "UPDATE goals SET body='private-example'",
                    "INSERT INTO roy_group_goals VALUES(7)"):
            with self.subTest(sql=sql):
                self.db.execute(sql)
                self.assertFalse(goal_profile.current(self.db, self.row))
                self.assertFalse(goal_profile.current(self.db, self.load()))
                with self.assertRaises(goal_profile.ProfileChanged) as caught:
                    with goal_profile.bound(self.db, self.load(), private="INSERT" not in sql):
                        self.fail("unexpected task execution")
                self.assertNotIn("private-example", str(caught.exception))
                self.db.rollback()

    def test_reject_stale_first_request_or_changed_visibility(self):
        with self.db:
            self.db.execute("UPDATE goals SET body='новая цель'")
        with self.assertRaises(goal_profile.ProfileChanged):
            self.pin()
        with self.assertRaises(goal_profile.ProfileChanged):
            with goal_profile.bound(self.db, self.load(), private=False):
                self.fail("unexpected task execution")

    def test_change_during_inference_or_before_commit(self):
        self.pin()
        for sql in ("UPDATE roy_brain SET revision=revision+1", "DELETE FROM roy_goal_profiles",
                    "DELETE FROM goals", "UPDATE meta SET v='21'"):
            with self.subTest(sql=sql):
                with self.assertRaises(goal_profile.ProfileChanged):
                    with goal_profile.bound(self.db, self.row, private=True):
                        self.db.execute(sql)
                        self.assertFalse(goal_profile.current(self.db, self.row))
                self.assertIsNone(brain.remote())
                self.db.rollback()

    def test_group_and_local_only_cannot_transmit(self):
        with self.db:
            self.db.execute("INSERT INTO roy_group_goals VALUES(7)")
            self.db.execute("UPDATE goals SET body='Только локально' WHERE id=8")
        for n in (7, 8):
            with goal_profile.bound(self.db, self.load(n), private=n == 8) as state:
                self.assertEqual(state["provider"], "local")
                self.assertIsNone(brain.remote())
        self.db.execute("UPDATE roy_brain SET revision=4")
        self.assertFalse(goal_profile.current(self.db, self.load(7)))
        self.assertFalse(goal_profile.current(self.db, self.load(8)))

    def test_local_default_and_nested_transaction(self):
        self.db.execute("DROP TABLE roy_brain")
        with dispatch.locked(self.db):
            with goal_profile.bound(self.db, self.row, private=True) as selected:
                self.assertIsNone(brain.remote())
                self.assertEqual(selected["provider"], "local")
            self.assertTrue(self.db.in_transaction)
        brain.install(self.db)
        self.db.execute("INSERT INTO roy_brain VALUES(18,'local','auto','auto',2,0)")
        self.assertFalse(goal_profile.current(self.db, self.row))
