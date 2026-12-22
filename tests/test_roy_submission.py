"""Проверки доставки с изолированной очередью. Никаких обращений к рабочему HTTP-мосту."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from streamxr.roy import core


SERVER = Path(__file__).resolve().parents[1] / "tools/streamxr_mcp_server.js"
OP = "a" * 32
KEY = "b" * 64
OTHER = "c" * 32
PROJECT = "p"
STATE = {"projectId": PROJECT, "project": "Example", "projects": {PROJECT: "Example"},
         "providerId": "ollama", "model": "fixture:1b", "view": "workspace", "ready": True, "actions": True}


class OperationClientTests(unittest.TestCase):
    def setUp(self):
        self.core = core.Core()
        self.snapshot = self.enterContext(patch.object(core, "_snapshot", return_value=STATE))
        self.call = self.enterContext(patch.object(core, "_call"))

    def test_strict_identifiers_before_io(self):
        self.assertIs(core.Core.supports_operation_id, True)
        for op, key in [(None, KEY), (OP, None), ("../" + OP, KEY), (OP, KEY.upper()), (0, KEY), (OP, "")]:
            with self.subTest(op=op), self.assertRaises(core.CoreError):
                self.core.submit(PROJECT, "Проверка", operation_id=op, idempotency_key=key)
        self.snapshot.assert_not_called()
        self.call.assert_not_called()

    def test_old_command_cannot_accidentally_submit_and_old_response_is_not_a_proof(self):
        def old_submit(name, args):
            self.assertEqual(name, "sx_submit")
            self.assertNotIn("request", args)
            self.assertEqual(args["operationRequest"], "Шаг\n\nТолько локально, без облака.")
            raise core.CoreError("Пустое поручение")
        self.call.side_effect = old_submit
        with self.assertRaises(core.CoreError):
            self.core.submit(PROJECT, "Шаг", operation_id=OP, idempotency_key=KEY)
        self.call.assert_called_once()
        self.call.side_effect = None
        for stale in ("результата пока нет: в очереди",
                      json.dumps({"id": OP, "projectId": PROJECT, "status": "answered", "summary": "Есть"})):
            self.call.return_value = stale
            with self.assertRaises(core.CoreError):
                self.core.result(OP, idempotency_key=KEY, project_id=PROJECT)

    def test_foreign_acknowledgment_and_cloud_are_rejected(self):
        self.call.return_value = "поручение поставлено: " + OTHER
        with self.assertRaises(core.CoreError):
            self.core.submit(PROJECT, "Шаг", operation_id=OP, idempotency_key=KEY)
        self.call.reset_mock()
        self.snapshot.return_value = {**STATE, "providerId": "remote"}
        with self.assertRaises(core.CoreError):
            self.core.submit(PROJECT, "Шаг", operation_id=OP, idempotency_key=KEY)
        self.call.assert_not_called()


@unittest.skipUnless(shutil.which("node"), "Нужен локальный Node.js")
class ReceiverTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(temp).resolve()
        self.profile = self.root / "Programs/StreamXR/data/profile"
        self.bridge = self.profile / "stream-core/mcp"
        self.bridge.mkdir(parents=True)
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(self.root)))
        self.enterContext(patch.object(core, "_snapshot", return_value=STATE))
        self.enterContext(patch.object(core, "_call", side_effect=self.rpc))
        self.core = core.Core()
        self.heartbeat()

    def heartbeat(self, running=False, project=PROJECT):
        view = {"projectId": project, "model": STATE["model"], "providerId": "ollama", "view": "workspace",
                "activeJobIds": [OP] if running else [], "projects": [{"id": project, "name": "Example"}]}
        value = {"seen": time.time(), "project": "Example", "ready": True, "actionsReady": True, "interface": view}
        (self.bridge / "desktop.json").write_text(json.dumps(value), encoding="utf-8")

    def rpc(self, name, args, *, fail_move=False):
        # Каждый запрос идёт в новый процесс с тем же временным профилем.
        message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                   "params": {"name": name, "arguments": args}}
        command = [shutil.which("node"), str(SERVER)]
        if fail_move:
            fault = """
              const fs = require('fs'), move = fs.renameSync;
              fs.renameSync = (src, dst) => {
                if (src.endsWith('.ready')) throw Error('interrupted');
                return move(src, dst);
              };
              require(process.argv[1]);
            """
            command = [shutil.which("node"), "-e", fault, str(SERVER)]
        env = {**os.environ, "STREAMXR_DATA_DIR": str(self.profile), "APPDATA": str(self.root)}
        response = subprocess.run(command, cwd=self.root, env=env, input=json.dumps(message)+"\n",
                                  capture_output=True, text=True, encoding="utf-8", timeout=15, check=True)
        result = json.loads(response.stdout)["result"]
        text = result["content"][0]["text"]
        if result.get("isError") or text.startswith("Ошибка:"):
            raise core.CoreError("Отказ приёмника.")
        return text

    def send(self, task="Шаг", op=OP, key=KEY):
        return self.core.submit(PROJECT, task, operation_id=op, idempotency_key=key)

    def status(self, project=PROJECT, key=KEY):
        return self.core.result(OP, project_id=project, idempotency_key=key)

    def jobs(self):
        return list((self.bridge / "inbox").glob("*.json"))

    def test_concurrent_retries_and_restart_reuse_one_inbox_entry(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            calls = [pool.submit(self.send) for _ in range(2)]
            self.assertEqual([f.result() for f in calls], [OP, OP])
        job, = self.jobs()
        before = job.read_bytes()
        self.assertEqual(self.send(), OP)
        self.assertEqual(job.read_bytes(), before)
        self.assertNotIn(KEY.encode(), before)
        self.assertFalse(self.core.cancel_submission(PROJECT, OP, KEY))
        self.assertNotIn("progress", self.status())
        active = self.bridge / "active" / job.name
        job.rename(active)
        self.heartbeat(running=True)
        self.assertEqual(self.status()["progress"], "active")
        self.assertEqual(self.send(), OP)
        self.assertFalse(self.jobs())
        data = json.loads(active.read_bytes())
        proof = {"id": OP, "projectId": PROJECT, "submissionHash": data["submissionHash"], "turnId": "t1",
                 "status": "answered", "summary": "Подтверждено"}
        receipt = self.bridge / "results" / job.name
        receipt.write_text(json.dumps(proof), encoding="utf-8")
        active.unlink()
        self.assertEqual(self.status(), {"projectId": PROJECT, "status": "answered", "summary": "Подтверждено"})
        self.assertEqual(self.core.receipt(OP, idempotency_key=KEY, project_id=PROJECT)["turnId"], "t1")
        self.assertEqual(self.send(), OP)
        self.assertFalse(self.jobs())
        receipt.write_text(json.dumps({**proof, "submissionHash": "0"*64}), encoding="utf-8")
        with self.assertRaises(core.CoreError):
            self.status()
        receipt.unlink()
        self.assertEqual(self.send(), OP)
        self.assertFalse(self.jobs())

    def test_conflicting_body_key_id_or_project_are_rejected(self):
        self.send()
        for change in ({"task": "Подмена"}, {"op": OTHER}, {"key": "c" * 64}):
            with self.subTest(change=change), self.assertRaises(core.CoreError):
                self.send(**change)
        with self.assertRaises(core.CoreError):
            self.status(key="c"*64)
        with self.assertRaises(core.CoreError):
            self.status(project="q")
        self.heartbeat(project="q")
        with self.assertRaises(core.CoreError):
            self.rpc("sx_submit", {"projectId": "q", "operationId": OP, "idempotencyKey": KEY,
                                   "operationRequest": "Шаг\n\nТолько локально, без облака."})
        self.assertEqual(len(self.jobs()), 1)

    def test_cancel_before_publication_survives_restart(self):
        missing = self.status()
        self.assertEqual((missing["status"], missing["state"], missing["projectId"]), ("pending", "missing", ""))
        for _ in range(2):
            self.assertTrue(core.Core().cancel_submission(PROJECT, OP, KEY))
        self.assertFalse(self.core.cancel_submission("q", OP, KEY))
        with self.assertRaises(core.CoreError):
            self.send()
        self.assertFalse(self.jobs())
        self.assertEqual(self.status()["status"], "cancelled")

    def test_cancel_and_submission_have_one_winner(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            submit = pool.submit(self.send)
            cancel = pool.submit(self.core.cancel_submission, PROJECT, OP, KEY)
            if cancel.result():
                with self.assertRaises(core.CoreError):
                    submit.result()
                self.assertFalse(self.jobs())
                self.assertEqual(self.status()["status"], "cancelled")
            else:
                self.assertEqual(submit.result(), OP)
                self.assertEqual(len(self.jobs()), 1)
                self.assertEqual(self.status()["state"], "accepted")

    def test_recovery_only_uses_the_original_unpublished_file(self):
        args = {"projectId": PROJECT, "operationId": OP, "idempotencyKey": KEY,
                "operationRequest": "Шаг\n\nТолько локально, без облака."}
        with self.assertRaises(core.CoreError):
            self.rpc("sx_submit", args, fail_move=True)
        self.assertFalse(self.jobs())
        staged, = (self.bridge / "submissions").glob("*.ready")
        before = staged.read_bytes()
        self.assertEqual(self.send(), OP)
        job, = self.jobs()
        self.assertEqual(job.read_bytes(), before)
        self.assertFalse(staged.exists())

    def test_legacy_requests_keep_their_own_random_ids(self):
        a = self.core.submit(PROJECT, "Шаг")
        b = self.core.submit(PROJECT, "Шаг")
        self.assertNotEqual(a, b)
        self.assertEqual(len(self.jobs()), 2)
        self.assertNotIn("state", self.core.result(a))
        with self.assertRaises(core.CoreError):
            self.send(op=a)
