"""Локальные примеры приёмки. Никаких обращений к рабочим данным и к моделям."""
import sqlite3
import unittest
from unittest.mock import patch

from streamxr.roy import experience, lessons


class MethodExperience(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        experience.install(self.db)
        self.method = ("project-private-17", "coder", "method-private-12", "ac" * 32)
        library = patch.object(lessons, "_load", return_value=([], {}))
        self.library = library.start()
        self.addCleanup(library.stop)

    def add(self, goal=1, seq=1, passed=True, kind="answer", method=None):
        return experience.record(self.db, *(method or self.method), goal, seq, passed, kind)

    def state(self, method=None):
        return experience.status(self.db, *(method or self.method))

    def advice(self, method=None):
        return experience.guidance(self.db, *(method or self.method))

    def test_multiple_steps_are_one_goal_and_never_approve(self):
        self.assertEqual(self.advice(), "")
        self.assertTrue(self.add())
        self.assertFalse(self.add())
        self.assertTrue(self.add(seq=2))
        self.assertEqual(self.state()["answer"], dict(state="trial", goals=1, clean=1, failures=0))
        self.assertIn("одной целью", self.advice())
        self.assertTrue(self.add(goal=2))
        self.assertEqual(self.state()["answer"], dict(state="candidate", goals=2, clean=2, failures=0))
        self.assertIn("независимая проверка", self.advice())
        self.assertNotIn("одобрено", self.advice())
        self.assertNotIn("Действия", self.advice())

    def test_rejection_survives_repair_and_later_passes(self):
        self.add()
        self.add(goal=2)
        self.assertTrue(self.add(goal=2, seq=2, passed=False))
        self.assertFalse(self.add(goal=2, seq=2, passed=False))
        self.assertTrue(self.add(goal=2, seq=2, passed=True))
        self.assertFalse(self.add(goal=2, seq=2, passed=True))
        self.add(goal=3)
        self.assertEqual(self.state()["answer"], dict(state="review", goals=3, clean=2, failures=1))
        self.assertIn("отказами — 1 из 3", self.advice())
        self.assertIn("перепроверь", self.advice())

    def test_late_rejection_does_not_count_as_another_goal(self):
        self.add(kind="action")
        self.add(kind="action", passed=False)
        self.add(seq=2, kind="action", passed=False)
        self.assertEqual(self.state(), {"action": dict(state="review", goals=1, clean=0, failures=1)})

    def test_no_trust_transfer_between_projects_roles_methods_revisions_or_kinds(self):
        self.add()
        self.add(goal=2)
        self.assertFalse(self.add(kind="action"))
        self.add(seq=2, kind="action", passed=False)
        self.assertEqual(self.state()["answer"]["state"], "candidate")
        self.assertEqual(self.state()["action"]["state"], "review")
        for i, value in enumerate(("project-b", "reviewer", "other-method", "de" * 32)):
            other = list(self.method)
            other[i] = value
            with self.subTest(field=i):
                self.assertEqual(self.advice(other), "")
                self.assertTrue(self.add(method=other))
                self.assertEqual(self.state(other)["answer"]["state"], "trial")
        self.assertEqual(self.state()["answer"]["goals"], 2)

    def test_failed_or_unbound_metadata_is_not_history(self):
        for i, value in ((0, ".."), (0, None), (1, ""), (2, "write a file"),
                         (2, None), (3, ""), (3, "a" * 63), (3, "X" * 64)):
            bad = list(self.method)
            bad[i] = value
            self.assertFalse(self.add(method=bad))
            self.assertEqual(self.advice(bad), "")
        for metadata in (dict(passed=1), dict(passed="no"), dict(seq=0), dict(seq=False),
                         dict(goal=True), dict(goal=2**63), dict(kind="timeout")):
            self.assertFalse(self.add(**metadata))
        self.assertEqual(self.state(), {})

    def test_install_is_repeatable_and_transaction_belongs_to_caller(self):
        self.add()
        experience.install(self.db)
        self.db.rollback()
        self.assertEqual(self.state(), {})
        self.add()
        self.db.commit()
        experience.install(self.db)
        self.assertEqual(self.state()["answer"]["goals"], 1)
        self.assertFalse(self.add(method=(*self.method[:3], self.method[3].upper())))

    def test_store_has_no_free_text_or_project_names(self):
        self.add()
        stored = [tuple(row) for row in self.db.execute("SELECT * FROM roy_experience")]
        self.assertEqual(len(stored), 1)
        for value in self.method:
            self.assertNotIn(value, repr(stored))
            self.assertNotIn(value, self.advice())
        self.assertEqual([row[0] for row in self.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")], ["roy_experience"])

    def test_course_is_a_suggestion_only_with_matching_role_and_independent_refs(self):
        method = (self.method[0], "figma", "ui-kit", self.method[3])
        key = "figma.text.reflow"
        check = lessons.METHODS[key][2]
        row = dict(key=key, scope="*", proof=["a" * 64, "a" * 64], text="arbitrary text")
        self.library.return_value = ([row], {})
        self.add(method=method)
        self.assertNotIn(check, self.advice(method))
        row["proof"][1] = "b" * 64
        self.assertIn(check, self.advice(method))
        self.assertNotIn("arbitrary text", self.advice(method))
        self.assertNotIn(check, lessons.practice("coder", "ui-kit"))
        self.assertNotIn(check, lessons.practice("figma", "figma-tokens"))
        self.assertNotIn(check, lessons.practice("figma", "figma.auto-layout.padding"))
        self.assertEqual(self.state(method)["answer"]["state"], "trial")
        self.assertEqual(self.advice(("other", *method[1:])), "")
        row["scope"] = lessons.scope(method[0])
        self.assertNotIn(check, self.advice(method))


if __name__ == "__main__":
    unittest.main()
