"""Регистрация команд и границы статической проверки I-06."""
import copy
import json
import unittest

from scripts import gate_inventory as gate


class GateInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(gate.INVENTORY.read_text(encoding="utf-8"))
        cls.commands = gate.registered_commands((gate.SRC / "lib.rs").read_text(encoding="utf-8"))

    def test_every_registered_command_is_classified_and_resolves(self):
        rows = gate.inventory()
        self.assertEqual(len(rows), len(self.commands))
        self.assertEqual({row["command"] for row in rows}, set(self.commands))
        self.assertTrue(gate.ADMIN <= {r["command"] for r in rows if r["risk"] == "admin"})

    def test_a_new_or_removed_command_requires_a_review(self):
        changed = dict(self.commands, future_tool="lib")
        with self.assertRaisesRegex(ValueError, "future_tool"):
            gate.classify(self.data, changed)
        changed = self.commands.copy()
        del changed["fs_call"]
        with self.assertRaisesRegex(ValueError, "fs_call"):
            gate.classify(self.data, changed)

    def test_duplicate_registration_and_classification_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "fs_call"):
            gate.registered_commands("tauri::generate_handler![files::fs_call, other::fs_call]")
        changed = copy.deepcopy(self.data)
        first = changed["groups"][0]["commands"]
        first.append(first[0])
        with self.assertRaisesRegex(ValueError, "Повтор"):
            gate.classify(changed, self.commands)

    def test_comments_and_strings_are_not_commands(self):
        sample = '''
        // tauri::generate_handler![comment]
        let example = r#"tauri::generate_handler![example]"#;
        .invoke_handler(dispatch_guard::guard(tauri::generate_handler![
            files::fs_call, /* ignored, */ shell_run,
        ]))
        '''
        self.assertEqual(gate.registered_commands(sample), {"fs_call": "files", "shell_run": "lib"})
        with self.assertRaises(ValueError):
            gate.registered_commands(sample + "tauri::generate_handler![second]")
        with self.assertRaises(ValueError):
            gate.registered_commands("tauri::generate_handler![expand!()]")

    def test_handler_requires_the_dispatch_guard_and_audit_before_delegation(self):
        handler = ".invoke_handler(dispatch_guard::guard(tauri::generate_handler![fs_call]))"
        guard = "permit(label, name); core_gate::audit(app, entry); handler(invoke)"
        gate.verify_dispatch(handler, guard)
        for source, wrapper in [(handler.replace("dispatch_guard::guard", ""), guard),
                                (handler, "permit(label, name); handler(invoke); core_gate::audit(app, entry)")]:
            with self.assertRaises(ValueError):
                gate.verify_dispatch(source, wrapper)

    def test_guard_marker_in_comment_or_another_function_is_insufficient(self):
        code = gate.clean('''
            fn fs_call() { /* core_gate::authorize(); */ }
            fn unrelated() { core_gate::authorize(); }
        ''')
        with self.assertRaisesRegex(ValueError, "fs_call"):
            gate.verify_calls(code, "fs_call")

    def test_relabelling_the_owner_route_or_admin_operation_fails(self):
        for command, field, value in [("core_gate_grant_editor_access", "route", "local"),
                                      ("fs_root_set_write", "risk", "read")]:
            changed = copy.deepcopy(self.data)
            group = next(g for g in changed["groups"] if command in g["commands"])
            group[field] = value
            with self.assertRaises(ValueError):
                gate.classify(changed, self.commands)


if __name__ == "__main__":
    unittest.main()
