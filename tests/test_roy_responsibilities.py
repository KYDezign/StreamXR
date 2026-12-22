from copy import deepcopy
import unittest

from streamxr.roy import assignment, knowledge_graph as kg, ontology, responsibility, roster, scene_worker


class TeamTests(unittest.TestCase):
    def test_partition_has_no_overlap_or_omission(self):
        self.assertEqual(len(responsibility.index(roster._TEAM)),18)
        for group in ("analyst","expert"):
            bad=deepcopy(roster._TEAM)
            bad["responsibilities"][group]["profiles"].append("blender")
            with self.assertRaises(ValueError):
                responsibility.index(bad)
        bad=deepcopy(roster._TEAM)
        bad["responsibilities"]["engineer"]["profiles"].pop()
        with self.assertRaises(ValueError):
            responsibility.index(bad)

    def test_all_stages_have_checked_owner_and_criteria(self):
        self.assertEqual(set(scene_worker.TITLES),set(responsibility._stages()))
        for name,profile in scene_worker.ROLES.items():
            contract=responsibility.stage(name)
            self.assertEqual(responsibility.for_profile(profile),contract["responsibility"])
            self.assertIn(contract["criterion"],responsibility.stage_guide(name))

    def test_all_work_types_link_to_typed_inputs_outputs_and_different_reviewer(self):
        for key,work in roster.WORK_TYPES.items():
            with self.subTest(key=key):
                role=assignment.select(key)
                reviewer=assignment.reviewer(key,role)
                self.assertNotEqual(role,reviewer)
                step=dict(seq=1,kind="action",work_type=key,role=role,reviewer=reviewer,
                          task="Проверить образец",criterion="Измерить результат")
                graph=ontology.build_plan("example",3,[step])
                self.assertIn(["work:"+key,"produces","result:"+work.result_type],graph["edges"])
                self.assertIn(["work:"+key,"actsOn","subject:"+work.subject_type],graph["edges"])
                graph["nodes"]["work:"+key]["digest"]="0"*64
                with self.assertRaises(ValueError):
                    ontology.validate_graph(graph)

    def test_cross_responsibility_preferred_but_previous_compatible_profile_kept(self):
        self.assertEqual(assignment.reviewer("build","builder"),"verifier")
        self.assertTrue(assignment.valid_reviewer("build","builder","coder"))
        with self.assertRaises(ValueError):
            assignment.reviewer("build","builder",enabled=["builder"])

    def test_legacy_plan_and_wrong_actor(self):
        graph=ontology.build_plan("example",4,[dict(seq=1,kind="answer",role="coder",task="Проверка",criterion="Цвет")])
        bad=deepcopy(graph)
        bad["nodes"]["role:engineer"]["key"]="expert"
        with self.assertRaises(ValueError):
            ontology.validate_graph(bad)
        old=ontology._prior_schema()
        graph["schema"]=old["id"]
        graph["nodes"]={k:v for k,v in graph["nodes"].items() if v["type"] in old["classes"]}
        graph["edges"]=[e for e in graph["edges"] if e[1] in old["relations"]]
        before=deepcopy(graph)
        ontology.validate_graph(graph)
        self.assertEqual(graph,before)


class MetricTests(unittest.TestCase):
    def test_aliases_and_closed_rules(self):
        self.assertEqual(kg.explain(" НА   ПРИЕМКУ ")["id"],"review")
        with self.assertRaises(ValueError):
            kg.explain("вообще всё")
        for field,value in (("aliases",["возвраты"]),("rule","exec"),("unit","версия")):
            metrics=deepcopy(roster._TEAM["metrics"])
            metrics["catalog"][field]=value
            with self.assertRaises(ValueError):
                kg.vocabulary(metrics)

    def test_only_unique_linked_current_revisions_and_return_supersedes_review(self):
        def row(key,**patch):
            return dict(dict(id=key,decision="review",method="current",receipt_sha256="b"*64,sha256="c"*64),**patch)
        data=dict(team=dict(version="current"),catalog=[dict(id=k) for k in "abcdd"],
                  finished=[row("a"),row("a",rejected=True),row("b"),row("b",method="previous"),
                            row("c",receipt_sha256=""),row("d"),row("foreign")])
        graph=kg.summarize(data)
        self.assertEqual(graph["counts"],dict(catalog=3,studies=3,review=1,returned=1))
        self.assertEqual(graph["evidence"]["excludedRows"],2)
        self.assertEqual(graph["evidence"]["unlinkedResults"],2)
        self.assertEqual(graph["evidence"]["unverified"],1)
        self.assertEqual(graph["evidence"]["metrics"]["review"]["objects"],["b"])
        self.assertNotIn("accepted",graph["counts"])
