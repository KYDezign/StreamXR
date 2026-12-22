"""An owner order may fill only an empty passport at the authorized project."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from streamxr.roy import core


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve(strict=True)
        self.card = dict(id='p1', name='Example', path='', description='D:/somewhere/else')
        self.client = core.Core()
        self.applied = []
        self.pending = {}
        self.commit = True
        self.enterContext(patch.object(self.client, "status", return_value={"project":"Example"}))
        self.enterContext(patch.object(core, "_call", side_effect=self.call))

    def call(self, tool, args):
        if tool == "sx_action":
            action = args["action"]
            self.assertEqual(args["arguments"]["id"],"p1")
            self.applied.append(action)
            key = f"{len(self.applied):032x}"
            result = self.card.copy()
            if action == "connect_project":
                result["path"] = args["arguments"]["path"]
                if self.commit:
                    self.card = result.copy()
            self.pending[key] = dict(id=key,action=action,status='answered',data=result)
            return f"действие поставлено: {key} ({action})"
        self.assertEqual(tool, 'sx_result')
        return json.dumps(self.pending.pop(args["id"]))

    def bind(self):
        return self.client.ensure_workspace("p1","Example",self.root)

    def test_confirm_reopen_and_no_duplicate(self):
        self.assertTrue(self.bind())
        self.assertEqual(self.card["path"],self.root.as_posix())
        self.assertTrue(self.bind())
        self.assertEqual(self.applied.count("connect_project"),1)

    def test_stale_success_does_not_confirm_binding(self):
        self.commit = False
        with self.assertRaises(core.CoreError):
            self.bind()
        self.assertEqual(self.applied,["read_project","connect_project","read_project"])

    def test_no_rebinding_or_switch(self):
        self.card["path"] = str(self.root / "different")
        with self.assertRaises(core.CoreError):
            self.bind()
        self.card["path"] = ""
        self.client.status.return_value = {"project":"Other"}
        with self.assertRaises(core.CoreError):
            self.bind()
        self.assertEqual(self.applied,["read_project","read_project"])
