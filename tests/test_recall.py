import unittest

from streamxr import config, db
from streamxr.memory import journal, recall
from streamxr.providers.base import ProviderError
from tests.support import IsolatedAppData

WORDS = ["docker", "сборка", "pyinstaller", "ошибка", "сертификат", "tls", "слайд", "blender", "куб", "git"]


class FakeRuntime:
    """Вектор = частоты ключевых слов: похожие запросы дают близкие векторы."""
    id = "fake"

    def __init__(self, available=True):
        self.available = available
        self.calls = 0

    def is_available(self):
        return self.available

    def embed(self, model, texts):
        self.calls += 1
        out = []
        for t in texts:
            low = t.lower()
            out.append([float(low.count(w)) + 0.01 for w in WORDS])
        return out


def rated(req, ok, resp="ответ", **details):
    i = journal.add("dev", "gigachat", "m", req, resp)
    journal.mark(i, ok, details.pop("note", ""), **details)
    return i


class IndexTests(IsolatedAppData):
    def test_only_rated_rows_are_indexed_and_once(self):
        a = rated("ошибка tls сертификат", True)
        journal.add("dev", "gigachat", "m", "не оценено git", "x")
        rt = FakeRuntime()
        self.assertEqual(recall.index_pending(rt, "e"), 1)
        self.assertEqual(recall.index_pending(rt, "e"), 0)
        con = db.connect()
        try:
            ids = [r["exp_id"] for r in con.execute("SELECT exp_id FROM experience_vec")]
        finally:
            con.close()
        self.assertEqual(ids, [a])

    def test_changed_text_is_reindexed(self):
        i = rated("ошибка tls", True)
        rt = FakeRuntime()
        recall.index_pending(rt, "e")
        journal.annotate(i, problem="сертификат не принят")
        self.assertEqual(recall.index_pending(rt, "e"), 1)

    def test_models_are_kept_apart(self):
        rated("ошибка tls", True)
        rt = FakeRuntime()
        recall.index_pending(rt, "e1")
        self.assertEqual(recall.index_pending(rt, "e2"), 1)
        self.assertEqual(recall.find(rt, "e3", "ошибка tls"), [])

    def test_limit(self):
        for n in range(5):
            rated("запрос git %d" % n, True)
        self.assertEqual(recall.index_pending(FakeRuntime(), "e", limit=2), 2)


class FindTests(IsolatedAppData):
    def setUp(self):
        super().setUp()
        self.rt = FakeRuntime()
        self.tls = rated("ошибка tls сертификат", True, "положи сертификат в ca_bundle")
        self.cube = rated("blender куб", False, "плохой ответ", note="нет модуля", correction="bpy.ops")
        self.slide = rated("слайд", True, "ок")
        recall.index_pending(self.rt, "e")

    def test_best_match_first_and_threshold(self):
        hits = recall.find(self.rt, "e", "ошибка сертификат tls", k=3, min_score=0.6)
        self.assertEqual(hits[0]["id"], self.tls)
        self.assertNotIn(self.cube, [h["id"] for h in hits])
        self.assertTrue(all(h["score"] >= 0.6 for h in hits))

    def test_k_limits_results(self):
        self.assertEqual(len(recall.find(self.rt, "e", "ошибка", k=1, min_score=0.0)), 1)

    def test_failed_entry_is_found_with_outcome_zero(self):
        hits = recall.find(self.rt, "e", "blender куб", min_score=0.6)
        self.assertEqual((hits[0]["id"], hits[0]["outcome"]), (self.cube, 0))

    def test_context_text(self):
        good = recall.find(self.rt, "e", "ошибка tls сертификат", k=1, min_score=0.6)
        self.assertIn("Это сработало", recall.build_context(good))
        bad = recall.find(self.rt, "e", "blender куб", k=1, min_score=0.6)
        text = recall.build_context(bad)
        self.assertIn("НЕ сработало", text)
        self.assertIn("нет модуля", text)
        self.assertIn("Исправление: bpy.ops", text)

    def test_context_is_truncated_and_empty_without_hits(self):
        self.assertEqual(recall.build_context([]), "")
        hits = recall.find(self.rt, "e", "ошибка tls сертификат blender слайд", k=3, min_score=0.0)
        self.assertLessEqual(len(recall.build_context(hits, max_chars=120)), 123)


class ContextForTests(IsolatedAppData):
    def test_returns_hint_when_experience_matches(self):
        rated("ошибка tls сертификат", True, "положи сертификат в ca_bundle")
        text, n = recall.context_for("ошибка сертификат tls", runtime=FakeRuntime())
        self.assertEqual(n, 1)
        self.assertIn("ca_bundle", text)

    def test_runtime_unavailable(self):
        rated("ошибка tls", True)
        self.assertEqual(recall.context_for("ошибка tls", runtime=FakeRuntime(available=False)), ("", 0))

    def test_runtime_error_is_swallowed(self):
        class Broken(FakeRuntime):
            def embed(self, model, texts):
                raise ProviderError("нет модели", "ollama pull bge-m3")
        rated("ошибка tls", True)
        self.assertEqual(recall.context_for("ошибка tls", runtime=Broken()), ("", 0))

    def test_disabled_and_empty_prompt(self):
        rated("ошибка tls", True)
        self.assertEqual(recall.context_for("   ", runtime=FakeRuntime()), ("", 0))
        cfg = config.load()
        cfg["recall"]["enabled"] = False
        config.save(cfg)
        self.assertEqual(recall.context_for("ошибка tls", runtime=FakeRuntime()), ("", 0))


if __name__ == "__main__":
    unittest.main()
