import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch


class UnrealResultTest(unittest.TestCase):
    def test_success_and_failure_return_to_the_registered_session(self):
        path = Path(__file__).resolve().parents[1] / "unreal-bridge" / "streamxr_unreal.py"
        spec = importlib.util.spec_from_file_location("streamxr_unreal_test", path)
        bridge = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"unreal": MagicMock()}), patch("builtins.open", unittest.mock.mock_open()):
            spec.loader.exec_module(bridge)
        bridge.STATE["session"] = "practice-session"
        commands = [{"id": "read", "tool": "ue_session"}, {"id": "bad", "tool": "missing"}]
        with patch.object(bridge, "get", return_value={"commands": commands}), patch.object(bridge, "post") as post:
            with patch.dict(bridge.TOOLS, {"ue_session": lambda args: {"level": "/Game/Example"}}):
                bridge.tick(0.1)
        results = [payload for (route, payload), _ in post.call_args_list if route == "/result"]
        self.assertEqual([(r["session"], r["id"], r["ok"]) for r in results],
                         [("practice-session", "read", True), ("practice-session", "bad", False)])
        self.assertEqual(results[0]["data"]["level"], "/Game/Example")
