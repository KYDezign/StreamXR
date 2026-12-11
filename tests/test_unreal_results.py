import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch


class UnrealResultTest(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "unreal-bridge" / "streamxr_unreal.py"
        spec = importlib.util.spec_from_file_location("streamxr_unreal_test", path)
        self.bridge = importlib.util.module_from_spec(spec)
        self.unreal = MagicMock()
        with patch.dict(sys.modules, {"unreal": self.unreal}):
            spec.loader.exec_module(self.bridge)

    def test_success_and_failure_return_to_the_registered_session(self):
        bridge = self.bridge
        bridge.STATE["session"] = "practice-session"
        commands = [{"id": "read", "tool": "ue_session"}, {"id": "bad", "tool": "missing"}]
        with patch.object(bridge, "get", return_value={"commands": commands}), patch.object(bridge, "post") as post:
            with patch.dict(bridge.TOOLS, {"ue_session": lambda args: {"level": "/Game/Example"}}):
                bridge.tick(0.1)
        results = [payload for (route, payload), _ in post.call_args_list if route == "/result"]
        self.assertEqual([(r["session"], r["id"], r["ok"]) for r in results],
                         [("practice-session", "read", True), ("practice-session", "bad", False)])
        self.assertEqual(results[0]["data"]["level"], "/Game/Example")
        events = self.unreal.StreamXRActivity.publish.call_args_list
        self.assertEqual([c.args[:2] for c in events], [
            ("heartbeat", ""), ("start", "ue_session"), ("ok", "ue_session"),
            ("start", "missing"), ("error", "missing")])

    def test_play_session_does_not_call_editor_only_actor_api(self):
        ue = self.unreal
        ue.get_editor_subsystem.return_value.get_game_world.return_value.get_path_name.return_value = "/Game/PIE.Map"
        ue.GameplayStatics.get_all_actors_of_class.return_value = [1, 2]
        result = self.bridge.t_session({})
        self.assertEqual(result["actors"], 2)
        self.assertTrue(result["playing"])
        self.bridge.EAL.get_all_level_actors.assert_not_called()
        self.bridge.EAL.get_selected_level_actors.assert_not_called()

    def test_connect_is_idempotent_and_disconnect_removes_both_callbacks(self):
        bridge = self.bridge
        with patch.object(bridge, "t_session", return_value={"project": "Example.uproject"}), \
             patch.object(bridge, "post", return_value={"session": "A"}) as relay:
            self.assertEqual(bridge.connect(), "A")
            self.assertEqual(bridge.connect(), "A")
            self.assertEqual(relay.call_count, 1)
        with patch.object(bridge, "post") as relay:
            bridge.disconnect()
            bridge.disconnect()
            relay.assert_called_once_with("/disconnect", {"session": "A"})
        self.unreal.register_slate_post_tick_callback.assert_called_once()
        self.unreal.unregister_slate_post_tick_callback.assert_called_once()
        self.unreal.unregister_python_shutdown_callback.assert_called_once()
        self.assertIsNone(bridge.STATE["session"])

    def test_stream_restart_requires_new_handshake_before_poll(self):
        bridge = self.bridge
        bridge.STATE["session"] = "expired"
        with patch.object(bridge.time, "monotonic", side_effect=[10, 11, 14, 18]), \
             patch.object(bridge, "t_session", return_value={"project": "New.uproject"}), \
             patch.object(bridge, "read_token", return_value="test-only"), \
             patch.object(bridge, "post", side_effect=[bridge.RelayRejected("expired"), {"session": "fresh"}, {"alive": True}]) as relay, \
             patch.object(bridge, "get", return_value={"commands": []}) as poll:
            bridge.tick(0)
            self.assertIsNone(bridge.STATE["session"])
            bridge.tick(0)
            bridge.tick(0)
            self.assertEqual(bridge.STATE["session"], "fresh")
            bridge.tick(0)
            poll.assert_called_once_with("/poll?session=fresh")
            self.assertEqual([call.args[0] for call in relay.call_args_list], ["/heartbeat", "/hello", "/heartbeat"])
        self.unreal.register_slate_post_tick_callback.assert_called_once()

    def test_local_scene_check_keeps_polling(self):
        bridge = self.bridge
        bridge.STATE["session"] = "active"
        self.unreal.StreamXRActivity.take_request.return_value = "check"
        with patch.object(bridge, "t_session", return_value={"actors": 17, "selected": 2}), patch.object(bridge, "post"), patch.object(bridge, "get", return_value={"commands": []}) as poll:
            bridge.tick(0)
        poll.assert_called_once_with("/poll?session=active")
        self.assertIn("17 объектов", self.unreal.StreamXRActivity.publish.call_args_list[0].args[1])

    def test_reconnect_uses_new_session(self):
        bridge = self.bridge
        bridge.STATE["session"] = "previous"
        self.unreal.StreamXRActivity.take_request.return_value = "reconnect"
        with patch.object(bridge, "read_token", return_value="fixture"), patch.object(bridge, "t_session", return_value={"project":"Fixture.uproject"}), patch.object(bridge, "post", side_effect=[{}, {"session":"new"}]) as relay:
            bridge.tick(0)
        self.assertEqual(bridge.STATE["session"], "new")
        self.assertEqual([call.args[0] for call in relay.call_args_list], ["/disconnect", "/hello"])
