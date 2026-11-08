import importlib.util
import json
import unittest

from streamxr import config
from streamxr.memory import journal
from tests.support import IsolatedAppData
from tests.test_recall import FakeRuntime, rated

HAVE_QT = importlib.util.find_spec("PySide6") is not None


class FakeProvider:
    def __init__(self):
        self.seen = []

    def chat(self, model, messages):
        from streamxr.providers.base import ChatResult
        self.seen.append(messages)
        return ChatResult(text="готово", model=model, prompt_tokens=3, completion_tokens=2, total_tokens=5)


@unittest.skipUnless(HAVE_QT, "PySide6 не установлен")
class BackendSendTests(IsolatedAppData):
    def setUp(self):
        super().setUp()
        from streamxr import backend
        from streamxr.memory import recall
        from streamxr.providers import registry
        self.backend, self.recall, self.registry = backend, recall, registry
        self.provider = FakeProvider()
        self._get, self._rt, self._bg = registry.get, recall.get_runtime, backend.Backend._bg
        registry.get = lambda pid: self.provider
        backend.Backend._bg = staticmethod(lambda fn: fn())
        config.update(provider="gigachat", model="M")
        self.replies = []
        self.b = backend.Backend()
        self.b.chatReply.connect(lambda s: self.replies.append(json.loads(s)))
        self.addCleanup(self._restore_patches)

    def _restore_patches(self):
        self.registry.get = self._get
        self.recall.get_runtime = self._rt
        self.backend.Backend._bg = self._bg

    def test_experience_is_added_to_system_prompt(self):
        rated("ошибка tls сертификат", True, "положи сертификат в ca_bundle")
        self.recall.get_runtime = lambda: FakeRuntime()
        self.b.send("ошибка сертификат tls", "dev")
        system = self.provider.seen[0][0]["content"]
        self.assertIn("ca_bundle", system)
        self.assertTrue(self.replies[0]["ok"])
        self.assertEqual(self.replies[0]["recalled"], 1)

    def test_chat_works_without_runtime(self):
        self.recall.get_runtime = lambda: FakeRuntime(available=False)
        self.b.send("привет", "dev")
        system = self.provider.seen[0][0]["content"]
        self.assertNotIn("Опыт прошлых обменов", system)
        self.assertEqual((self.replies[0]["ok"], self.replies[0]["recalled"]), (True, 0))

    def test_exchange_is_journaled_redacted(self):
        self.recall.get_runtime = lambda: FakeRuntime(available=False)
        self.b.send("мой пароль: hunter22", "dev")
        row = journal.get(self.replies[0]["id"])
        self.assertNotIn("hunter22", row["request"])
        self.assertEqual(row["source"], "cloud")

    def test_annotate_slot(self):
        self.recall.get_runtime = lambda: FakeRuntime(available=False)
        self.b.send("вопрос", "dev")
        i = self.replies[0]["id"]
        self.b.annotateExperience(i, json.dumps({"solution": "так", "outcome": 7}))
        row = journal.get(i)
        self.assertEqual(row["solution"], "так")
        self.assertIsNone(row["outcome"])
        self.b.annotateExperience(i, "не json")


if __name__ == "__main__":
    unittest.main()
