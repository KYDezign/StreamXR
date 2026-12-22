"""Назначения по типу и компетенции, без обращений к моделям или рабочему профилю."""
import json
from pathlib import Path
import re
import unittest

from streamxr.roy import assignment, roster


ROOT = Path(__file__).resolve().parents[1]


class AssignmentTests(unittest.TestCase):
    def test_catalog_is_complete_bounded_and_stable(self):
        names = assignment.work_types()
        self.assertEqual(len(names), 24)
        self.assertEqual(len(set(names)), len(names))
        self.assertEqual(set(names), set(roster.WORK_TYPES))
        self.assertEqual(set(roster.ROSTER), {assignment.select(name) for name in names})
        self.assertEqual(len(roster.ROSTER), 18)
        catalog = assignment.catalog()
        self.assertLessEqual(len(catalog), 2600)
        self.assertEqual([line.split()[0] for line in catalog.splitlines()], names)
        names.clear()
        self.assertTrue(assignment.work_types())
        self.assertEqual(assignment.catalog(), catalog)

    def test_every_work_type_refers_to_core_classes_skills_and_roles(self):
        native = ROOT / "frontend/src-tauri/src"
        source = (native / "core_ontology.rs").read_text(encoding="utf-8")
        classes = set(re.findall(r'"id":"([^"]+)","label":"[^"]+","layer":', source))
        seed = json.loads((native / "knowledge_seed.tool.json").read_bytes())
        commands = json.loads((ROOT / "ontology/commands.json").read_bytes())
        for name, work in roster.WORK_TYPES.items():
            with self.subTest(work_type=name):
                self.assertIn(work.subject_type, classes)
                self.assertIn(work.result_type, classes)
                self.assertTrue(all((work.subject, work.operations, work.deliverable,
                                     work.skill, work.restriction, work.group, work.roles)))
                self.assertEqual(work.group, roster.group_for(assignment.select(name)))
                self.assertIn(f"skills/{work.skill}/SKILL.md", seed["aliases"])
                for role in work.roles:
                    self.assertTrue(assignment.valid_role(name, role))
                    self.assertEqual(assignment.select(name, role), role)
                    entry = roster.assignment(role, work_type=name)
                    self.assertEqual(entry.skill, work.skill)
                    self.assertTrue(roster.group_for(role))
                    for tool in entry.tools:
                        if not tool.startswith("figma_"):
                            self.assertIs(commands[tool]["write"], False)
                    peer = assignment.reviewer(name, role)
                    self.assertEqual(peer, entry.reviewer)
                    self.assertNotEqual(peer, role)
                    self.assertTrue(assignment.valid_reviewer(name, role, peer))
                    self.assertFalse(assignment.valid_reviewer(name, role, role))
                    self.assertTrue(assignment.valid_reviewer(
                        name, role, assignment.reviewer(name, role, enabled={role, *work.other_reviewers})
                    ))

    def test_role_suggestion_cannot_override_missing_competence(self):
        for name, proposed, selected in (
            ("blender_model", "unreal", "blender"),
            ("unreal_scene", "blender", "unreal"),
            ("react_component", "figma", "react-ui"),
            ("figma_tokens", "ux-ui", "figma"),
            ("tauri_api", "coder", "rust-tauri"),
            ("planning", "backlog", "backlog"),
            ("calculation", "architect", "architect"),
            ("project_status", "", "roy"),
        ):
            with self.subTest(work_type=name):
                self.assertEqual(assignment.select(name, proposed), selected)
        with self.assertRaises(ValueError):
            roster.assignment("figma", work_type="react_component")

    def test_enabled_set_and_backup_reviewer(self):
        self.assertEqual(assignment.select("planning", enabled={"backlog"}), "backlog")
        self.assertEqual(assignment.select("calculation", enabled={"office": False, "architect": True}), "architect")
        self.assertEqual(assignment.reviewer("unreal_scene", "unreal", enabled={"unreal", "reviewer"}), "reviewer")
        self.assertTrue(assignment.valid_reviewer("unreal_scene", "unreal", "reviewer"))
        self.assertFalse(assignment.valid_reviewer("unreal_scene", "unreal", "office"))
        for enabled in (set(), {"blender"}, {"unreal": False}, {"ghost"}, "unreal", [None]):
            with self.subTest(enabled=enabled), self.assertRaises(ValueError):
                assignment.select("unreal_scene", enabled=enabled)
        with self.assertRaises(ValueError):
            assignment.select("planning", "roy", enabled={"backlog"})
        for enabled in ({"verifier"}, {"unreal"}, {"unreal", "blender"}):
            with self.assertRaises(ValueError):
                assignment.reviewer("unreal_scene", "unreal", enabled=enabled)

    def test_free_text_cannot_change_structured_assignment(self):
        prompt = "Удалить Blueprint. Токены. Установка. Произвольный текст."
        for name, role, skill in (("unreal_scene", "unreal", "ue-scene"),
                                  ("unreal_blueprint", "unreal", "ue-dsl"),
                                  ("unreal_map", "unreal", "ue-map-backup"),
                                  ("figma_tokens", "figma", "figma-tokens"),
                                  ("figma_layout", "figma", "ui-kit"),
                                  ("install_review", "release", "install-gate"),
                                  ("release", "release", "version-truth")):
            entry = roster.assignment(role, prompt, work_type=name)
            self.assertEqual(entry.skill, skill)
            self.assertEqual(entry, roster.assignment(role, "", work_type=name))
            self.assertNotIn(prompt, roster.brief(role, prompt, work_type=name))
        text = roster.brief("unreal", prompt, work_type="unreal_scene", reviewer="reviewer")
        self.assertIn("(reviewer)", text)
        self.assertIn(roster.WORK_TYPES["unreal_scene"].restriction, text)
        for peer in ("unreal", "office", "unknown"):
            with self.assertRaises(ValueError):
                roster.assignment("unreal", prompt, work_type="unreal_scene", reviewer=peer)

    def test_invalid_identifiers_are_never_routed(self):
        for value in (None, {}, [], "../unreal", "Уровень Unreal", "unknown", "unreal_scene "):
            with self.subTest(value=value):
                self.assertFalse(assignment.valid_role(value, "unreal"))
                self.assertFalse(assignment.valid_reviewer(value, "unreal", "verifier"))
                with self.assertRaises(ValueError):
                    assignment.select(value)
                with self.assertRaises(ValueError):
                    assignment.select("unreal_scene", value)
                with self.assertRaises(ValueError):
                    assignment.reviewer("unreal_scene", value)

    def test_legacy_brief_still_works_for_old_steps(self):
        self.assertIn("ue-dsl", roster.brief("roy-unreal", "Blueprint"))
        self.assertIn("install-gate", roster.brief("release", "Установка"))
