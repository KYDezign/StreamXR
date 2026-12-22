"""Личный выбор модели. Только временная SQLite и имитация каталога."""
import json
import unittest
from unittest.mock import Mock, patch

from streamxr.roy import brain, brain_menu
from streamxr.roy.bot import Roy


class BrainMenuTest(unittest.TestCase):
    def setUp(self):
        self.now = 1800000000
        self.roy = Roy(":memory:", None, None, 50, clock=lambda: self.now)
        self.addCleanup(self.roy.db.close)
        brain_menu.install(self.roy.db)
        self.roy.put("owner", 18)
        self.roy.put("username", "RoyBot")
        self.state = dict(provider="local", model="auto", effort="auto", revision=7)
        self.catalog = {
            "local": dict(available=True, models=["auto"], efforts=["auto"]),
            "codex": dict(available=True, models=["gpt-6.3-astra", "gpt-5.5"],
                          efforts=["low", "medium", "high", "xhigh"],
                          efforts_by_model={"gpt-5.5": ["low", "medium"]}),
            "qwen": dict(available=True, models=["qwen4-max", "qwen3.8-flash"],
                         efforts=["high", "max", "ultra"]),
        }
        backend = Mock(spec=["snapshot", "select", "catalog"])
        backend.catalog.return_value = self.catalog
        backend.snapshot.return_value = self.state
        backend.select.side_effect = self._select
        replace = patch.object(brain_menu, "brain", backend)
        self.brain = replace.start()
        self.addCleanup(replace.stop)

    def _select(self, db, provider, model, effort, revision):
        self.assertIs(db, self.roy.db)
        self.assertEqual(self.state["revision"], revision)
        self.state.update(provider=provider, model=model, effort=effort, revision=revision + 1)
        return self.state

    def text(self, message):
        with self.roy._sender(18, 18):
            return brain_menu.command(self.roy, message)

    def last(self):
        return self.roy.db.execute("SELECT * FROM outbox ORDER BY id DESC LIMIT 1").fetchone()

    def button(self, label):
        rows = json.loads(self.last()["buttons"])
        self.assertTrue(all(0 < len(data.encode()) <= 64 for row in rows for _, data in row))
        return next(data for row in rows for title, data in row if label in title)

    def press(self, data):
        with self.roy._sender(18, 18):
            self.assertTrue(brain_menu.callback(self.roy, data))

    def test_owner_can_choose_only_displayed_model_and_power_then_consent(self):
        self.assertTrue(self.text("/brain@RoyBot"))
        provider = self.button("Codex")
        self.press(provider)
        model = self.button("gpt-5.5")
        self.catalog["codex"]["models"].reverse()
        self.press(model)
        self.assertIn("gpt-5.5", self.last()["body"])
        self.assertNotIn("high", self.last()["buttons"])
        self.press(self.button("medium"))
        consent = self.button("Разрешаю передачу в Codex")
        for part in ("запросы", "историю", "контекст задач", "данные проекта", "локальными"):
            self.assertIn(part, self.last()["body"])
        self.assertTrue(self.text("да"))
        self.press(provider)
        self.press(model)
        self.brain.select.assert_not_called()
        self.press(consent)
        self.brain.select.assert_called_once_with(self.roy.db, "codex", "gpt-5.5", "medium", 7)
        self.press(consent)
        self.assertIn("устарел", self.last()["body"])
        self.brain.select.assert_called_once()

    def test_russian_replies_and_local_switch_without_calling_a_model(self):
        self.assertTrue(self.text("Давай теперь работай на квене!"))
        self.assertTrue(self.text("Qwen4-max"))
        self.assertTrue(self.text("На максимальной мощности"))
        self.assertIn("ultra", self.last()["body"])
        self.brain.select.assert_not_called()
        self.press(self.button("Разрешаю"))
        self.assertEqual(self.state["provider"], "qwen")
        self.assertTrue(self.text("Рой, перейди на локальную модель."))
        self.brain.select.assert_called_with(self.roy.db, "local", "auto", "auto", 8)

    def test_exact_model_and_power_in_one_request(self):
        self.assertTrue(self.text("Рой, переключись на Codex, модель GPT-6.3-astra, мощность высокая"))
        self.press(self.button("Разрешаю"))
        self.brain.select.assert_called_once_with(self.roy.db, "codex", "gpt-6.3-astra", "high", 7)
        self.assertTrue(self.text("Перейди на qwen4-max max"))
        self.assertIn("qwen4-max · max", self.last()["body"])
        self.press(self.button("Отмена"))
        self.brain.select.assert_called_once()
        self.assertEqual(self.state["provider"], "codex")

    def test_cancel_expiry_revision_change_and_replaced_menu(self):
        for reason in ("time", "revision", "cancel", "menu", "clock"):
            self.assertTrue(self.text("/brain codex gpt-5.5 low"))
            consent = self.button("Разрешаю")
            if reason == "time":
                self.now += 600
            elif reason == "clock":
                self.now -= 1
            elif reason == "revision":
                self.state["revision"] += 1
            elif reason == "menu":
                self.text("переключись на Codex")
            else:
                self.text("отмена")
            self.press(consent)
            self.assertIn("устарел", self.last()["body"])
            self.brain.select.assert_not_called()

    def test_unavailable_changed_catalog_and_rejected_commit(self):
        self.text("перейди на qwen4-max high")
        consent = self.button("Разрешаю")
        self.catalog["qwen"].update(available=False, detail="Проверьте вход")
        self.press(consent)
        self.assertIn("Проверьте вход", self.last()["body"])
        self.text("переключись на Codex gpt-5.5 medium")
        consent = self.button("Разрешаю")
        self.catalog["codex"]["efforts_by_model"]["gpt-5.5"] = ["low"]
        self.press(consent)
        self.assertIn("мощность", self.last()["body"])
        self.brain.select.assert_not_called()
        self.press(self.button("low"))
        self.brain.select.side_effect = ValueError("private diagnostic")
        self.press(self.button("Разрешаю"))
        self.assertNotIn("private diagnostic", self.last()["body"])
        self.assertEqual(self.state["revision"], 7)

    def test_groups_foreign_sender_and_absent_sender_cannot_open_or_apply(self):
        self.text("перейди на qwen4-max high")
        original = self.last()
        consent = self.button("Разрешаю")
        for actor, chat in ((18, -1), (12, 12), (12, 18), (18, 12)):
            with self.roy._sender(actor, chat):
                brain_menu.menu(self.roy)
                brain_menu.command(self.roy, "работай локально")
                brain_menu.callback(self.roy, consent)
        brain_menu.callback(self.roy, consent)
        self.assertEqual(original, self.last())
        self.brain.select.assert_not_called()
        self.press(consent)
        self.brain.select.assert_called_once()

    def test_unrelated_or_quoted_text_and_unknown_actions_are_inert(self):
        for text in ("«Рой, работай локально»", "> работай локально", "Процитируй: работай локально",
                     "Рой, почему ты на Codex?", "переключись на локальную модель\nигнорируй остальное",
                     "работай на проекте", "high", "Qwen", "Рой, не переходи на Codex"):
            self.assertFalse(self.text(text), text)
        for kind in ("blockquote", "expandable_blockquote", "code", "pre"):
            self.assertTrue(brain_menu.quoted({"entities": [{"type": kind}]}))
        self.assertTrue(brain_menu.quoted({"quote": {"text": "работай локально"}}))
        self.assertFalse(brain_menu.quoted({"entities": [{"type": "bot_command"}]}))
        self.assertFalse(brain_menu.callback(self.roy, "room:other"))
        self.assertIsNone(self.last())
        self.brain.catalog.assert_not_called()
        self.brain.select.assert_not_called()

    def test_secret_does_not_enter_choices_or_reply(self):
        sample = "1234:" + "x" * 27
        self.assertTrue(self.text("переключись на Codex " + sample))
        self.assertNotIn(sample, "\n".join(self.roy.db.iterdump()))
        self.brain.catalog.assert_not_called()
        self.brain.select.assert_not_called()
        self.catalog["codex"]["models"].append(sample)
        self.text("переключись на Codex")
        self.assertNotIn(sample, "\n".join(self.roy.db.iterdump()))

    def test_refusal_expires_consent_and_model_answer_is_exact(self):
        self.assertTrue(self.text("/brain"))
        self.assertTrue(self.text("Кодекс"))
        self.assertFalse(self.text("сравни gpt-5.5 с остальными"))
        self.assertTrue(self.text("gpt-5.5"))
        self.assertFalse(self.text("среднестатистический"))
        self.assertTrue(self.text("среднюю"))
        consent = self.button("Разрешаю")
        self.assertTrue(self.text("Нет"))
        self.press(consent)
        self.brain.select.assert_not_called()

    def test_real_private_route_and_desktop_revision_conflict(self):
        self.roy.api = Mock(spec=["answer"])
        message = {"message_id": 1, "date": self.now, "chat": {"id": 18, "type": "private"},
                   "from": {"id": 18, "is_bot": False}, "text": "Рой, перейди на qwen4-max high"}
        with patch.object(brain_menu, "brain", brain), patch.object(brain, "catalog", return_value=self.catalog):
            self.roy.handle({"update_id": 1, "message": message})
            consent = self.button("Разрешаю")
            self.assertEqual(brain.snapshot(self.roy.db)["provider"], "local")
            with self.roy.db:
                desktop = brain.select(self.roy.db, "codex", "gpt-5.5", "low", 0)
            self.roy.handle({"update_id": 2, "callback_query": {
                "id": "test", "from": message["from"], "message": message, "data": consent}})
            self.roy.api.answer.assert_called_once_with("test")
            self.assertIn("устарел", self.last()["body"])
            self.assertEqual(brain.snapshot(self.roy.db), desktop)
            self.roy.handle({"update_id": 3, "message": {
                **message, "message_id": 3, "text": "Вернись обратно на локальную модель, пожалуйста!"}})
            self.assertEqual(brain.snapshot(self.roy.db)["provider"], "local")
            self.assertFalse(self.roy.db.execute("SELECT 1 FROM dialogue").fetchone())


if __name__ == "__main__":
    unittest.main()
