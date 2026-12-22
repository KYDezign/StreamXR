"""Проверка графа назначений по поставляемым реестрам, без вызова инструментов."""
from dataclasses import asdict
import json
from pathlib import Path
import re
import unittest

from streamxr.roy import roster
from streamxr.roy.bot import ROLES


ROOT = Path(__file__).resolve().parents[1]
RUST = ROOT / "frontend/src-tauri/src"


class RosterTests(unittest.TestCase):
    def test_exact_coverage(self):
        keys = {key for key, _, _ in ROLES}
        self.assertEqual(keys | {"roy"}, set(roster.ROSTER))
        self.assertCountEqual([key for _, group in roster.GROUPS for key in group], keys)
        self.assertLessEqual(set(roster.SPECIALTIES), keys)
        self.assertLessEqual(len(roster.team()), 1450)
        for key in keys:
            self.assertIn(roster.ROSTER[key].title, roster.team())

    def test_references_and_read_only_tools(self):
        commands = json.loads((ROOT / "ontology/commands.json").read_bytes())
        skills = json.loads((RUST / "knowledge_seed.tool.json").read_bytes())["aliases"]
        gate = (RUST / "core_gate.rs").read_text(encoding="utf-8")
        bridge = (RUST / "figma_bridge.rs").read_text(encoding="utf-8")
        read = gate.split('return String::from("figma.read")')[0].rsplit("matches!(tool,", 1)[1]
        figma = set(re.findall(r'"(figma_\w+)"', read)) & set(re.findall(r'"name"\s*:\s*"(figma_\w+)"', bridge))
        for key, base in roster.ROSTER.items():
            profile = "roy" if key == "roy" else "roy-" + key
            self.assertTrue((ROOT / "agents" / (profile + ".md")).is_file())
            for entry in [base] + [e for _, e in roster.SPECIALTIES.get(key, ())]:
                with self.subTest(role=key, skill=entry.skill):
                    self.assertIn(entry.reviewer, roster.ROSTER)
                    self.assertNotEqual(entry.reviewer, key)
                    path = f"skills/{entry.skill}/SKILL.md"
                    self.assertIn(path, skills)
                    self.assertTrue((ROOT / path).is_file())
                    self.assertTrue(entry.tools)
                    for tool in entry.tools:
                        if tool.startswith("figma_"):
                            self.assertIn(tool, figma)
                        else:
                            self.assertIs(commands[tool]["write"], False)
                    self.assertTrue(all(asdict(entry).values()))

    def test_briefs_are_bounded_and_do_not_echo_task(self):
        for key, entry in roster.ROSTER.items():
            text = roster.brief(key, "PRIVATE_VALUE" * 100)
            self.assertNotIn("PRIVATE_VALUE", text)
            self.assertEqual(text, roster.brief(key, ""))
            self.assertLessEqual(len(text), 650)
            for part in (entry.result, entry.evidence, entry.skill, entry.reviewer, *entry.tools):
                self.assertIn(part, text)
        with self.assertRaises(ValueError):
            roster.brief("unknown", "Unreal")

    def test_task_specific_choice_preserves_role_and_safety_priority(self):
        for role, task, expected in (("roy-figma", "Токены цвета", "figma-tokens"),
                                     ("unreal", "Blueprint", "ue-dsl"),
                                     ("unreal", "Удалить Blueprint", "ue-map-backup"),
                                     ("release", "Установка", "install-gate")):
            text = roster.brief(role, task)
            self.assertIn(expected, text)
            self.assertLessEqual(len(text), 650)
        self.assertNotIn("ue-dsl", roster.brief("office", "Доклад о Blueprint"))


if __name__ == "__main__":
    unittest.main()
