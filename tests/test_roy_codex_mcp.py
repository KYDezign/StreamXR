"""Проверка изоляции Codex без запуска модели и доступа к учётной записи."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from streamxr.roy import codex_mcp as codex


MODEL = "gpt-6-luna"
SCHEMA = {"type": "object", "required": ["answer"], "additionalProperties": False,
          "properties": {"answer": {"type": "string"}}}


def _reply(message='{"answer":"ответ"}', tokens=160):
    events = [{"type": "thread.started"}, {"type": "turn.started"},
              {"type": "item.completed", "item": {"type": "agent_message", "text": message}},
              {"type": "turn.completed", "usage": {"output_tokens": tokens, "reasoning_output_tokens": 40}}]
    return b"\n".join(json.dumps(event).encode() for event in events)


class CodexTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"CODEX_HOME": str(self.home),
            "CODEX_THREAD_ID": "thread", "OPENAI_API_KEY": "private", "OPENAI_BASE_URL": "private"}))
        self.binary = self.enterContext(patch.object(codex, "locate_codex", return_value="codex.exe"))
        self.login = self.enterContext(patch.object(subprocess, "run"))
        self.bundled = self.enterContext(patch.object(subprocess, "check_output"))
        self.run = self.enterContext(patch.object(codex, "_run", return_value=_reply()))
        row = {"slug": MODEL, "visibility": "list",
               "supported_reasoning_levels": [{"effort": e} for e in ("high", "low", "persistent")]}
        self.catalog = json.dumps({"models": [row, dict(row, visibility="hide", slug="hidden"),
                                              dict(row, slug="--remote")]}).encode()
        (self.home / "models_cache.json").write_bytes(self.catalog)

    def call(self, **overrides):
        request = dict(model=MODEL, effort="low", system="инструкция", data={"text": "данные"},
                       schema=SCHEMA, budget=120)
        return codex.complete(**{**request, **overrides})

    def test_probe_uses_local_login_and_visible_models_only(self):
        info = codex.probe()
        self.assertTrue(info["available"])
        self.assertEqual(info["models"], [MODEL])
        self.assertEqual(info["efforts_by_model"], {MODEL: ["low", "high"]})
        self.assertEqual(self.login.call_args.args[0], ["codex.exe", "login", "status"])
        self.assertEqual(self.login.call_args.kwargs["stderr"], subprocess.DEVNULL)
        self.bundled.assert_not_called()
        self.run.assert_not_called()

    def test_probe_fallback_is_offline_and_errors_are_private(self):
        (self.home / "models_cache.json").write_bytes(b"bad")
        self.bundled.return_value = self.catalog
        self.assertEqual(codex.probe()["models"], [MODEL])
        self.assertEqual(self.bundled.call_args.args[0][-3:], ["debug", "models", "--bundled"])
        self.login.side_effect = subprocess.CalledProcessError(1, ["private"])
        info = codex.probe()
        self.assertFalse(info["available"])
        self.assertNotIn("private", str(info))
        self.binary.return_value = None
        self.assertFalse(codex.probe()["available"])

    def test_new_isolated_session_model_and_schema(self):
        def verify(args, cwd, payload, timeout):
            self.assertTrue(0 < timeout <= 105)
            self.assertEqual(list(cwd.iterdir()), [])
            self.assertEqual(args[:2], ["codex.exe", "exec"])
            self.assertEqual(args[-1], "-")
            self.assertEqual(args[args.index("--model") + 1], MODEL)
            self.assertEqual(args[args.index("--sandbox") + 1], "read-only")
            spec = Path(args[args.index("--output-schema") + 1])
            self.assertEqual(json.loads(spec.read_bytes()), SCHEMA)
            self.assertEqual(json.loads(payload), {"text": "данные"})
            self.assertNotIn("данные", str(args))
            self.assertNotIn("инструкция", str(args))
            for value in ("--ignore-user-config", "--ephemeral", "--no-subagents", "mcp_servers={}",
                          'model_reasoning_effort="high"', 'approval_policy="never"', 'web_search="disabled"',
                          "features.shell_tool=false", "features.apps=false", "features.hooks=false",
                          "features.plugins=false", "features.multi_agent_v2=false", "features.memories=false"):
                self.assertIn(value, args)
            for key in ("CODEX_THREAD_ID", "OPENAI_API_KEY", "OPENAI_BASE_URL"):
                self.assertNotIn(key, codex._environment())
            return _reply()
        self.run.side_effect = verify
        self.assertEqual(self.call(effort="high"), {"answer": "ответ"})
        self.assertFalse(self.run.call_args.args[1].parent.exists())

    def test_invalid_inputs_never_run(self):
        for override in ({"model": "hidden"}, {"model": "--remote"}, {"effort": "ultra"},
                         {"effort": "persistent"}, {"budget": True}, {"budget": 0},
                         {"data": {"text": "x" * 300000}}, {"schema": {"type": "array"}}):
            with self.subTest(key=next(iter(override))), self.assertRaises(RuntimeError):
                self.call(**override)
        self.run.assert_not_called()

    def test_invalid_receipts_and_tool_events_are_rejected(self):
        for data in (_reply(tokens=161), _reply("[]"), _reply('{"answer":1,"answer":2}'),
                     _reply('{"answer":"a","extra":0}'), _reply().rsplit(b"\n", 1)[0],
                     b'{"type":"item.started","item":{"type":"mcp_tool_call"}}\n' + _reply(),
                     b'{"type":"item.completed","item":{"type":"command_execution"}}\n' + _reply(),
                     b'{"type":"error","message":"private"}\n' + _reply(), b"private"):
            self.run.return_value = data
            with self.assertRaises(RuntimeError) as err:
                self.call()
            self.assertNotIn("private", str(err.exception))

    def test_codex_startup_warnings_are_distinct_from_turn_failures(self):
        warning = b'{"type":"item.completed","item":{"type":"error","message":"config"}}'
        lines = _reply().splitlines()
        self.run.return_value = b"\n".join([lines[0], warning, warning, *lines[1:]])
        self.assertEqual(self.call(), {"answer": "ответ"})
        for event in (warning, warning.replace(b'"error"', b'"command_execution"')):
            self.run.return_value = b"\n".join([*lines[:2], event, *lines[2:]])
            with self.assertRaises(RuntimeError):
                self.call()

    def test_timeout_and_process_errors_do_not_surface_prompt_or_retry(self):
        for problem in (OSError("private"), subprocess.TimeoutExpired(["private"], 5)):
            self.run.side_effect = problem
            with self.assertRaises(RuntimeError) as err:
                self.call()
            self.assertNotIn("private", str(err.exception))
        self.assertEqual(self.run.call_count, 2)
