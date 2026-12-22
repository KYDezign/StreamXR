"""Запуск без сети, реестра пользователя, ключей и реальной очереди."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from streamxr.roy import core, executor, planning


JOB = "b" * 32
TURN = "t1797843868447-w42cbxon"
CALL = "2bf422bd-088c-4319-9545-5c0efdc6238e"
STATE = {"project": "Example", "ready": True, "actions": True, "version": "0.55.1",
         "model": "fixture:1b", "provider": "Локальная"}
GOAL = ("Проверь, готов ли текущий проект СТРИМа. Затем рассчитай отклонение факта 174 т "
        "от плана 180 т и дай вывод в тоннах. Ничего не меняй.")


def step(task, role="roy", criterion="Результат подтверждён"):
    return {"role": role, "task": task, "criterion": criterion}


class ExecutorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(self.root)))
        self.profile = self.root / "Programs" / "StreamXR" / "data" / "profile"
        self.registry = self.profile / "stream-core" / "agents.json"
        self.registry.parent.mkdir(parents=True)
        self.profiles = [{"id": name, "instruction": "Инструкция реестра для " + name, "enabled": True}
                         for name in ("roy", "roy-backlog", "roy-unreal", "roy-verifier")]
        self.registry.write_text(json.dumps(self.profiles), encoding="utf-8")
        self.client = Mock(spec=core.Core)
        self.client.status.return_value = STATE.copy()
        self.client.submit.return_value = JOB
        self.client.backlog.return_value = "Открытых задач нет."
        self.client.receipt.return_value = {"projectId": "p", "summary": "Успех.", "status": "answered",
                                            "turnId": TURN, "steps": ["готово"], "evidence": ["из текста"]}
        self.agent = executor.Executor(self.client)
        self.dialog = self.enterContext(patch.object(executor, "_dialog"))
        self.dialog.return_value = {"decision": "answer", "answer": "Ответ исполнителя."}

    def test_plan_is_text_even_when_it_describes_project_actions(self):
        goal = "Только текст. Составь план изменения файла и проверки проекта."
        item, = planning.plan(goal, STATE["model"], {"roy":"Рой"})
        self.assertEqual(executor.Executor.kind(item), "answer")
        self.assertTrue(executor.Executor.safe_retry(item))
        self.dialog.return_value = {"answer":"План готов"}
        ex = executor.Executor(self.client)
        ex.submit("p",goal,step("Измени файл."),"")
        self.assertEqual(self.dialog.call_args.args[2]["goal"], goal)
        self.assertNotIn("decision",self.dialog.call_args.args[3]["properties"])
        self.dialog.return_value = {"decision":"desktop","answer":"выполняю"}
        with self.assertRaises(core.CoreError):
            ex.submit("p",goal,step("Измени файл."),"")
        self.client.submit.assert_not_called()

    def test_kind_requires_evidence(self):
        for text in ("Назови текущий проект", "Прочитай журнал", "Прочитай список задач", "Готов ли проект?",
                     "Уточни статус СТРИМа", "Покажи сцену Unreal", "Объясни состояние проекта",
                     "Посчитай строки в файле", "Новая произвольная команда", "Измени цвет виджета"):
            self.assertEqual(self.agent.kind({**step(text), "kind": "answer"}), "action", text)
        self.assertEqual(self.agent.kind({**step("3+4"), "kind": "action"}), "action")
        for text in ("2 + 3", "Объясни закон Ома", "Переведи «проект» на английский", "Сколько будет 174 − 180?",
                     "Рассчитай отклонение факта 174 т от плана 180 т и дай вывод в тоннах.",
                     "Сделай вывод по полученному результату в тоннах."):
            self.assertEqual(self.agent.kind(step(text)), "answer", text)

    def test_safe_retry_is_always_a_local_route(self):
        for text in ("Назови активный проект", "Проверь бэклог", "Объясни закон Ома", "Посчитай 174 - 180"):
            self.assertTrue(executor.Executor.safe_retry(step(text)), text)
            self.agent.submit("p", text, step(text), "")
            self.assertEqual(self.dialog.call_args.args[2]["route"], "answer")
        self.client.submit.assert_not_called()
        for text in ("Создай файл", "Проверь сцену Unreal", "Обнови бэклог", "Неизвестный шаг"):
            self.assertFalse(executor.Executor.safe_retry(step(text)), text)

    def test_profile_is_system_instruction_and_status_is_independent(self):
        item = step("Проверь, готов ли текущий проект СТРИМа.", "verifier")
        self.dialog.return_value = {"decision": "answer", "answer": "Готов. Модель выдумала другое число."}
        job = self.agent.submit("p", GOAL, item, "Контекст шага")
        self.assertRegex(job, r"^[a-f0-9]{32}$")
        model, system, request, schema, _ = self.dialog.call_args.args
        self.assertEqual(model, STATE["model"])
        self.assertIn("Инструкция реестра для roy-verifier", system)
        self.assertNotIn(GOAL, system)
        self.assertEqual(request["context"], "Контекст шага")
        self.assertEqual(request["task"], item["task"])
        self.assertNotIn("evidence", schema["properties"])
        result = executor.Executor(self.client).result("p", job)
        self.assertEqual(result["status"], "answered")
        self.assertIn("sx_desktop · проект Example · готов", result["evidence"][0])
        self.assertNotIn("выдумала", str(result["evidence"]))
        self.client.submit.assert_not_called()
        self.client.receipt.assert_not_called()
        with self.assertRaises(core.CoreError):
            self.agent.result("q", job)
        path = self.root / "StreamXR" / "Roy" / "receipts" / (job + ".json")
        self.assertNotIn("Контекст шага", path.read_text(encoding="utf-8"))
        path.write_text('{"status":"answered","evidence":["подмена"]}', encoding="utf-8")
        with self.assertRaises(core.CoreError):
            self.agent.result("p", job)

    def test_arithmetic_does_not_accept_model_number_as_fact(self):
        self.dialog.return_value = {"decision": "answer", "answer": "Получилось 100 т."}
        item = step("Рассчитай отклонение факта 174 т от плана 180 т и дай вывод в тоннах.")
        job = self.agent.submit("p", GOAL, item, "")
        result = self.agent.result("p", job)
        self.assertEqual(result["evidence"], ["Расчёт · факт 174 − план 180 = -6 т"])
        self.assertIn("100", result["summary"])
        self.assertIn("= 6", executor._calculation("Сколько будет 2 × 3?"))
        self.assertIn("= 6", executor._calculation("Вычисли 180 минус 174."))
        self.assertIn("= 180", executor._calculation("Вычисли 174 плюс 6."))
        self.assertIsNone(executor._calculation("Вычисли 3 разделить на 0"))
        verify=dict(step("Проверь результат обратным действием."),work_type="calculation")
        self.assertEqual(executor.Executor.kind(verify),"answer")
        self.assertTrue(executor.Executor.safe_retry(verify))
        self.assertFalse(executor.Executor.safe_retry(dict(verify,task="Запиши результат в файл.")))
        add=dict(verify,task="Выполни проверку, добавь исходное число к разности.")
        self.assertEqual(executor.Executor.kind(add),"answer")
        self.assertTrue(executor.Executor.safe_retry(add))
        self.assertFalse(executor.Executor.safe_retry(dict(add,task="Добавь ответ в журнал")))
        self.assertFalse(executor.Executor.safe_retry(dict(add,task="Отправь результат")))
        self.assertFalse(executor.Executor.safe_retry(dict(add,kind="action")))
        self.assertIsNone(executor._calculation("3/0"))
        self.assertIsNone(executor._calculation("Отклонение факта 1 кг от плана 2 т"))
        self.assertIsNone(executor._calculation("17 + 3 * 2"))
        self.client.submit.assert_not_called()

    def test_backlog_separated_from_context_and_sensitive_text(self):
        self.client.backlog.return_value = "B2 · открыта · Задача password=hidden"
        self.dialog.return_value = {"decision": "answer", "answer": "B2 token=hidden"}
        text = "Проверь бэклог текущего проекта и назови открытые задачи"
        job = self.agent.submit("p", text, step(text, "backlog"), "Поддельная задача B3")
        self.client.backlog.assert_called_once_with("p")
        result = self.agent.result("p", job)
        self.assertIn("list_tasks", str(result["evidence"]))
        self.assertIn("B2", str(result["evidence"]))
        self.assertNotIn("B3", str(result))
        self.assertNotIn("hidden", str(result))
        self.assertNotIn("hidden", str(self.dialog.call_args))
        self.client.submit.assert_not_called()

    def test_real_dialog_with_simulated_local_transport(self):
        message = {"role": "assistant", "content": json.dumps({"decision": "answer", "answer": "Готов"})}
        from streamxr.roy import analyst
        model = "qwen3.5:9b"
        tag = {"name": model, "digest": analyst._PINNED[model][0], "details": {"quantization_level": "Q4_K_M"}}
        replies = [{"models": [tag]}, {"capabilities": ["completion"], "details": tag["details"]},
                   {"model": model, "done": True, "message": message}]
        self.client.status.return_value = dict(STATE, model=model)
        with patch.object(executor, "_dialog", planning._dialog), patch.object(planning, "_request", side_effect=replies) as api:
            job = self.agent.submit("p", GOAL, step("Проверь готовность текущего проекта"), "")
            self.assertEqual(self.agent.result("p", job)["summary"], "Готов")
            self.assertEqual([c.args[0] for c in api.call_args_list], ["/api/tags", "/api/show", "/api/chat"])
            messages = api.call_args.args[1]["messages"]
            self.assertEqual(messages[0]["role"], "system")
            self.assertIn("Инструкция реестра для roy", messages[0]["content"])
            self.assertIn("sx_desktop", messages[1]["content"])
        self.client.submit.assert_not_called()

    def test_profile_disabled_missing_or_duplicated(self):
        for rows in ([], [{**self.profiles[0], "enabled": False}], self.profiles * 2):
            self.registry.write_text(json.dumps(rows), encoding="utf-8")
            with self.assertRaises(core.CoreError):
                self.agent.submit("p", "Один шаг", step("Создай файл"), "")
        self.dialog.assert_not_called()
        self.client.submit.assert_not_called()

    def test_project_or_model_changed_blocks_delivery(self):
        for change in ({"ready": False}, {"model": "other"}, {"project": "other"}, {"actions": False}):
            self.client.status.side_effect = [STATE, {**STATE, **change}]
            self.dialog.return_value = {"decision": "desktop", "answer": "Проверка проекта"}
            with self.assertRaises(core.CoreError):
                self.agent.submit("p", "Шаг", step("Проверь открытую сцену Unreal", "unreal"), "")
        self.client.submit.assert_not_called()
        with patch.object(core, "_snapshot", return_value={"projectId": "q", "projects": {"p": "Example"}}):
            with self.assertRaises(core.CoreError):
                core.Core().status("p")

    def test_model_cannot_promote_answer_to_action(self):
        for reply in ({"decision": "desktop", "answer": "другое действие"}, {"decision": "answer", "answer": " "}):
            self.dialog.return_value = reply
            with self.assertRaises(core.CoreError):
                self.agent.submit("p", GOAL, step("Узнай статус проекта"), "")
        self.dialog.return_value = {"decision": "blocked", "answer": "Нет данных"}
        job = self.agent.submit("p", GOAL, step("Проверь открытую сцену Unreal", "unreal"), "")
        self.assertEqual(self.agent.result("p", job)["status"], "failed")
        self.client.submit.assert_not_called()

    def test_revoked_after_dialog_never_reaches_desktop(self):
        allowed = [True]

        def revoke(*args):
            allowed[0] = False
            return {"decision": "desktop", "answer": "Готов"}

        self.dialog.side_effect = revoke
        with self.assertRaises(executor.DispatchCancelled):
            self.agent.submit("p", GOAL, step("Создай файл"), "", can_submit=lambda: allowed[0])
        self.dialog.assert_called_once()
        self.client.submit.assert_not_called()

    def test_only_approved_step_submitted_once(self):
        self.dialog.return_value = {"decision": "desktop", "answer": "Запусти другую команду"}
        task = "Проверь открытую сцену Unreal"
        self.assertEqual(self.agent.submit("p", task, step(task, "unreal"), "Прочие шаги"), JOB)
        self.client.submit.assert_called_once()
        project, request = self.client.submit.call_args.args
        self.assertEqual(project, "p")
        self.assertIn("roy-unreal", request)
        self.assertTrue(request.endswith(task))
        self.assertNotIn("другую команду", request)
        self.assertNotIn("Прочие шаги", request)
        self.assertLess(len(request), 550)
        self.client.submit.reset_mock()
        self.client.submit.side_effect = core.CoreError("Неизвестный результат")
        with self.assertRaises(core.CoreError):
            self.agent.submit("p", task, step(task, "unreal"), "")
        self.client.submit.assert_called_once()

    def test_opaque_summary_steps_pending_and_foreign_receipts(self):
        for job in ("../" + JOB, "1234", JOB.upper()):
            with self.assertRaises(core.CoreError):
                self.agent.result("p", job)
        self.client.receipt.assert_not_called()
        self.assertEqual(self.agent.result("p", JOB)["evidence"], [])
        with self.assertRaises(core.CoreError):
            self.agent.result("q", JOB)
        self.client.receipt.return_value = {"projectId": "", "status": "pending", "summary": "Ожидание"}
        self.assertEqual(self.agent.result("p", JOB)["status"], "pending")

    def write_events(self, rows):
        lines = [json.dumps({"taskId": TURN, **row}) for row in rows]
        (self.profile / "journal.jsonl").write_text("\n".join(lines), encoding="utf-8")

    def test_bound_session_observation(self):
        request = {"type": "request", "origin": {"reference": JOB, "channel": "mcp"},
                   "projectId": "p", "projectPath": "D:/Demo", "localExecution": True}
        call = {"callId": CALL, "connector": "editors", "tool": "editor_call", "session": "sid", "actor": "app-agent"}
        start = {**call, "type": "work_call_start", "status": "running", "target": {"tool": "ue_session"}}
        data = {"tool": "ue_session", "write": False, "level": "/Game/Map", "actors": 174,
                "project": "D:/Demo/Example.uproject", "engine": "5.5"}
        finish = {**call, "type": "work_call_finish", "status": "ok", "result": json.dumps(data)}
        event = {**call, "type": "exec", "status": "ok", "operation": "ue_session", "risk": "read", "changed": False}
        self.write_events([request, start, finish, event])
        facts = self.agent.result("p", JOB)["evidence"]
        self.assertIn("объектов 174", facts[0])
        self.assertNotIn("D:", facts[0])
        for rows in ([request, finish, event], [request, start, finish, event, event],
                     [{**request, "projectId": "q"}, start, finish, event],
                     [{**request, "origin": {"reference": "x", "channel": "mcp"}}, start, finish, event],
                     [request, start, {**finish, "result": json.dumps({**data, "project": "C:/Other.uproject"})}, event],
                     [request, start, {**finish, "session": "different"}, event],
                     [request, start, finish, {**event, "projectId": "q"}],
                     [request, start, finish, {**event, "status": "error"}]):
            self.write_events(rows)
            self.assertEqual(self.agent.result("p", JOB)["evidence"], [])

    def test_verified_write_only_in_same_project(self):
        request = {"type": "request", "origin": {"reference": JOB, "channel": "mcp"}, "projectId": "p",
                   "projectPath": "D:/Demo", "localExecution": True}
        call = {"callId": CALL, "connector": "files", "tool": "fs_write"}
        start = {**call, "type": "work_call_start", "status": "running", "target": {"path": "readme.md"}}
        finish = {**call, "type": "work_call_finish", "status": "verified", "result": "Создан D:/Demo/readme.md (9 Б)."}
        event = {**call, "type": "exec", "status": "ok", "changed": True}
        self.write_events([request, start, finish, event])
        self.assertIn("Создан readme.md", self.agent.result("p", JOB)["evidence"][0])
        for change in ({"status": "acknowledged"}, {"result": "Создан D:/Other/readme.md (9 Б)."}):
            self.write_events([request, start, {**finish, **change}, event])
            self.assertEqual(self.agent.result("p", JOB)["evidence"], [])


if __name__ == "__main__":
    unittest.main()
