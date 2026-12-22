"""Only closed, traceable advice crosses object boundaries, on the pinned model."""
from copy import deepcopy
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import (scene_atlas as atlas, scene_plan as plan, scene_rows as rows,
    scene_skills as lab, scene_team as team, scene_visual as vision, scene_pixels,
    scene_transfer as transfer)


class Transfer(TestCase):
    def setUp(self):
        self.cfg=dict(atlas=1,overhead=[1],public_qwen_xhigh=True,public_cache=True,
                      topic="example",project="sandbox",id="order1",query="Тест Парк")
        self.profile=plan.selection(self.cfg)
        binding=plan._active.set((self.profile,lambda:None))
        self.addCleanup(plan._active.reset,binding)
        self.z=dict(id="part_002",label="Макет",family="unit",alias="Макет")
        self.sheet=scene_pixels.Sheet("jpeg","12345",("M1","site top","P1","P2"),"a"*64)
        self.views=scene_pixels.Sheet("jpeg","54321",tuple("new "+v for v in atlas.VIEWS),"b"*64)
        self.p=p=dict(sources=[dict(id="S1",kind="page",title="sample",excerpt="sample")],
            photos=[dict(source="S1",caption="sample",id="P1",sha256="a"),dict(source="S1",caption="test",id="P2",sha256="b")],
            visual=dict(method=vision.VERSION,classification={"P1":dict(kind="candidate",view="top"),
                "P2":dict(kind="candidate",view="front")},views=["top","front"],map="compared",
                change="sample",sheets=[self.sheet.receipt()]),video=dict(frames=[]))
        base=dict(id="part_001",label="SECRET_SOURCE",family="unit")
        self.data=dict(team=dict(version=team.VERSION,profile=self.profile,base_id=base["id"],
            codec=rows.VERSION,family={"unit":"SECRET_PROMPT"}),part=p,catalog=[base,self.z],
            cursor=1,finished=[],map={"missing":"uncertain"})
        self.enterContext(patch.object(atlas,"part_path",return_value=Path.cwd()))
        self.enterContext(patch.object(vision,"sheets",side_effect=lambda *a,render=False:
            [self.sheet,self.views] if render else [self.sheet]))
        codes=["angles","views","supports","overlap"]
        self.skill=s=dict(scope=lab.scope(self.cfg,self.data),version=1,origin=base["id"],
                          input="x",sheets=[],codes=codes,replay=lab.replay(codes),
                          why="SECRET_OPINION",state="trial",uses={})
        s["sha256"]=lab._identity(s)
        self.data["team"]["skills"]=[s]
        self.origin=self.receipt(base["id"],"a",["sources","angles","geometry"],["supports"])
        self.sent=[]
        self.enterContext(patch.object(plan.brain_mcp,"call",side_effect=self.infer))

    def receipt(self,ident,mark,issues,findings=(),suffix=""):
        rec=dict(id=ident,folder=ident+suffix,method=team.VERSION,receipt_sha256=mark*64,
                 decision="return" if issues else "review",sha256=(mark.upper()*64),
                 skill_revision=1,issues=issues,skill_findings=list(findings))
        if issues:
            rec["rejected"]="evidence"
        self.data["finished"].append(rec)
        self.skill["uses"][rec["folder"]]=dict(object=ident,receipt=mark*64,issues=list(findings),
                                                  checks=4,eligible=not issues,repairs=1)
        return rec

    def infer(self,args):
        self.assertEqual(self.profile,{k:args[k] for k in self.profile})
        plan.brain_mcp._validate(args)
        self.assertNotIn("SECRET_",json.dumps(args))
        self.assertNotIn(self.origin["receipt_sha256"],json.dumps(args))
        self.assertNotIn(self.skill["origin"],json.dumps(args))
        self.sent.append(args["data"])
        output=self.reply.copy()
        if args.get("images"):
            output["sheet_codes"]="12345 54321" if len(args["images"])==2 else "12345"
        plan.brain_mcp._check(output,args["schema"])
        return output

    def step(self,stage,**reply):
        self.reply=reply
        return atlas.advance(stage,self.cfg,self.data,None,None,lambda:None,None)

    def test_existing_trial_reaches_all_stages_without_extra_calls(self):
        self.assertEqual("references",self.step("formulate",queries="Тест Парк Макет фото"))
        self.assertEqual(len(self.sent[-1]["search_lessons"]),2)
        self.assertEqual([q.split()[-1] for q in self.data["specific_queries"][:2]],["сверху","сбоку"])
        self.assertEqual("fabricate",self.step("briefing",brief="study",sources="S1",photos="P1 P2",**team.SLOTS))
        self.assertIn(transfer.CUES["supports"][0],self.sent[-1]["transfer"]["cues"])
        for i in range(4):
            self.step("fabricate",rows=f"box steel {i*6} 0 0 1 1 1 0\nbox steel {i*6+2} 0 0 1 1 1 0",note="sample")
            self.assertIn(transfer.CUES["supports"][1],self.sent[-1]["transfer"]["cues"])
        self.assertEqual("angles",self.step("integrate"))
        hashes={v+".png":str(i) for i,v in enumerate(atlas.VIEWS)}
        self.p.update(hashes={"result.blend":"B"*64,**hashes},observed={},frames={})
        self.assertEqual("lesson",self.step("assess",review="ok",gaps="side",redo="NONE",module="NONE",lesson="done"))
        self.assertIn(transfer.CUES["supports"][2],self.sent[-1]["transfer"]["cues"])
        self.assertEqual("store",self.step("lesson"))
        self.assertEqual(7,len(self.sent))
        rec=self.receipt(self.z["id"],"b",[])
        rec.update(studio_sha256=self.p["studio"]["sha256"])
        scene=dict(parts=[dict(items=self.p["items"])])
        self.assertEqual(team.verify(dict(self.p,object=self.z),rec,scene,self.profile),[])
        lab.record(self.cfg,self.data,self.p)
        t=lab.overview(self.data)[0]["transfer"]
        self.assertEqual((1,0),(t["applied"],t["compared"]))
        self.assertEqual(self.skill["state"],"trial")
        self.p["studio"]["transfer"]["roles"]["expert"].append("execute")
        with self.assertRaises(ValueError):
            transfer.validate(self.p["studio"])

    def test_no_inherited_shape_and_no_foreign_or_missing_evidence(self):
        self.z["family"]="links"
        journal={}
        transfer.advise(self.cfg,self.data,"briefing",journal)
        basis=journal["transfer"]["basis"]
        self.assertFalse(basis["same_family"])
        self.assertNotIn("geometry",basis["codes"])
        self.assertIn("supports",basis["codes"])
        self.assertEqual({},transfer.advise(dict(self.cfg,project="other"),deepcopy(self.data),"formulate"))
        self.assertEqual({},transfer.advise(dict(self.cfg,id="other"),deepcopy(self.data),"formulate"))
        self.origin["receipt_sha256"]="f"*64
        self.assertEqual({},transfer.advise(self.cfg,self.data,"briefing",{}))

    def test_repair_is_traceable_and_feedback_withdraws_positive_advice(self):
        self.data["superseded"]=[self.data["finished"].pop()]
        fixed=self.receipt("part_001","c",[],suffix="_v2")
        journal={"inspection":{"sha256":self.skill["sha256"]}}
        transfer.advise(self.cfg,self.data,"fabricate",journal,"form")
        self.assertEqual(journal["transfer"]["basis"]["correction"],fixed["receipt_sha256"])
        rec=self.receipt(self.z["id"],"b",[])
        transfer.record(self.data,self.skill,rec,journal)
        t=transfer.summary(self.data,self.skill)
        self.assertEqual((1,0),(t["partial"],t["applied"]))
        fixed.update(rejected="shape",decision="return",issues=["geometry"])
        self.assertEqual(transfer.summary(self.data,self.skill)["withdrawn"],1)
        self.assertEqual(transfer.advise(self.cfg,self.data,"assess",journal),{})

    def test_effects_only_compare_same_target_and_bound_receipts(self):
        self.receipt(self.z["id"],"c",["sources","angles"])
        self.data["superseded"]=[self.data["finished"].pop()]
        journal={"inspection":{"sha256":self.skill["sha256"]}}
        for stage in ("briefing","fabricate","assess"):
            transfer.advise(self.cfg,self.data,stage,journal,"form" if stage=="fabricate" else None)
        rec=self.receipt(self.z["id"],"d",["angles","geometry"],suffix="_v2")
        transfer.record(self.data,self.skill,rec,journal)
        t=transfer.summary(self.data,self.skill)
        self.assertEqual((1,1,1,1),(t["compared"],t["cleared"],t["persisted"],t["new"]))
        self.data["superseded"][0]["receipt_sha256"]="e"*64
        self.assertEqual(0,transfer.summary(self.data,self.skill)["compared"])
        self.skill["state"]="withdrawn"
        self.assertEqual(1,transfer.summary(self.data,self.skill)["withdrawn"])
