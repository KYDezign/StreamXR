"""Проверки клиента Роя. Только тестовые ответы и временная папка."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, call

from streamxr.roy import core

JOB = "b" * 32
DESKTOP = ("проект: Выбранный\nготов: true\nдействия: true\nверсия: 0.55.1\nheartbeat: 2 с назад\n"
           "вид: workspace\nмодель: fixture:1b\nпровайдер: СТРИМ (локально)")
STATE = {"projectId": "p", "project": "Выбранный", "projects": {"p": "Выбранный", "other": "Другой"},
         "providerId": "ollama", "provider": "СТРИМ (локально)", "model": "fixture:1b", "view": "workspace",
         "version": "0.55.1", "ready": True, "actions": True, "mode": "dev", "session": "local"}
COUNTS = "inbox: 2\nactive: 3\nresults: 42\nвыполняется: 1, без подтверждения: 2\n" + JOB


def page(tasks, project="p", total=None, offset=None):
    return json.dumps({"id": JOB, "status": "answered", "data": {"project": project,
                       "tasks": tasks, "total": len(tasks) if total is None else total, "nextOffset": offset}})


class RoyCoreTests(unittest.TestCase):
    def setUp(self):
        self.client = core.Core()

    def test_exact_connection_and_no_redirects_or_retries(self):
        with patch.object(core, "HTTPConnection") as factory, patch.object(core, "local_key", return_value="x" * 64):
            client = factory.return_value
            response = client.getresponse.return_value
            response.status = 200

            def reply(size):
                self.assertEqual(size, 1_048_577)
                method, endpoint, body, headers = client.request.call_args.args
                self.assertEqual((method, endpoint), ("POST", "/mcp"))
                self.assertEqual(headers["Authorization"], "Bearer " + "x" * 64)
                data = json.loads(body)
                self.assertEqual(data["params"], {"name": "sx_jobs", "arguments": {}})
                return json.dumps({"jsonrpc": "2.0", "id": data["id"],
                                   "result": {"content": [{"type": "text", "text": COUNTS}]}}).encode()

            response.read.side_effect = reply
            counts = self.client.jobs()
            factory.assert_called_once_with("127.0.0.1", 8766, timeout=8)
            self.assertNotIn(JOB, counts)
            self.assertIn("выполняется 1", counts)
            self.assertIn("без подтверждения 2", counts)
            for status in (301, 307, 401, 500):
                response.status = status
                client.reset_mock()
                with self.assertRaises(core.CoreError):
                    self.client.jobs()
                client.request.assert_called_once()
                client.close.assert_called_once()

    def test_bad_reply_or_missing_access_never_discloses_details(self):
        with patch.object(core, "HTTPConnection") as factory, patch.object(core, "local_key") as access:
            access.side_effect = OSError("sensitive details")
            with self.assertRaises(core.CoreError) as error:
                self.client.jobs()
            self.assertNotIn("sensitive", str(error.exception))
            factory.return_value.request.assert_not_called()
            access.side_effect = None
            access.return_value = "x" * 64
            response = factory.return_value.getresponse.return_value
            response.status = 200
            for body in (b"[]", b"!", b"x" * 1_048_577,
                         b'{"jsonrpc":"2.0","id":"other","result":{"content":[]}}'):
                response.read.return_value = body
                with self.subTest(length=len(body)), self.assertRaises(core.CoreError):
                    self.client.jobs()

    def test_profile_projects_are_filtered_and_require_fresh_heartbeat(self):
        hb = {"project": "Выбранный", "ready": True, "actionsReady": True, "version": "0.55.1", "seen": 123,
              "interface": {"app": "StreamXR Desktop", "projectId": 15, "project": "Выбранный",
                            "projects": [{"id": 15, "name": "Выбранный", "path": "hidden"}],
                            "model": "fixture:1b", "provider": "СТРИМ (локально)", "providerId": "ollama",
                            "view": "workspace", "modeId": "dev", "chatSession": "hidden"}}
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=str(Path(tmp).resolve())), \
                patch.object(core.time, "time", return_value=125), patch.object(core, "_call", return_value=DESKTOP):
            path = Path(tmp) / "Programs/StreamXR/data/profile/stream-core/mcp/desktop.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(hb), encoding="utf-8")
            self.assertEqual(self.client.projects(), [{"id": "15", "name": "Выбранный"}])
            self.assertEqual(self.client.status(), {k: STATE[k] for k in ("project", "ready", "actions",
                                                                           "version", "model", "provider")})
            for bad in ({"seen": 2}, {"seen": 180}, {"ready": "true"}, {"project": "Другой"}):
                path.write_text(json.dumps({**hb, **bad}), encoding="utf-8")
                with self.assertRaises(core.CoreError):
                    self.client.projects()
            hb["interface"]["projects"].append({"id": "15", "name": "Другой"})
            path.write_text(json.dumps(hb), encoding="utf-8")
            with self.assertRaises(core.CoreError):
                self.client.projects()

    def test_no_submission_after_switch_or_stale_desktop(self):
        for changed in ({"projectId": "other"}, {"session": "different"}, {"providerId": "cloud"}):
            with patch.object(core, "_heartbeat", side_effect=[STATE, {**STATE, **changed}]), \
                    patch.object(core, "_call", return_value=DESKTOP) as rpc, self.assertRaises(core.CoreError):
                self.client.submit("p", "Запрос")
            rpc.assert_called_once_with("sx_desktop")
        for reply in (DESKTOP.replace("2 с назад", "44 с назад"), DESKTOP.replace("Выбранный", "Другой")):
            with patch.object(core, "_heartbeat", return_value=STATE), patch.object(core, "_call", return_value=reply), \
                    self.assertRaises(core.CoreError):
                self.client.submit("p", "Запрос")

    def test_reject_inactive_busy_or_remote(self):
        variants = [{"ready": False}, {"actions": False}, {"view": "settings"}, {"providerId": "other"},
                    {"model": "model:cloud"}, {"model": "model:20b-CLOUD"}, {"model": "?"}]
        for change in variants:
            with self.subTest(change=change), patch.object(core, "_snapshot", return_value={**STATE, **change}), \
                    patch.object(core, "_call") as rpc, self.assertRaises(core.CoreError):
                self.client.submit("p", "Чтение")
            rpc.assert_not_called()
        for project, text in (("other", "Чтение"), ("p", "  "), ("p", "x" * 12000)):
            with patch.object(core, "_snapshot", return_value=STATE), patch.object(core, "_call") as rpc, \
                    self.assertRaises(core.CoreError):
                self.client.submit(project, text)
            rpc.assert_not_called()

    def test_submit_once_by_id_and_name_or_unknown(self):
        with patch.object(core, "_snapshot", return_value=STATE), patch.object(core, "_call") as rpc:
            rpc.return_value = "поручение поставлено: " + JOB + "\nпроект: Выбранный"
            self.assertEqual(self.client.submit("p", "Чтение"), JOB)
            rpc.assert_called_once_with("sx_submit", {"projectId": "p", "project": "Выбранный",
                                                       "request": "Чтение\n\nТолько локально, без облака."})
            rpc.reset_mock()
            rpc.side_effect = [core.CoreError("sensitive"), "номер: " + JOB]
            for i in (1, 2):
                with self.assertRaises(core.CoreError) as error:
                    self.client.submit("p", "Чтение")
                self.assertNotIn("sensitive", str(error.exception))
                self.assertEqual(rpc.call_count, i)

    def test_backlog_checks_every_page_and_returns_up_to_eight(self):
        first = [{"status": "done", "title": "Скрытая"}, {"status": "doing", "title": " "}]
        second = [{"id": f"B{i}", "status": "todo", "title": "Задача\n" + str(i)} for i in range(10)]
        with patch.object(core, "_snapshot", return_value=STATE), patch.object(core, "_heartbeat", return_value=STATE), \
                patch.object(core, "_call", side_effect=[page(first, total=12, offset=2), page(second, total=12)]) as rpc:
            result = self.client.backlog("p")
            self.assertEqual(len(result.splitlines()), 8)
            self.assertNotIn("Скрытая", result)
            self.assertNotIn("B8", result)
            self.assertEqual(rpc.call_args_list, [call("sx_action", {"action": "list_tasks", "arguments": {"offset": n}})
                                                  for n in (0, 2)])

    def test_no_foreign_backlog_or_partial_pages(self):
        tasks = [{"id": "T", "status": "doing", "title": "hidden"}]
        with patch.object(core, "_snapshot", return_value=STATE), patch.object(core, "_call") as rpc:
            with self.assertRaises(core.CoreError):
                self.client.backlog("other")
            rpc.assert_not_called()
            for data in (page(tasks, "other"), page(tasks, offset=0, total=50), "действие поставлено: " + JOB):
                rpc.return_value = data
                with self.assertRaises(core.CoreError) as error:
                    self.client.backlog("p")
                self.assertNotIn("hidden", str(error.exception))
            rpc.return_value = page(tasks)
            with patch.object(core, "_heartbeat", return_value={**STATE, "projectId": "other"}), \
                    self.assertRaises(core.CoreError):
                self.client.backlog("p")

    def test_result_pending_and_receipt(self):
        receipt = {"id": JOB, "projectId": 15, "status": "answered", "summary": "Готово", "steps": ["hidden"]}
        with patch.object(core, "_call") as rpc:
            with self.assertRaises(core.CoreError):
                self.client.result("../unknown")
            rpc.assert_not_called()
            rpc.return_value = "результата пока нет: в очереди\nпроект: hidden"
            self.assertEqual(self.client.result(JOB)["status"], "pending")
            rpc.assert_called_once_with("sx_result", {"id": JOB, "wait_seconds": 0})
            rpc.return_value = json.dumps(receipt)
            self.assertEqual(self.client.result(JOB), {"projectId": "15", "status": "answered", "summary": "Готово"})
            for change, expected in (({"summary": " "}, "error"), ({"status": "blocked"}, "failed"),
                                     ({"status": "interrupted"}, "cancelled")):
                rpc.return_value = json.dumps({**receipt, **change})
                self.assertEqual(self.client.result(JOB)["status"], expected)
            for change in ({"id": "a" * 32}, {"action": "list_tasks"}, {"projectId": None}, {"status": "unknown"}):
                rpc.return_value = json.dumps({**receipt, **change})
                with self.assertRaises(core.CoreError):
                    self.client.result(JOB)


if __name__ == "__main__":
    unittest.main()
