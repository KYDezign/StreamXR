"""Recheck and revoke optional text advice with synthetic on-disk-free receipts."""
import unittest
from unittest.mock import patch

from streamxr.roy import brain, goal_profile, practice, semantics
from tests import test_roy_hint_trials as fixtures


class HintRenewal(unittest.TestCase):
    def setUp(self):
        self.case = fixtures.HintTrials()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.db = self.case.db

    def _win(self):
        self.assertFalse(self.case.submit(3, "retry"))
        for n in range(4, 9):
            self.case.submit(n)
        self.assertIn("применяется", self.case.report())

    def _pin(self, n, *, private=True):
        if not private:
            with self.db:
                self.db.execute("INSERT INTO roy_group_goals(goal) VALUES(?)", (n,))
        row = self.db.execute("SELECT * FROM goals WHERE id=?", (n,)).fetchone()
        with goal_profile.bound(self.db, row, private=private):
            pass

    def _submit_pinned(self, n, *, private=True, body=None):
        row, step = self.case.question(n, body)
        self._pin(n, private=private)
        advice = practice.guidance(self.db, row, step)
        self.case.finish(row, "pass")
        return bool(advice)

    def _assert_successor(self, last, first, bases):
        before = self.db.execute("SELECT revision FROM roy_hint_trials WHERE goal=?", (last,)).fetchone()[0]
        after = self.db.execute("SELECT * FROM roy_hint_trials WHERE goal=?", (first,)).fetchone()
        self.assertNotEqual(before, after["revision"])
        self.assertEqual(before, after["previous"])
        self.assertEqual(after["arm"], "plain")
        self.assertEqual({after["base1"], after["base2"]}, set(bases))

    def test_selected_model_and_effort_never_borrow_results_from_previous_profile(self):
        brain.install(self.db)
        self.db.commit()
        self._pin(1)
        self._pin(2)
        self.assertFalse(self._submit_pinned(3))
        self.assertTrue(self._submit_pinned(4))
        with self.db:
            self.db.execute("INSERT INTO roy_brain VALUES(101,'test','test-model','normal',1,0)")
        self.assertEqual(practice.preferences(self.db, "p"), {})
        self.assertEqual([self._submit_pinned(n) for n in range(5, 9)], [False,False,False,True])
        self._assert_successor(4, 7, (5, 6))
        with self.db:
            self.db.execute("UPDATE roy_brain SET effort='deep', revision=2")
        self.assertEqual([self._submit_pinned(n) for n in range(9, 13)], [False,False,False,True])
        self._assert_successor(8, 11, (9, 10))
        self.assertNotIn("test-model", self.case.report())

    def test_channel_and_local_only_examples_are_separate(self):
        self._pin(1)
        self._pin(2)
        self.assertFalse(self._submit_pinned(3))
        self.assertFalse(self._submit_pinned(4, private=False))
        self.assertFalse(self._submit_pinned(5, body="Только локально. Отчёт"))
        self.assertTrue(self._submit_pinned(6))
        self.assertEqual(self.db.execute("SELECT count(*) FROM roy_hint_trials").fetchone()[0], 2)

    def test_changed_skill_hash_needs_fresh_verified_examples(self):
        self.case.submit(3)
        commands, files = semantics._registries()
        path = "skills/data-model/SKILL.md"
        modified = {**files, path: {"content": files[path]["content"] + "\nНовая редакция."}}
        with patch.object(semantics, "_registries", return_value=(commands, modified)):
            self.assertEqual([self.case.submit(n) for n in range(4, 8)], [False,False,False,True])
            self._assert_successor(3, 6, (4, 5))

    def test_renew_after_use_limit_without_extra_requests(self):
        self._win()
        with patch.object(practice, "RECHECK_USES", 2):
            self.assertTrue(self.case.submit(9))
            self.assertTrue(self.case.submit(10))
            self.assertIn("повторного сравнения", self.case.report())
            self.assertEqual([self.case.submit(n) for n in range(11, 15)], [False,False,False,True])
            self._assert_successor(10, 13, (11, 12))

    def test_expired_advice_does_not_resume_when_clock_rewinds(self):
        with patch.object(practice.time, "time", return_value=100):
            self._win()
        with patch.object(practice.time, "time", return_value=100 + practice.RECHECK_SECONDS):
            self.assertFalse(self.case.submit(9))
            self.assertIn("повторного сравнения", self.case.report())
        with patch.object(practice.time, "time", return_value=200):
            self.assertFalse(self.case.submit(10))
            self.assertFalse(self.case.submit(11))
            self.assertTrue(self.case.submit(12))
        self._assert_successor(8, 11, (9, 10))

    def test_earlier_application_proof_revoked_even_when_latest_is_valid(self):
        self._win()
        self.assertTrue(self.case.submit(9))
        self.assertTrue(self.case.submit(10))
        with self.db:
            self.db.execute("UPDATE steps SET answer='Изменено' WHERE goal=9")
        self.assertIn("нужна повторная проверка", self.case.report())
        self.assertFalse(self.case.submit(11))

    def test_reject_tampered_assignment_and_preserve_transaction_rollback(self):
        self.case.submit(3)
        with self.db:
            self.db.execute("UPDATE roy_hint_trials SET arm='hint' WHERE goal=3")
        self.assertFalse(self.case.submit(4))
        self.assertIn("нужна повторная проверка", self.case.report())
        self.assertFalse(self.case.submit(5))
        row, step = self.case.question(6)
        self.db.execute("BEGIN")
        practice.guidance(self.db, row, step)
        self.assertTrue(self.db.execute("SELECT * FROM goal_log WHERE goal=6 AND event='hint.assigned'").fetchall())
        self.db.rollback()
        self.assertFalse(self.db.execute("SELECT * FROM goal_log WHERE goal=6").fetchall())

    def test_regression_reverts_to_plain_and_records_one_private_withdrawal(self):
        self._win()
        self.assertTrue(self.case.submit(9, "retry"))
        self.assertFalse(self.case.submit(10))
        self.assertFalse(self.case.submit(11))
        revision = self.db.execute("SELECT revision FROM roy_hint_trials WHERE goal=9").fetchone()[0]
        logs = self.db.execute("SELECT detail FROM goal_log WHERE event='hint.withdrawn'").fetchall()
        self.assertEqual([row[0] for row in logs], ["regression." + revision])
        self.assertFalse(self.db.execute("SELECT * FROM roy_hint_trials WHERE goal>9").fetchall())
        with self.db:
            self.db.execute("UPDATE meta SET v='{}' WHERE k='rights'")
        self.assertNotIn(revision[:8], self.case.report())
