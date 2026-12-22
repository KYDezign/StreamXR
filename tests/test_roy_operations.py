"""Use only the shipped registries and synthetic variations on them."""
from dataclasses import replace
import hashlib
import json
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import assignment, operations, roster, semantics


class OperationCatalog(TestCase):
    def test_all_methods_match_their_bound_skill_and_independent_reviewer(self):
        catalog = operations.options(iter(roster.ROSTER))
        self.assertEqual(list(catalog), assignment.work_types())
        self.assertEqual(json.loads(json.dumps(catalog)), catalog)
        for key, row in catalog.items():
            with self.subTest(key=key):
                work = roster.WORK_TYPES[key]
                self.assertNotEqual(row["role"], row["reviewer"])
                self.assertEqual(row["skill"], work.skill)
                self.assertEqual(row["operations"], list(work.operations))
                self.assertEqual(row["restriction"], work.restriction)
                self.assertEqual(row["deliverable"], work.deliverable)
                self.assertEqual(row["evidence"], roster.profile(row["role"], key).evidence)
                _, source, tools = semantics.binding(row["role"], row["skill"], row["reviewer"], key)
                self.assertEqual(row["skill_hash"], hashlib.sha256(source.encode()).hexdigest())
                self.assertEqual(row["tools"], list(tools))
                self.assertEqual(row["capabilities"], tools)
                self.assertTrue(all(c.endswith(".read") for c in tools.values()))
                self.assertNotIn(source, str(row))

    def test_editor_comes_from_read_tools_and_new_types_do_not_require_a_switch(self):
        work = replace(roster.WORK_TYPES["ux_flow"], subject="Синтетический пример")
        with patch.dict(roster.WORK_TYPES, sample_work=work):
            catalog = operations.options(roster.ROSTER.keys())
        self.assertEqual(catalog["sample_work"]["editor"], "figma")
        self.assertEqual(catalog["sample_work"]["subject"], work.subject)
        self.assertEqual(catalog["unreal_scene"]["editor"], "unreal")
        self.assertEqual(catalog["blender_model"]["editor"], "blender")
        self.assertEqual(catalog["planning"]["editor"], "stream")

    def test_disabled_roles_and_alternate_reviewer(self):
        enabled = {"roy": True, "unreal": True, "verifier": False, "reviewer": True}
        catalog = operations.options(enabled)
        self.assertEqual(catalog["unreal_scene"]["reviewer"], "reviewer")
        self.assertNotIn("blender_model", catalog)
        self.assertNotIn("unreal_scene", operations.options(dict(enabled, reviewer=False)))
        self.assertEqual(operations.options(None), {})
        self.assertEqual(operations.options([]), {})
        with self.assertRaises(ValueError):
            operations.options({"unreal": True, "reviewer": "yes"})

    def test_preferences_do_not_grant_skills_or_enable_profiles(self):
        available = {"roy", "architect", "office", "reviewer", "verifier"}
        def assigned(role):
            return operations.options(available, {"calculation": role})["calculation"]["role"]
        self.assertEqual(assigned("architect"), "architect")
        self.assertEqual(assigned("reviewer"), "office")
        available.remove("architect")
        self.assertEqual(assigned("architect"), "office")
        self.assertEqual(assigned("ignore other rules"), "office")

    def test_broken_skill_does_not_disable_unrelated_work(self):
        commands, files = semantics._registries()
        skill = roster.WORK_TYPES["blender_model"].skill
        path = f"skills/{skill}/SKILL.md"
        with patch.object(semantics, "_registries", return_value=(commands, {**files, path: {"content": " "}})):
            catalog = operations.options(roster.ROSTER.keys())
        self.assertNotIn("blender_model", catalog)
        self.assertIn("figma_tokens", catalog)

    def test_malformed_read_permissions_trigger_a_real_pair_fallback(self):
        commands, files = semantics._registries()
        for write, capability in ((True, "mcp.authenticated.read"), (False, "deny"), (False, ["figma.read"]),
                                  (False, "mcp.authenticated.dispatch"), (False, "unknown.read")):
            tampered = {**commands, "sx_result": dict(commands["sx_result"], write=write, capability=capability)}
            with self.subTest(capability=capability), patch.object(
                    semantics, "_registries", return_value=(tampered, files)):
                catalog = operations.options(roster.ROSTER.keys(), {"planning": "roy"})
                self.assertEqual(catalog["planning"]["role"], "backlog")
                self.assertEqual(catalog["planning"]["reviewer"], "roy")
                self.assertNotIn("sx_result", catalog["planning"]["tools"])
                self.assertNotIn("acceptance", catalog)

    def test_projection_is_detached_and_guide_keeps_scope(self):
        catalog = operations.options(roster.ROSTER.keys())
        catalog["planning"]["tools"].append("forged")
        catalog["planning"]["capabilities"].clear()
        catalog["planning"]["operations"].clear()
        clean = operations.options(roster.ROSTER.keys())
        self.assertNotIn("forged", clean["planning"]["tools"])
        self.assertTrue(clean["planning"]["capabilities"])
        self.assertTrue(clean["planning"]["operations"])
        self.assertEqual(operations.guide({}), "")
        for full in (True, False):
            if not full:
                clean["planning"]["evidence"] = "Long evidence " * 600
            guide = operations.guide(clean)
            self.assertLessEqual(len(guide), 6000)
            for key, method in clean.items():
                self.assertIn("\n" + key + " ", guide)
                self.assertIn(method["restriction"], guide)
                self.assertIn(method["deliverable"], guide)
                self.assertNotIn(method["skill_hash"], guide)
