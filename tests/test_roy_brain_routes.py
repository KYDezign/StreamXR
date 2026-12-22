"""Профиль Роя при смене провайдера. Синтетическая очередь, MCP stdio без CLI и сети."""
import json
import os
import threading
import unittest
from unittest.mock import patch

from streamxr.roy import (brain, brain_mcp, brain_service, codex_mcp, dialogue, models,
                          planning, qwen_mcp, research)
from tests import test_roy_dialogue as fixture


class MemoryMcp:
    """Реальный обработчик MCP, заменён только запуск дочернего процесса."""

    def __init__(self, argv, **kwargs):
        if argv[-1] != "streamxr.roy.brain_mcp":
            raise AssertionError("Unexpected subprocess")
        incoming, outgoing = os.pipe()
        src = os.fdopen(incoming, "rb")
        self.stdin = os.fdopen(outgoing, "wb")
        incoming, outgoing = os.pipe()
        self.stdout = os.fdopen(incoming, "rb")
        dst = os.fdopen(outgoing, "wb")

        def serve():
            with src, dst:
                brain_mcp.serve(src, dst)

        self.worker = threading.Thread(target=serve, daemon=True)

    def __enter__(self):
        self.worker.start()
        return self

    def poll(self):
        return None if self.worker.is_alive() else 0

    def kill(self):
        self.stdin.close()

    def __exit__(self, *exc):
        self.kill()
        self.worker.join(2)
        self.stdout.close()
        if self.worker.is_alive():
            raise AssertionError("MCP handler did not exit")


