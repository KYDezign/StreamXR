"""Подбор команды по реальному справочнику. Без профиля, БД и сети."""

import unittest
from unittest.mock import patch

from streamxr.roy import assignment, governance, ontology, planning, roster, semantics


class SemanticTeamTest(unittest.TestCase):
    def plan(self, work_type, enabled, preferences=None):
        work = roster.WORK_TYPES[work_type]
        step = {"work_type": work_type, "task": work.subject, "criterion": work.deliverable, "depends_on": []}
        with patch.object(planning, "_dialog", return_value={"steps": [step]}) as dialog:
            result, = planning.semantic_plan(work.subject, "fixture", enabled, preferences=preferences)
        # У модели нет ни истории проекта, ни возможности назначить исполнителя из ответа.
        self.assertEqual(dialog.call_args.args[2], {"goal": work.subject})
        fields = dialog.call_args.args[3]["properties"]["steps"]["items"]["properties"]
        self.assertEqual(set(fields), {"work_type", "task", "criterion", "depends_on"})
        return result

    def test_planning_retries_another_author_if_first_has_no_reviewer(self):
        # У Роя нет проверяющего, но он вправе проверить работу специалиста по бэклогу.
        step = self.plan("planning", iter(["backlog", "roy"]), {"planning": "roy"})
        self.assertEqual((step["role"], step["reviewer"]), ("backlog", "roy"))
        graph = ontology.build_plan("test", 1, [dict(step, seq=1, kind="answer")])
        self.assertEqual(governance.links(graph, 1, "assignedTo"), ["roy-backlog"])
        self.assertEqual(governance.links(graph, 1, "reviewedBy"), ["roy"])
        self.assertEqual(governance.links(graph, 1, "usesSkill"), ["skill:stream-queue"])
        self.assertEqual(set(governance.links(graph, 1, "usesTool")), {"tool:sx_backlog", "tool:sx_jobs"})

    def test_coordinator_must_be_enabled_before_inference(self):
        for enabled in (None, {"roy": False, "backlog": True, "reviewer": True},
                        {"roy": 0, "backlog": 1}, {"roy": True, "backlog": "Специалист"}):
            with self.subTest(enabled=enabled), patch.object(planning, "_dialog") as dialog:
                with self.assertRaises(governance.InvalidBinding):
                    planning.semantic_plan("Распланируй очередь", "fixture", enabled)
                dialog.assert_not_called()

    def test_experience_only_prioritizes_a_qualified_available_author(self):
        team = {"roy", "architect", "office", "reviewer"}
        self.assertEqual(self.plan("calculation", team)["role"], "office")
        self.assertEqual(self.plan("calculation", team, {"calculation": "architect"})["role"], "architect")
        for role in ("reviewer", "unknown", "roy", ["architect"], None):
            self.assertEqual(self.plan("calculation", team, {"calculation": role})["role"], "office")
        self.assertEqual(self.plan("calculation", team - {"architect"}, {"calculation": "architect"})["role"],
                         "office")
        # Для статуса verifier может быть автором только при отдельном reviewer.
        step = self.plan("project_status", {"roy", "verifier"}, {"project_status": "verifier"})
        self.assertEqual((step["role"], step["reviewer"]), ("roy", "verifier"))
        with self.assertRaises(governance.InvalidBinding):
            self.plan("project_status", {"roy"}, {"project_status": "roy"})

    def test_unverified_tool_excludes_author_and_missing_skill_blocks_step(self):
        commands, files = semantics._registries()
        unsafe = {**commands, "sx_grep": {**commands["sx_grep"], "write": True}}
        team = {"roy", "architect", "office", "reviewer"}
        with patch.object(semantics, "_registries", return_value=(unsafe, files)):
            step = self.plan("calculation", team, {"calculation": "architect"})
            self.assertEqual(step["role"], "office")
        with patch.object(semantics, "_registries", return_value=(commands, {})):
            with self.assertRaises(governance.InvalidBinding):
                self.plan("calculation", team, {"calculation": "architect"})

    def test_distinct_specialties_keep_their_own_skill_and_tools(self):
        for kind, skill, tool in (("figma_tokens", "figma-tokens", "figma_token_snapshot"),
                                  ("figma_layout", "ui-kit", "figma_shot"),
                                  ("unreal_blueprint", "ue-dsl", "ue_dependencies"),
                                  ("unreal_scene", "ue-scene", "ue_tree")):
            with self.subTest(kind=kind):
                step = self.plan(kind, set(roster.ROSTER), {kind: "roy"})
                graph = ontology.build_plan("test", 1, [dict(step, seq=1, kind="action")])
                self.assertEqual(governance.links(graph, 1, "usesSkill"), ["skill:" + skill])
                self.assertIn("tool:" + tool, governance.links(graph, 1, "usesTool"))

    def test_catalog_describes_all_operations_and_default_pairs_remain_stable(self):
        lines = {line.split()[0]: line for line in assignment.catalog().splitlines()}
        for kind, work in roster.WORK_TYPES.items():
            with self.subTest(kind=kind):
                for term in (work.subject, *work.operations, work.deliverable, work.skill):
                    self.assertIn(term, lines[kind])
                role, peer = assignment.select_pair(kind, enabled=set(roster.ROSTER))
                self.assertEqual(role, assignment.select(kind))
                self.assertEqual(peer, assignment.reviewer(kind, role))
