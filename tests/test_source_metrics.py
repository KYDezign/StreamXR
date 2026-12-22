"""Offline checks for the repository inventory. Never inspect a running profile."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import source_metrics as metrics


class SourceMetricsTests(unittest.TestCase):
    def test_names_come_only_from_tool_registrations(self):
        source = """
            // const TOOLS = [{name: 'sx_fake'}];
            const TOOLS = [
                { name: "sx_first", description: "sx_noise / name: 'sx_descr' ]",
                  inputSchema: { properties: {name: 'sx_nested'} } },
                /* {name: 'sx_removed'}, */
                { description: 'https://localhost', name: 'sx_second' }
            ];
            register({name:'sx_unrelated'});
        """
        self.assertEqual(["sx_first", "sx_second"], metrics.mcp_tools(source))

    def test_duplicate_or_unreadable_tools_fail_closed(self):
        for source in ("const EXAMPLES = [];", "const TOOLS = [{name:'sx_a'}, {name:'sx_a'}];",
                       "const TOOLS = [makeTool()];", "const TOOLS = [{ name: aVariable }];"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                metrics.mcp_tools(source)

    def test_python_tools_are_parsed_without_importing_the_editor(self):
        with TemporaryDirectory() as temp:
            bridge = Path(temp) / "bridge.py"
            bridge.write_text("raise RuntimeError('should never execute')\n"
                              "VERSION='1.2.3'\nTOOLS={'ue_one': go, 'ue_two': stop}\n"
                              "WRITE_TOOLS={'ue_bad'}\n", encoding="utf-8")
            self.assertEqual((["ue_one", "ue_two"], "1.2.3"), metrics.python_tools(bridge, "ue_"))

    def test_newlines_not_logical_lines_and_no_cache(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "x.py").write_bytes(b"first\r\nsecond\nthird")
            (folder / "ignored.pyc").write_bytes(b"\n")
            (folder / "__pycache__").mkdir()
            (folder / "__pycache__" / "temp.py").write_bytes(b"\n")
            self.assertEqual({"files": 1, "lf": 2}, metrics.inventory(folder, {".py"}))

    def test_manifest_mismatch_cannot_refresh_the_document(self):
        inconsistent = {"versions": {"VERSION": "1.0.0", "Cargo.toml": "1.0.1"}}
        with patch.object(metrics, "measure", return_value=inconsistent), redirect_stderr(StringIO()):
            self.assertEqual(1, metrics.main(["--write"]))

    def test_only_the_marked_block_is_replaced(self):
        body = f"before\n{metrics.START}\nold\n{metrics.END}\nafter\n"
        result = metrics.update(body, "new")
        self.assertEqual(body.replace("old", "new"), result)
        self.assertEqual(result, metrics.update(result, "new"))
        for malformed in ("", body + body, metrics.END + metrics.START):
            with self.assertRaises(ValueError):
                metrics.update(malformed, "new")

    def test_checkout_and_read_only_drift_detection(self):
        values = metrics.measure()
        self.assertEqual(7, len(values["versions"]))
        self.assertEqual(1, len(set(values["versions"].values())))
        self.assertTrue(values["unreal_copies_match"])
        self.assertIn("sx_editor", values["commands"]["MCP"])
        self.assertIn("ue_session", values["commands"]["Unreal"])
        self.assertGreater(values["rust"]["test_attributes"], 0)
        with TemporaryDirectory() as temp, patch.object(metrics, "measure", return_value=values):
            root = Path(temp)
            path = root / "docs/VERIFIED.md"
            path.parent.mkdir()
            original = f"old\n{metrics.START}\n{metrics.END}\n"
            path.write_text(original, encoding="utf-8")
            state = root / "docs/STATE_MEASURED.md"
            state.write_text(original, encoding="utf-8")
            with redirect_stderr(StringIO()), redirect_stdout(StringIO()):
                self.assertEqual(1, metrics.main(["--check"], root))
                self.assertEqual(original, metrics.read(path))
                self.assertEqual(0, metrics.main(["--write", "--base-commit", "a" * 40], root))
                with patch.object(metrics.subprocess, "run", side_effect=AssertionError("Git required")):
                    self.assertEqual(0, metrics.main(["--write"], root))
                self.assertEqual(0, metrics.main(["--check"], root))
                self.assertIn(metrics.markdown(values), metrics.read(path))
                self.assertIn("a" * 40, metrics.read(state))
                self.assertIn(values["sha256"], metrics.read(state))
                state.write_text(original, encoding="utf-8")
                self.assertEqual(1, metrics.main(["--check"], root))
                self.assertEqual(original, metrics.read(state))
                self.assertEqual(0, metrics.main(["--write"], root))
                values["sha256"] = "0" * 64
                self.assertEqual(1, metrics.main(["--check"], root))

    def test_digest_detects_same_length_change_and_normalizes_crlf(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for name in (*metrics.version_sync.FILES, "LICENSE", "agents/factory.json",
                         "tools/streamxr_mcp_server.js", "frontend/src-tauri/src/knowledge_seed.tool.json",
                         "unreal-bridge/a.py", "blender-bridge/b.py", "figma-bridge/c.js"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"v1\r\n")
            digest = metrics.source_digest(root)
            path.write_bytes(b"v1\n")
            self.assertEqual(digest, metrics.source_digest(root))
            path.write_bytes(b"v2\n")
            self.assertNotEqual(digest, metrics.source_digest(root))


if __name__ == "__main__":
    unittest.main()
