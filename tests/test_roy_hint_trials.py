"""Перспективная проверка подсказок. Только изолированная БД и синтетические цели."""
import unittest
from unittest.mock import patch

from streamxr.roy import goals, governance, lessons, practice
from tests import test_roy_practice as fixture


class HintTrials(unittest.TestCase):
    def setUp(self):
        base = fixture.PracticeTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        self.db = base.db
        base.complete(1, "Отчёт 1")
        base.complete(2, "Отчёт 2")
        self.db.commit()

    def question(self, n, body=None, project="p"):
        with self.db:
            self.db.execute("""INSERT INTO goals(id,owner,project,title,body,created)
                VALUES(?,101,?,'Тест',?,1)""", (n, project, body or f"Сводка №{n}"))
            row = self.db.execute("SELECT * FROM goals WHERE id=?", (n,)).fetchone()
            proposal = dict(role="office", work_type="document", seq=1, kind="answer",
                            task="Подготовь документ", criterion="Есть заголовок", depends_on=[])
            governance.save(self.db, row, [proposal])
            self.db.execute("""INSERT INTO steps(goal,seq,role,task,criterion,kind)
                VALUES(?,1,'office','Подготовь документ','Есть заголовок','answer')""", (n,))
            return row, governance.schedule(self.db, row)[0]

    def submit(self, n, outcome="pass", answer=None):
        row, step = self.question(n)
        hint = practice.guidance(self.db, row, step)
        self.assertEqual(hint, practice.guidance(self.db, row, step))
        self.assertFalse(self.db.in_transaction)
        self.finish(row, outcome, answer=answer)
        return bool(hint)

    def finish(self, row, verdict, attempt=1, answer=None):
        n = row["id"]
        with self.db:
            self.db.execute("""UPDATE steps SET state=?,job=?,attempts=?,answer=? WHERE goal=?""",
                ("pass" if verdict == "pass" else "ready", f"job-{n}-{attempt}", attempt,
                 answer or f"Документ №{n}", n))
            step = governance.schedule(self.db, row)[0]
            governance.observe(self.db, row, step, verdict)
            goals.log(self.db, n, "review." + verdict, 1, step["job"], "Причина")
            if verdict == "pass":
                goals.log(self.db, n, "final.pass")
                self.db.execute("UPDATE goals SET state='done' WHERE id=?", (n,))

    def report(self):
        return practice.report(self.db, {"p": "submit"})

    def test_equal_performance_stops_optional_hint(self):
        self.assertEqual([self.submit(n) for n in range(3, 9)], [False, True] * 3)
        self.assertIn("с подсказкой 3/3, без 3/3", self.report())
        self.assertIn("улучшения нет", self.report())
        self.assertFalse(self.submit(9))
        self.assertFalse(self.submit(10))
        self.assertEqual(6, self.db.execute("SELECT count(*) FROM roy_hint_trials").fetchone()[0])

    def test_failure_after_improvement_is_not_erased_by_correction(self):
        self.assertFalse(self.submit(3, "retry"))
        for n in range(4, 9):
            self.submit(n)
        self.assertIn("с подсказкой 3/3, без 2/3", self.report())
        self.assertIn("применяется", self.report())
        self.assertTrue(self.submit(9, "retry"))
        row = self.db.execute("SELECT * FROM goals WHERE id=9").fetchone()
        self.assertEqual("", practice.guidance(self.db, row, governance.schedule(self.db, row)[0]))
        self.finish(row, "pass", attempt=2)
        self.assertIn("отключена после отказа", self.report())
        self.assertFalse(self.submit(10))
        self.assertNotIn("Причина", self.report())

    def test_changed_advice_is_a_new_revision_with_a_link_to_previous(self):
        self.submit(3)
        self.assertTrue(self.submit(4, "retry"))
        self.assertIn("отключена после отказа", self.report())
        self.assertFalse(self.submit(5))
        with patch.dict(lessons.TRIAL_HINTS, {"document": ("Документ", "Новый вариант совета")}):
            self.assertFalse(self.submit(6))
            self.assertTrue(self.submit(7))
            old, new = self.db.execute("""SELECT revision,previous FROM roy_hint_trials
                WHERE goal IN (4,7) ORDER BY goal""")
            self.assertNotEqual(old[0], new[0])
            self.assertEqual(old[0], new[1])

    def test_no_hint_for_stale_proof_repeated_goal_revoked_or_different_owner(self):
        self.submit(3)
        for n, body in [(4, " ОТЧЁТ  за неделю 2"), (5, "  Сводка №3 ")]:
            self.assertEqual("", practice.guidance(self.db, *self.question(n, body)))
        row, step = self.question(6)
        self.assertTrue(practice.guidance(self.db, row, step))
        self.db.execute("UPDATE meta SET v='202' WHERE k='owner'")
        self.assertEqual("", practice.guidance(self.db, row, step))
        self.assertNotIn("№6", self.report())
        self.db.execute("UPDATE meta SET v='101' WHERE k='owner'")
        self.db.execute("UPDATE steps SET answer='Подмена' WHERE goal=3")
        self.assertEqual("", practice.guidance(self.db, row, step))
        self.assertIn("нужна повторная проверка", self.report())
        self.db.execute("UPDATE meta SET v='{}' WHERE k='rights'")
        self.assertNotIn("№6", self.report())
        self.assertEqual("", practice.guidance(self.db, row, step))

    def test_older_goals_other_projects_actions_and_missing_receipts_are_excluded(self):
        fixture.PracticeTests.complete(self, 3, "Отчёт 3")
        self.submit(4)
        self.assertEqual("", practice.guidance(self.db, *self.question(5, "  Отчёт за неделю 1 ")))
        self.db.execute("""UPDATE meta SET v='{"p":"submit","q":"submit"}' WHERE k='rights'""")
        self.assertEqual("", practice.guidance(self.db, *self.question(6, project="q")))
        row, step = self.question(7)
        self.assertNotIn(lessons.TRIAL_HINTS["document"][1],
                         practice.guidance(self.db, row, dict(step, kind="action")))
        self.assertEqual(1, self.db.execute("SELECT count(*) FROM roy_hint_trials").fetchone()[0])
        self.assertTrue(practice.guidance(self.db, row, step))
        self.db.execute("DELETE FROM goals WHERE id=4")
        self.assertEqual("", practice.guidance(self.db, row, step))

    def test_assignment_does_not_commit_a_callers_transaction(self):
        row, step = self.question(3)
        self.db.execute("BEGIN")
        practice.guidance(self.db, row, step)
        self.assertTrue(self.db.in_transaction)
        self.db.rollback()
        self.assertEqual(0, self.db.execute("SELECT count(*) FROM roy_hint_trials").fetchone()[0])

    def test_pending_duplicate_and_missing_final_receipt_never_add_a_pass(self):
        self.submit(3)
        self.submit(4, answer="Документ №3")
        self.assertIn("с подсказкой 0/0, без 1/1", self.report())
        self.assertTrue(self.submit(5))
        self.assertIn("с подсказкой 1/1, без 1/1", self.report())
        self.db.execute("DELETE FROM goal_log WHERE goal=5 AND event='final.pass'")
        self.assertIn("нужна повторная проверка", self.report())
        self.db.execute("DELETE FROM goal_log WHERE goal=1 AND event='final.pass'")
        self.assertFalse(self.submit(6))
