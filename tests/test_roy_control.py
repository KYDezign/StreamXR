"""Offline receiver tests. No real credentials or Telegram operations."""
from pathlib import Path
import sqlite3
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

from streamxr.roy import control
from streamxr.roy.transport import TransportError

NAME = "RoyStreamXRBot"
FAKE = "22:" + "x" * 24


class ControlTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.stop = Event()
        self.events = []
        self.mock("home", return_value=self.root)
        self.core = self.mock("Core").return_value
        self.core.projects.return_value = [{"id": "p", "name": "Demo"}]
        self.telegram = self.mock("Telegram")
        self.api = self.telegram.return_value
        self.api.me.return_value = {"id": 22, "username": NAME, "is_bot": True}
        self.api.webhook.return_value = {"url": ""}
        self.api.updates.side_effect = [[], TransportError(409)]
        self.saved = self.mock("vault.save_token")
        self.has = self.mock("vault.has_token", return_value=False)
        self.load = self.mock("vault.load_token", return_value=FAKE)

    def mock(self, name, **opts):
        p = patch("streamxr.roy.control." + name, **opts)
        self.addCleanup(p.stop)
        return p.start()

    def emit(self, kind, value):
        self.events.append((kind, value))

    def run_bot(self, token=FAKE, name=NAME, rights=None):
        control.supervise(token, name, {"p": "read"} if rights is None else rights, self.stop, self.emit)
        self.assertNotIn(FAKE, repr(self.events))
        self.assertEqual(self.events[-1], ("link", ""))
        for path in self.root.glob("roy.sqlite3*"):
            self.assertNotIn(FAKE.encode(), path.read_bytes())

    def test_refuse_foreign_before_webhook_poll_or_write(self):
        self.api.me.return_value["username"] = "SomeOtherBot"
        self.run_bot()
        self.api.webhook.assert_not_called()
        self.api.commands.assert_not_called()
        self.api.updates.assert_not_called()
        self.saved.assert_not_called()

    def test_wrong_roy_and_numeric_id(self):
        self.run_bot(name="AnotherRoyBot")
        self.api.me.return_value["id"] = 23
        self.run_bot()
        self.api.webhook.assert_not_called()
        self.saved.assert_not_called()

    def test_webhook_stays_intact(self):
        self.api.webhook.return_value["url"] = "[скрыт]"
        self.run_bot()
        self.api.updates.assert_not_called()
        self.api.commands.assert_not_called()
        self.saved.assert_not_called()

    def test_conflict_before_registration(self):
        self.api.updates.side_effect = TransportError(409)
        self.run_bot()
        self.assertEqual(self.api.updates.call_count, 1)
        self.api.commands.assert_not_called()
        self.saved.assert_not_called()

    def test_setup_permissions_link_and_stop_on_conflict(self):
        self.run_bot(name="@" + NAME.lower())
        self.saved.assert_called_once_with(FAKE)
        self.assertEqual(self.api.updates.call_count, 2)
        self.assertTrue(any(kind == "error" for kind, _ in self.events))
        link = next(v for k, v in self.events if k == "link" and v)
        self.assertTrue(link.startswith("tg://resolve?domain=roystreamxrbot&start="))
        self.assertNotIn(link.split("start=")[1].encode(), (self.root / "roy.sqlite3").read_bytes())
        self.assertEqual(control.read_setup()[1:], ({"p": "read"}, False, NAME.lower()))

    def test_first_pair_only_via_link_and_no_group(self):
        def updates(offset, timeout):
            if timeout == 0:
                return []
            if offset > 0:
                self.stop.set()
                return []
            key = next(v for k, v in self.events if k == "link" and v).partition("start=")[2]
            return [{"update_id": n, "message": {"chat": {"id": n, "type": t},
                     "from": {"id": n, "is_bot": False}, "text": cmd}} for n, t, cmd in (
                     (1, "private", "/start"), (2, "group", "/start " + key),
                     (3, "private", "/start " + key), (4, "private", "/start " + key))]
        self.api.updates.side_effect = updates
        self.run_bot()
        self.assertEqual(self.api.send.call_count, 1)
        self.assertEqual(self.api.send.call_args.args[0], 3)
        self.assertIn(("linked", "@" + NAME), self.events)
        with sqlite3.connect(self.root / "roy.sqlite3") as db:
            self.assertEqual(dict(db.execute("SELECT k,v FROM meta"))["owner"], "3")
        db.close()

    def test_no_unknown_rights_or_accepted_hidden_project(self):
        for rights in ({"other": "read"}, {"p": "admin"}, {"p": "knowledge_write"}):
            self.run_bot(rights=rights)
        self.telegram.assert_not_called()
        self.saved.assert_not_called()

    def test_saved_key_not_overwritten(self):
        self.has.return_value = True
        self.run_bot(token="", rights={})
        self.load.assert_called_once()
        self.saved.assert_not_called()
        self.assertEqual(control.read_setup()[1], {})

    def test_startup_recovers_before_pairing_and_does_not_ignore_conflict(self):
        self.api.updates.side_effect = [TransportError(429, 13), [], TransportError(409)]
        self.api.me.side_effect = [TransportError(0), TransportError(503)] + 2 * [self.api.me.return_value]
        with patch.object(self.stop, "wait") as wait:
            self.run_bot()
            self.assertEqual([x.args[0] for x in wait.call_args_list], [2, 4, 13])
        self.assertEqual(self.api.commands.call_count, 1)
        self.assertEqual(self.saved.call_count, 1)
        self.assertTrue(any(kind == "error" for kind, _ in self.events))

    def test_transient_error_and_revocation(self):
        self.api.updates.side_effect = [[], TransportError(429, 9), TransportError(401)]
        with patch.object(self.stop, "wait") as wait:
            self.run_bot()
            wait.assert_called_once_with(9)
        self.assertEqual(self.api.updates.call_count, 3)

    def test_safe_exception(self):
        self.api.me.side_effect = RuntimeError(FAKE)
        self.run_bot()
        self.assertTrue(any(k == "error" for k, _ in self.events))

    def test_setup_without_token_and_preexisting_lock(self):
        self.run_bot(token="")
        with control.vault.exclusive_run(self.root / "receiver.lock"):
            self.run_bot()
        self.telegram.assert_not_called()
        self.saved.assert_not_called()


if __name__ == "__main__":
    unittest.main()
