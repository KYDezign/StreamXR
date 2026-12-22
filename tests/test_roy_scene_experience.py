"""Only closed observation categories may be applied to another scene."""
from copy import deepcopy
import json
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import (scene_experience as memory, scene_plan as plan, scene_rows as rows,
    scene_skills as skills, scene_team as team, scene_transfer as transfer)


class Experience(TestCase):
    def setUp(self):
        self.cfg = dict(atlas=1,overhead=[1],public_qwen_xhigh=True,public_cache=True,
                        topic="example",project="sandbox",id="order1")
        self.target = dict(id="part_004",family="unit")
        self.data = dict(team=dict(version=team.VERSION,profile=plan.selection(self.cfg),
                                   base_id="part_001",codec=rows.VERSION),
                         catalog=[dict(id=f"part_{n:03}",family="unit",label="SECRET") for n in range(1,4)]
                                 + [self.target],cursor=3,finished=[],superseded=[])
        codes=["angles","overlap","supports","views"]
        self.skill = dict(scope=skills.scope(self.cfg,self.data),version=1,origin="part_001",
                          input="x",sheets=[],codes=codes,replay=skills.replay(codes),
                          why="SECRET_OPINION",state="trial",uses={})
        self.skill["sha256"]=skills._identity(self.skill)
        self.data["team"]["skills"] = [self.skill]
        self.enterContext(patch.object(plan.brain_mcp,"call",side_effect=AssertionError("unexpected call")))

    def add(self, n, problems=(), old=False):
        ident=f"part_{n:03}"
        folder=ident if old else ident+"_v2"
        receipt=skills.digest(["receipt",folder])
        record=dict(id=ident,folder=folder,method=team.VERSION,sha256=skills.digest(["scene",folder]),
                    receipt_sha256=receipt,skill_revision=1,skill_findings=[],
                    decision="return" if problems else "review",issues=list(problems),note="SECRET")
        if problems:
            record["rejected"]="shape"
        self.data["superseded" if old else "finished"].append(record)
        self.skill["uses"][folder]=dict(object=ident,receipt=receipt,issues=[],eligible=not problems)
        return record

    def test_priority_from_non_origin_peers_is_bounded_and_reaches_existing_roles(self):
        self.add(1,["angles"])
        self.add(2,["supports","geometry","views","overlap","angles","SECRET"])
        self.add(3,["supports","geometry","views","overlap","angles","SECRET"])
        before=deepcopy(self.data)
        studio=dict(object=self.target["id"],inspection=dict(sha256=self.skill["sha256"]))
        for stage,slot in [("briefing",None),("fabricate","form"),("assess",None)]:
            out=transfer.advise(self.cfg,self.data,stage,studio,slot)
            self.assertIn("experience",out)
            self.assertLessEqual(len(out["experience"]["risks"]),3)
            self.assertNotIn("SECRET",json.dumps(out))
            self.assertNotIn("part_",json.dumps(out))
            self.assertNotIn("fingerprint",json.dumps(out))
            self.assertTrue(set(out["experience"]["cues"]).isdisjoint(out["transfer"]["cues"]))
        self.assertEqual(self.data,before)
        self.assertEqual(set(studio["experience"]["roles"]),{"analyst","expert","engineer/form"})
        transfer.validate(studio)
        studio["experience"]["roles"]["expert"]["codes"][0]="execute"
        with self.assertRaises(ValueError):
            transfer.validate(studio)

    def test_only_completed_observed_roles_are_counted(self):
        self.add(1)
        self.add(2,["overlap"])
        self.add(3,["overlap"])
        studio=dict(object=self.target["id"],inspection=dict(sha256=self.skill["sha256"]))
        for stage,slot in [("briefing",None),("fabricate","links"),("assess",None)]:
            transfer.advise(self.cfg,self.data,stage,studio,slot)
        self.assertEqual(memory.summary(self.data)["advised"],0)
        rec=self.add(4)
        studio["sha256"]=rec["studio_sha256"]=skills.digest(studio)
        memory.record(self.data,self.skill,rec,studio)
        self.assertEqual(memory.summary(self.data)["advised"],1)
        self.assertEqual(memory.summary(self.data)["compared"],0)
        rec["studio_sha256"]="f"*64
        self.assertEqual(memory.summary(self.data)["advised"],0)

    def test_family_filter_and_search_even_without_origin_error(self):
        self.add(1)
        self.add(2,["geometry","angles"])
        self.add(3,["geometry","angles"])
        self.assertEqual(transfer.advise(self.cfg,self.data,"formulate")["priority_views"],["сверху","сбоку"])
        self.assertIn("geometry",memory.priority(self.data,self.skill,self.target,"analyst")["codes"])
        self.target["family"]="links"
        self.assertEqual(memory.priority(self.data,self.skill,self.target,"analyst")["codes"],["angles"])
        self.data["cursor"]=1
        self.assertEqual(transfer.advise(self.cfg,self.data,"briefing",{}),{})

    def test_only_one_current_observation_per_verified_identity(self):
        self.add(1)
        self.add(2,["supports"])
        rec=self.add(3,["supports"])
        saved=deepcopy(self.data)
        self.assertEqual(memory.summary(self.data)["recurring"],1)
        self.assertEqual(saved,self.data)
        self.assertNotIn("SECRET",json.dumps(memory.summary(self.data)))
        for key,value in (("method","other"),("receipt_sha256","c"*64),("decision","review"),
                          ("skill_revision",2),("sha256","bad"),("sha256",self.data["finished"][1]["sha256"])):
            temp=deepcopy(self.data)
            temp["finished"][2][key]=value
            self.assertEqual(memory.summary(temp)["recurring"],0)
        self.data["finished"].append(rec)
        self.assertEqual(memory.summary(self.data)["recurring"],0)
        self.assertEqual(memory.summary({})["objects"],0)

    def test_counterexample_revokes_priority_and_no_effect_from_same_revision(self):
        self.add(1)
        self.add(2,["supports"],old=True)
        self.add(2,["supports"])
        self.add(3,old=True)
        self.add(3,["supports"])
        report=memory.summary(self.data)
        self.assertEqual((report["objects"],report["compared"],report["withdrawn"]),(3,2,1))
        cause=report["categories"][0]
        self.assertEqual((cause["introduced"],cause["unchanged"],cause["cleared"]),(1,1,0))
        self.assertIsNone(memory.priority(self.data,self.skill,self.target,"analyst"))
        self.data["superseded"][1]["sha256"]=self.data["finished"][2]["sha256"]
        self.assertEqual(memory.summary(self.data)["compared"],1)
        self.skill["state"]="withdrawn"
        self.assertEqual(memory.summary(self.data)["objects"],0)
        self.assertEqual(transfer.advise(self.cfg,self.data,"briefing",{}),{})

    def test_resolved_issue_has_no_proven_causal_effect(self):
        old=self.add(1,["overlap"],old=True)
        self.add(1)
        self.add(2)
        report=memory.summary(self.data)
        self.assertEqual(report["categories"][0]["cleared"],1)
        self.assertEqual(report["categories"][0]["state"],"resolved")
        old["receipt_sha256"]="f"*64
        self.assertEqual(memory.summary(self.data)["categories"],[])
        self.skill["version"]=2
        self.assertEqual(memory.summary(self.data)["objects"],0)

    def test_other_project_and_model_cannot_use_project_experience(self):
        self.add(1)
        self.add(2,["geometry"])
        self.add(3,["geometry"])
        for cfg in [dict(self.cfg,project="other"),dict(self.cfg,id="other"),
                    dict(self.cfg,model_profile=dict(provider="qwen",model="other",effort="low"))]:
            self.assertEqual(transfer.advise(cfg,deepcopy(self.data),"briefing",{}),{})