class ProfileRouteTests(unittest.TestCase):
    def setUp(self):
        f = fixture.DialogueTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.addCleanup(f.tearDown)
        self.f = f
        self.db = f.db
        self.calls = []
        f.core.chat_model.return_value = models._BASE
        self.enterContext(patch("time.time", return_value=f.now))
        self.enterContext(patch.object(research, "scope", return_value=False))
        self.enterContext(patch.object(models, "_enabled", False))
        self.enterContext(patch.object(brain_mcp.subprocess, "Popen", MemoryMcp))
        self.enterContext(patch.object(planning, "_generate", side_effect=
            lambda model, system, data, schema, budget: self.record("local", model, "auto", data)))
        self.enterContext(patch.dict(brain._cache, {}, clear=True))
        for adapter, name, model, levels in (
                (codex_mcp, "codex", "gpt-demo", ["low", "high"]),
                (qwen_mcp, "qwen", "qwen-demo", ["medium"])):
            self.enterContext(patch.object(adapter, "probe", return_value={
                "available": True, "models": [model], "efforts_by_model": {model: levels}
            }))
            self.enterContext(patch.object(adapter, "complete", side_effect=
                lambda model, effort, data, provider=name, **kw: self.record(provider, model, effort, data)))
        brain.refresh()

    def record(self, provider, model, effort, data):
        self.calls.append((provider, model, effort, data))
        return {"subject": "general", "answer": f"Объяснение номер {len(self.calls)}."}

    def send(self, message):
        self.f.send(message, chat=fixture.OWNER)

    def respond(self, message):
        self.send(message)
        prior = len(self.calls)
        dialogue.respond(self.db, self.f.core)
        self.assertEqual(len(self.calls), prior + 1)
        return self.calls[-1]

    def choose(self, command):
        self.send(command)
        last = self.db.execute("SELECT buttons FROM outbox ORDER BY id DESC LIMIT 1").fetchone()
        button = next(data for row in json.loads(last[0]) for label, data in row if "Разрешаю передачу" in label)
        self.f.mid += 1
        self.f.bot.handle({"update_id": self.f.mid + 500, "callback_query": {
            "id": "test", "from": {"id": fixture.OWNER, "is_bot": False},
            "message": {"chat": {"id": fixture.OWNER, "type": "private"},
                        "message_id": self.f.mid, "date": self.f.now}, "data": button}})

    def test_round_trip_owner_continuation_across_telegram_and_desktop(self):
        self.respond("Рой, первый вопрос")
        self.choose("Рой, переключись на Codex, модель gpt-demo, мощность высокая")
        self.assertEqual(brain_service.request(self.db, {"action": "status"})["state"]["revision"], 1)
        codex = self.respond("Продолжи объяснение")
        self.assertEqual(codex[-1]["context"], [["первый вопрос", "Объяснение номер 1."]])
        selection = dict(action="select", provider="qwen", model="qwen-demo",
                         effort="medium", confirm=True, revision=1)
        self.assertEqual(brain_service.request(self.db, selection)["state"]["revision"], 2)
        qwen = self.respond("И ещё пример")
        self.assertEqual(qwen[-1]["context"][-1][1], "Объяснение номер 2.")
        self.send("Рой, вернись на локальную модель")
        local = self.respond("Подведи итог")
        self.assertEqual(local[-1]["context"][-1][1], "Объяснение номер 3.")
        self.assertEqual([x[:3] for x in self.calls], [
            ("local", models._BASE, "auto"), ("codex", "gpt-demo", "high"),
            ("qwen", "qwen-demo", "medium"), ("local", models._BASE, "auto")])
        self.assertEqual(brain.snapshot(self.db)["revision"], 3)
        self.assertFalse(brain.remote())
        self.f.assert_no_tasks()

    def test_private_context_excludes_local_history_before_truncation_and_other_chats(self):
        self.choose("/brain codex gpt-demo low")
        self.assertEqual(self.respond("Рой, ограниченный тест " + "слово " * 90 + "только локально")[0], "local")
        self.f.send("Рой, групповой запрос", chat=fixture.CHAT)
        dialogue.respond(self.db, self.f.core)
        self.assertEqual(self.calls[-1][0], "local")
        self.assertTrue(self.calls[-1][-1]["question"].startswith("групповой"))
        next_call = self.respond("Продолжи диалог")
        self.assertEqual(next_call[0], "codex")
        self.assertEqual(next_call[-1]["context"], [])
        self.assertFalse(brain.remote())

    def test_local_turn_does_not_change_profile_or_use_remote_client(self):
        self.choose("/brain qwen qwen-demo medium")
        selected = brain.snapshot(self.db)
        for text in ("только  локально", "Только\nлокально", "без облака",
                     "только на этом компьютере", "без внешних сервисов", "офлайн", "без сети"):
            with self.subTest(text=text), brain.turn(self.db, fixture.OWNER, text):
                self.assertIsNone(brain.remote())
                with self.assertRaises(brain.Unavailable):
                    brain.infer("test", {}, {}, 1)
        self.assertEqual(self.calls, [])
        self.assertEqual(brain.snapshot(self.db), selected)
        self.assertEqual(self.respond("Рой, первый вопрос")[0], "qwen")

    def test_local_coder_selection_runs_only_on_local_turns(self):
        from tests import test_roy_models
        inventory = test_roy_models.ModelTests()
        inventory.setUp()
        self.addCleanup(inventory.doCleanups)
        message = "Рой, напиши функцию на Python"
        self.assertEqual(self.respond(message)[1], models.CODER)
        self.choose("/brain codex gpt-demo low")
        with patch.object(models, "_inventory", side_effect=AssertionError("Ollama not expected")):
            self.assertEqual(self.respond(message)[1], "gpt-demo")
        self.send("/brain local")
        self.assertEqual(self.respond("Рой, подведи итог")[1], models._BASE)

    def test_remote_reply_rejected_if_profile_changed_during_calculation(self):
        self.choose("/brain codex gpt-demo high")

        def switch(_):
            with self.db:
                brain.select(self.db, "local", "auto", "auto", 1)
            return {"answer": "Устаревший ответ"}

        with patch.object(brain_mcp, "call", side_effect=switch), brain.turn(self.db, fixture.OWNER):
            with self.assertRaises(brain.Unavailable):
                brain.infer("test", {}, planning._object({"answer": planning._string(64)}), 100)
        self.assertEqual(brain.snapshot(self.db)["provider"], "local")
