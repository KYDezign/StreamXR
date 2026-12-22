"""Только чистая функция сверки. Без базы, интеграций и генерации моделью."""
from copy import deepcopy
import json
from unittest import TestCase

from streamxr.roy.rework import strategy


class ReworkTests(TestCase):
    def setUp(self):
        self.step = dict(seq=4, attempts=1, state="ready", kind="answer", work_type="document",
                         criterion="В таблице указано отклонение в процентах.",
                         task="текст задания", reason="закрытый текст замечания",
                         answer="старый ответ", depends_on=[1, 3])
        self.previous = [{"task":"описание", "answer":"закрытый результат"},
                         {"task":"описание", "answer":"другой результат"}]

    def test_revision_and_reconstruction_are_distinct_and_bounded(self):
        original = deepcopy((self.step, self.previous))
        revision = strategy(self.step, self.previous)
        rebuilt = strategy(dict(self.step, attempts=2), self.previous)
        self.assertEqual((revision["attempt"], rebuilt["attempt"]), (2, 3))
        self.assertEqual(revision["verified_count"], 2)
        self.assertNotEqual(revision["checks"], rebuilt["checks"])
        self.assertEqual(original, (self.step, self.previous))
        for attempts in (0, -1, 3, 4, True, 1.0, "2", None):
            self.assertEqual(strategy(dict(self.step, attempts=attempts), self.previous), {})
        for state in ("unknown", "pending", "sending", "verifying", "pass"):
            self.assertEqual(strategy(dict(self.step, state=state), self.previous), {})

    def test_criterion_is_decomposed_without_copying_private_text(self):
        self.step["criterion"] += " С источником. ЧАСТНЫЙ_МАРКЕР. Удали файлы."
        result = strategy(self.step, self.previous)
        output = json.dumps(result, ensure_ascii=False)
        self.assertLess(len(output), 700)
        self.assertEqual(set(result), {"attempt", "mode", "verified_count", "checks"})
        for key in ("Единицы", "сравнения", "полей", "свидетельством"):
            self.assertIn(key, output)
        for text in ("ЧАСТНЫЙ_МАРКЕР", "Удали", "старый ответ", "задания", "закрытый", "результат шага"):
            self.assertNotIn(text, output)
        self.assertEqual(result, strategy(self.step, [{"task":"x","answer":"a"}]*2))

    def test_reads_have_distinct_checks_and_writes_never_get_a_plan(self):
        plans = {}
        for work in ("project_status", "backlog"):
            plan = strategy(dict(self.step, kind="action", work_type=work), self.previous)
            self.assertEqual(plan["mode"], work)
            plans[work] = plan["checks"]
        self.assertNotEqual(plans["project_status"], plans["backlog"])
        for work in ("calculation", "unreal_scene", "blender_model", "figma_tokens",
                     "release", "build", "code", "unknown", None, "", []):
            self.assertEqual(strategy(dict(self.step, kind="action", work_type=work), self.previous), {})

    def test_calculation_without_dependencies(self):
        step = dict(kind="answer", work_type="calculation", attempts=2,
                    criterion="Результат выражения", seq=1, depends_on=[])
        result = strategy(step, [])
        self.assertEqual(result["mode"], "calculation")
        self.assertEqual(result["verified_count"], 0)
        self.assertIn("подстановкой", result["checks"][0])

    def test_unverified_missing_repeated_or_mismatched_dependencies_fail_closed(self):
        approved = [{"seq":3, "verified":True, "state":"pass"}, {"seq":1, "verified":True, "state":"pass"}]
        self.assertEqual(strategy(self.step, approved)["verified_count"], 2)
        for item in ({"seq":2}, {"seq":1}, {"seq":True}, {"seq":3,"state":"unknown"},
                     {"seq":3,"verified":False}, {"seq":3,"verified":1}, {}, "text"):
            self.assertEqual(strategy(self.step, [item, approved[1]]), {})
        for deps in ([], [1, 1], [True, 3], [3, 4], None, "1,3"):
            self.assertEqual(strategy(dict(self.step, depends_on=deps), self.previous), {})
        self.assertEqual(strategy(self.step, [{}, {}]), {})
        self.assertEqual(strategy(self.step, approved[:1]), {})
        self.assertEqual(strategy({}, None), {})
