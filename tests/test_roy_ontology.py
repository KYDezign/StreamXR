"""План не доказывает исполнение. Используем только синтетические записи."""
from copy import deepcopy
import json
import unittest

from streamxr.roy import ontology, semantics


def step(seq=1, **changes):
    return dict({"seq": seq, "role": "coder", "task": "PRIVATE_TASK_Пример",
                 "criterion": "PRIVATE_CONDITION_Работает", "kind": "answer"}, **changes)


def observed():
    graph = ontology.build_plan("one", 7, [step(unit="cm", dimension="length")])
    for key, cls in (("proof","Evidence"), ("sample","Observation"), ("model","Representation"),
                     ("item","Asset"), ("version","Revision"), ("origin","Source")):
        row = graph["nodes"][key] = {"type": cls, "project": "one"}
        if cls in ("Evidence", "Observation", "Revision", "Source"):
            row["digest"] = "b" * 64
    graph["nodes"]["sample"].update(value=3.25, dimension="length", unit="cm",
        time="2026-01-01T00:00:00Z",quality="demo",source="origin",revision="version")
    reviewer = next(e[2] for e in graph["edges"] if e[1]=="reviewedBy")
    graph["nodes"]["proof"].update(verifier=reviewer,method="fixture",verdict="unknown")
    graph["nodes"]["model"].update(dimension="length", unit="cm")
    graph["edges"].extend([
        ["step:1","hasEvidence","proof"], ["proof","supports","criterion:1"],
        ["proof","basedOn","sample"], ["sample","observedWith","tool:sx_read"],
        ["sample","observedIn","model"], ["model","represents","item"],
        ["model","derivedFrom","version"], ["version","fromSource","origin"],
    ])
    return graph


class OntologyTests(unittest.TestCase):
    def test_plan_is_deterministic_scoped_and_contains_no_task_text_or_claims(self):
        rows = [step(), step(2, role="roy-figma", task="PRIVATE_TASK_Токены"), step(3)]
        graph = ontology.build_plan("one", 7, rows)
        payload = json.dumps(graph, ensure_ascii=False)
        self.assertNotIn("PRIVATE_", payload)
        self.assertNotIn("Evidence", payload)
        self.assertEqual(json.loads(payload), ontology.build_plan("one", "7", rows))
        self.assertIn(["step:2","usesSkill","skill:figma-tokens"], graph["edges"])
        self.assertIn(["step:3","dependsOn","step:1"], graph["edges"])
        self.assertIn(["step:3","dependsOn","step:2"], graph["edges"])
        self.assertRaises(ValueError, ontology.validate_graph, graph, project_id="other")

    def test_explicit_independent_branches_and_cycles(self):
        rows = [step(), step(2, depends_on=[]), step(3, depends_on=[1,2])]
        graph = ontology.build_plan("one", 7, rows)
        self.assertNotIn(["step:2","dependsOn","step:1"], graph["edges"])
        graph["edges"].append(["step:1","dependsOn","step:3"])
        self.assertRaises(ValueError, ontology.validate_graph, graph)
        for deps in ([1,1], [True], [3], [4], [-1], "1", None):
            with self.subTest(deps=deps):
                self.assertRaises(ValueError, ontology.build_plan, "one", 7, rows[:2]+[step(3, depends_on=deps)])

    def test_bad_input_and_scope_injection(self):
        for rows in ([], [step(2)], [step(),step()], [step(i) for i in range(1,10)], [None],
                     [step(True)], [step(task="")], [step(criterion=None)], [step(role="unknown")],
                     [step(reviewer="coder")], [step(project_id="other")], [step(goal=8)],
                     [step(kind="shell")], [step(unit="m")], [step(dimension="angle", unit="kg")]):
            with self.subTest(rows=rows):
                self.assertRaises(ValueError, ontology.build_plan, "one", 7, rows)
        for project in ("../other", "", None, True, {}):
            self.assertRaises(ValueError, ontology.build_plan, project, 7, [step()])

    def test_semantic_assignment_overrides_keywords_and_requires_qualified_reviewer(self):
        row = step(role="unreal", reviewer="verifier", task="Проверить структуру",
                   work_type="unreal_blueprint", kind="action")
        graph = ontology.build_plan("one", 7, [row])
        self.assertIn(["step:1","usesSkill","skill:ue-dsl"], graph["edges"])
        self.assertIn(["step:1","reviewedBy","roy-verifier"], graph["edges"])
        self.assertEqual(graph["nodes"]["step:1"]["work_type"], "unreal_blueprint")
        for patch in ({"role":"office"}, {"reviewer":"unreal"}, {"work_type":"invented"}):
            self.assertRaises(ValueError, ontology.build_plan, "one", 7, [{**row, **patch}])

    def test_legacy_contract_preserves_optional_skill_and_capability(self):
        entry, text = semantics.contract("coder", "Пример", include_skill=False)
        self.assertEqual(text, "")
        self.assertNotIn("skill", entry)
        self.assertEqual(entry["agent"], "roy-coder")
        self.assertTrue(all(tool["capability"] == "mcp.authenticated.read" for tool in entry["readTools"]))

    def test_unrelated_skill_tool_or_capability_is_rejected_even_when_real(self):
        graph = ontology.build_plan("one", 7, [step(),step(2,role="blender")])
        for edge in (["step:1","usesTool","tool:blender_stats"],
                     ["step:1","usesTool","tool:sx_read"],
                     ["step:1","requires","cap:blender.read"],
                     ["step:1","usesSkill","skill:missing"]):
            trial = deepcopy(graph)
            trial["edges"].append(edge)
            self.assertRaises(ValueError, ontology.validate_graph, trial)
        for relation in ("usesSkill", "requires"):
            trial = deepcopy(graph)
            edges = [e for e in trial["edges"] if e[1] == relation]
            edges[0][2], edges[-1][2] = edges[-1][2], edges[0][2]
            self.assertRaises(ValueError, ontology.validate_graph, trial)
        graph["nodes"]["skill:anchor-drift"]["sha256"] = "0"*64
        self.assertRaises(ValueError, ontology.validate_graph, graph)

    def test_evidence_requires_a_connected_source_and_matching_project(self):
        graph = observed()
        ontology.validate_graph(graph, project_id="one")
        for key in ("sample","item","model","version","origin","proof"):
            trial = deepcopy(graph)
            trial["nodes"][key]["project"] = "other"
            self.assertRaises(ValueError, ontology.validate_graph, trial)
        for index in range(1,9):
            trial = deepcopy(graph)
            trial["edges"].pop(-index)
            self.assertRaises(ValueError, ontology.validate_graph, trial)
        graph["nodes"]["unlinked"] = {"type":"Asset","project":"one"}
        self.assertRaises(ValueError, ontology.validate_graph, graph)

    def test_units_do_not_convert_implicitly_or_accept_nonfinite_observations(self):
        for patch in ({"value":True}, {"value":float("inf")}, {"value":float("nan")},
                      {"unit":"m"}, {"unit":"unknown"}, {"dimension":"mass"}):
            trial = observed()
            trial["nodes"]["sample"].update(patch)
            self.assertRaises(ValueError, ontology.validate_graph, trial)
