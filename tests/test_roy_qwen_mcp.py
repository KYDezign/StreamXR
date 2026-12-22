"""Проверки адаптера Роя без запуска CLI, доступа к профилю или сети."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from streamxr.roy import qwen_mcp as qwen


_MODEL = "qwen4-max"
_EFFORTS = {_MODEL: ["low", "high", "xhigh"], "qwen3.8-max": ["low", "medium", "xhigh"]}
_SCHEMA = {"type": "object", "properties": {"answer": {"type": "integer"}},
           "required": ["answer"], "additionalProperties": False}
_ARGS = (_MODEL, "low", "Только сумма", {"left": 7, "right": 6}, _SCHEMA, 320)
_CLI = ["node", "--expose-gc", "cli.js"]
_EXCLUDED = "agent,read_file,run_shell_command,web_fetch,web_search,write_file"


def _events(**overrides):
    return [{"type": "system", "subtype": "init", "model": _MODEL, "tools": ["structured_output"], "mcp_servers": []},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "structured_output"}]}},
            {"type": "result", "subtype": "success", "is_error": False, "permission_denials": [],
             "usage": {"output_tokens": 15}, "structured_result": {"answer": 13}, **overrides}]


class QwenCatalogTest(unittest.TestCase):
    def test_active_package_and_subscription_levels(self):
        # У npm-обёртки и активного пакета могут быть разные версии.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            entry = root / "cli-entry.js"
            key = qwen.hashlib.sha256(str(entry).encode()).hexdigest()[:16]
            active = root / "updates/npm" / key / "versions/0.30.0" / qwen._PKG
            chunks = active / "chunks"
            chunks.mkdir(parents=True)
            (active / "package.json").write_text('{"name":"@qwen-code/qwen-code","version":"0.30.0"}')
            (chunks / "chunk-a.js").write_text("function readCachedSubscriptionCatalog() {}")
            (chunks / "chunk-b.js").write_text("var ToolNames={}")
            cache = {"models": [*list(_EFFORTS.items()), ["other", ["low"]], ["qwen-unknown", ["custom"]]],
                     "tools": ["structured_output", "run_shell_command", "agent", "read_file"]}
            with patch.object(qwen, "_launcher", return_value=("node", entry)), patch.object(
                    qwen, "_run", side_effect=[b"0.30.0", json.dumps(cache).encode()]):
                args, efforts, excluded = qwen._catalog(root, {"QWEN_HOME": folder})
            self.assertEqual(args[-1], str(active / "cli.js"))
            self.assertEqual(efforts, _EFFORTS)
            self.assertEqual(excluded, "agent,read_file,run_shell_command")


class QwenTest(unittest.TestCase):
    def setUp(self):
        catalog = patch.object(qwen, "_catalog", return_value=(_CLI.copy(), _EFFORTS, _EXCLUDED))
        run = patch.object(qwen, "_run", return_value=json.dumps(_events()).encode())
        self.catalog = catalog.start()
        self.run = run.start()
        self.addCleanup(catalog.stop)
        self.addCleanup(run.stop)

    def test_probe_only_reports_subscription_models(self):
        self.assertEqual(qwen.probe()["efforts_by_model"], _EFFORTS)
        self.catalog.return_value = ([], {}, "")
        self.assertFalse(qwen.probe()["available"])
        self.catalog.side_effect = OSError("private")
        report = qwen.probe()
        self.assertFalse(report["available"])
        self.assertNotIn("private", str(report))
        self.run.assert_not_called()

    def test_long_generation_shared_deadline_only_for_large_xhigh_calls(self):
        for effort,budget in (("xhigh",8192),("xhigh",7000),("high",8192),("xhigh",500)):
            with self.subTest(effort=effort,budget=budget):
                self.catalog.return_value=(_CLI.copy(),_EFFORTS,_EXCLUDED)
                qwen.complete(_MODEL,effort,"test",{},_SCHEMA,budget)
                args,_,_,timeout=self.run.call_args.args
                seconds=qwen.request_seconds(effort,budget)
                self.assertEqual(seconds,205 if effort=="xhigh" and budget>=7000 else 105)
                self.assertTrue(seconds-5<timeout<=seconds)
                self.assertEqual(args[args.index("--max-wall-time")+1],f"{seconds-10}s")
                env=self.run.call_args.kwargs["env"]
                self.assertTrue(0 < int(env["QWEN_STREAM_IDLE_TIMEOUT_MS"]) <
                                int(env["QWEN_CODE_API_TIMEOUT_MS"]) < 1000*(seconds-10))

    def test_isolation_effort_and_budget(self):
        roots = []

        def inspect(args, cwd, payload, timeout, *, env):
            roots.append(cwd.parent)
            self.assertLessEqual(timeout, 105)
            self.assertEqual([p.name for p in cwd.iterdir()], [".qwen"])
            settings = json.loads((cwd / ".qwen/settings.json").read_bytes())
            self.assertEqual(settings["model"]["reasoningEffort"], "low")
            pref, = settings["model"]["preferences"].values()
            self.assertEqual(pref["reasoning"]["effort"], "low")
            self.assertFalse(settings["experimental"]["agentTeam"])
            self.assertNotIn("mcpServers", settings)
            self.assertEqual(env["QWEN_CODE_MAX_OUTPUT_TOKENS"], "320")
            self.assertEqual(env["QWEN_CODE_DISABLE_WORKFLOWS"], "1")
            self.assertEqual(env["QWEN_CODE_NO_RELAUNCH"], "1")
            self.assertEqual(Path(env["USERPROFILE"]), cwd.parent)
            for key in ["OPENAI_API_KEY", "QWEN_API_KEY", "QWEN_BASE_URL", "NODE_OPTIONS", "HTTP_PROXY"]:
                self.assertNotIn(key, env)
            self.assertNotIn("--workflow-mode", args)
            self.assertNotIn("--bare", args)
            for opt in ["--safe-mode", "--no-chat-recording", "--no-telemetry", "--no-openai-logging"]:
                self.assertIn(opt, args)
            for opt, value in [("--model", _MODEL), ("--auth-type", "qwen-subscription"),
                               ("--max-tool-calls", "0"), ("--max-session-turns", "1"),
                               ("--advisor", "off"), ("--exclude-tools", _EXCLUDED)]:
                self.assertEqual(args[args.index(opt) + 1], value)
            spec = Path(args[args.index("--json-schema") + 1][1:])
            self.assertEqual(json.loads(spec.read_bytes()), _SCHEMA)
            self.assertNotIn("private", str(args))
            self.assertNotIn(b"@", payload)
            self.assertEqual(json.loads(payload), {"system": "private", "data": {"text": "@file @https://host/"}})
            return json.dumps(_events()).encode()

        self.run.side_effect = inspect
        with patch.dict(qwen.os.environ, {"NODE_OPTIONS": "private", "QWEN_API_KEY": "private"}):
            result = qwen.complete(_MODEL, "low", "private", {"text": "@file @https://host/"}, _SCHEMA, 320)
        self.assertEqual(result, {"answer": 13})
        self.assertFalse(roots[0].exists())

    def test_unsupported_pairs_and_invalid_input_cannot_run(self):
        for index, value in [(0, "qwen-local"), (0, "--help"), (1, "medium"), (1, "max"), (2, ""),
                             (3, {"a": float("inf")}), (3, {"a": "x" * 270000}), (4, {"type": "array"}),
                             (5, True), (5, 0), (5, 8193)]:
            args = list(_ARGS)
            args[index] = value
            with self.subTest(index=index), self.assertRaises(RuntimeError):
                qwen.complete(*args)
        self.run.assert_not_called()

    def test_no_cli_diagnostics_or_user_content_in_errors(self):
        for error in [OSError("private"), subprocess.TimeoutExpired("private", 1), ValueError("private")]:
            self.run.side_effect = error
            with self.assertRaises(RuntimeError) as raised:
                qwen.complete(*_ARGS)
            self.assertNotIn("private", str(raised.exception))

    def test_classifies_cli_denial_without_forwarding_provider_text(self):
        from streamxr.roy.codex_mcp import CliFailure
        for category,diagnostic in (("auth","invalid_grant"),("length","finish_reason=length"),
                                 ("rate","HTTP 429"),("quota","insufficient_quota"),
                                 ("timeout","ETIMEDOUT"),("provider","unknown fault")):
            exc=CliFailure(b"[]",("private example "+diagnostic).encode())
            self.assertEqual(exc.category,category)
            self.assertNotIn("private",repr(vars(exc))+str(exc))
        # An actual JSON code takes precedence over secondary diagnostics.
        self.assertEqual(CliFailure(b'{"error":"quota exceeded"}',b'HTTP 429').category,"quota")

    def test_only_final_schema_output_is_accepted(self):
        invalid = [[], _events()[1:], _events() + _events(), _events(subtype="error"), _events(is_error=True),
                   _events(permission_denials=[{}]), _events(usage={"output_tokens": 321}),
                   _events(structured_result={"other": 1}), _events(structured_result=None)]
        for field, value in [("model", "qwen3.8-max"), ("tools", ["read_file"]), ("tools", []),
                             ("mcp_servers", [{"name": "other"}])]:
            event = _events()
            event[0][field] = value
            invalid.append(event)
        event = _events()
        event[1]["message"]["content"][0]["name"] = "run_shell_command"
        invalid.append(event)
        for response in invalid:
            self.run.return_value = json.dumps(response).encode()
            with self.assertRaises(RuntimeError):
                qwen.complete(*_ARGS)

    def test_duplicate_keys_cannot_replace_result(self):
        self.run.return_value = json.dumps(_events()).replace('"answer": 13', '"answer": 12,"answer": 13').encode()
        with self.assertRaises(RuntimeError):
            qwen.complete(*_ARGS)


if __name__ == "__main__":
    unittest.main()
