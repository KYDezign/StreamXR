from unittest import TestCase
from unittest.mock import patch
from copy import deepcopy
import json
from streamxr.roy import (scene_plan as plan,scene_team as team,scene_skills as lab,
    scene_visual as vision, scene_pixels,scene_rows as rows,scene_atlas,brain_mcp as mcp)


class ScenePractice(TestCase):
    def setUp(self):
        self.cfg=dict(atlas=1,overhead=[1],public_qwen_xhigh=True,public_cache=True,
                      topic="example",project="sandbox",id="order1")
        self.profile=plan.selection(self.cfg)
        binding=plan._active.set((self.profile,lambda:None))
        self.addCleanup(plan._active.reset,binding)
        self.z=dict(id="part_001",label="sample",family="unit")
        self.sheet=scene_pixels.Sheet("jpeg","12345",("M1","site top","P1","P2"),"a"*64)
        self.p=dict(photos=[dict(id="P1",source="S1",sha256="a"),dict(id="P2",source="S2",sha256="b")],
                    visual=dict(method=vision.VERSION,classification={"P1":dict(kind="candidate",view="top"),
                       "P2":dict(kind="candidate",view="side")},views=["top","side"],map="compared",
                       change="sample",sheets=[self.sheet.receipt()]),video=dict(frames=[]))
        self.data=dict(team=dict(version=team.VERSION,profile=self.profile,base_id=self.z["id"],codec=rows.VERSION),
                      part=self.p,catalog=[self.z],cursor=0,finished=[])
        self.enterContext(patch.object(vision,"sheets",return_value=[self.sheet]))
        self.model=self.enterContext(patch.object(mcp,"call",side_effect=self.infer))

    def infer(self,args):
        self.assertEqual(self.profile,{k:args[k] for k in self.profile})
        self.assertEqual(["jpeg"],args["images"])
        self.assertNotIn("12345",json.dumps(args["data"]))
        mcp._validate(args)
        response=dict(selection="angles views supports overlap footprint",why="sample",sheet_codes="12345")
        mcp._check(response,args["schema"])
        return response

    def teach(self):
        self.assertEqual(lab.teach(self.cfg,self.data,lambda:None),"briefing")
        return lab.current(self.cfg,self.data)

    def test_self_test_and_model_bound_rules(self):
        self.assertEqual(team.briefing(self.cfg,self.data,lambda:None),"teach")
        s=self.teach()
        self.assertEqual(s["state"],"trial")
        self.assertEqual(s["replay"],dict(control=0,detected=5,total=5,false_alarms=0,passed=True))
        self.assertTrue(lab.replay(list(lab.RULES))["passed"])
        self.assertFalse(lab.needs_lesson(self.cfg,self.data))
        self.assertNotIn("sample",str(lab.brief(self.cfg,self.data)))
        self.assertEqual(lab.brief(self.cfg,self.data)["gaps"],{})
        self.assertEqual(self.model.call_count,1)
        self.assertIsNone(lab.current(dict(self.cfg,project="elsewhere"),self.data))
        self.assertEqual(s["state"],"withdrawn")

    def test_non_executable_rules_and_cancellation(self):
        for codes in ["views angles supports execute","views angles supports supports","views round"]:
            with self.assertRaises(ValueError):lab.replay(codes.split())
        with self.assertRaises(RuntimeError):lab.teach(self.cfg,self.data,lambda:(_ for _ in ()).throw(RuntimeError()))
        self.model.assert_not_called()
        s=self.teach()
        s["codes"].append("execute")
        self.assertIsNone(lab.current(self.cfg,self.data))

    def test_qualified_only_after_cross_object_and_rollback(self):
        s=self.teach()
        self.p["studio"]={}
        control,faults=lab._fixtures()
        for phase in lab.PHASES:lab.check_phase(self.cfg,self.data,phase,control[phase])
        r=dict(id="part_001",folder="part_001",receipt_sha256="1"*64,decision="review")
        self.data["finished"].append(r)
        self.p["studio"]["history"]=[]
        for _ in range(2):lab.record(self.cfg,self.data,self.p)
        self.assertEqual(s["state"],"trial")
        self.assertEqual(len(s["uses"]),1)
        self.data["finished"].append(dict(id="part_002",folder="part_002",receipt_sha256="2"*64,decision="return"))
        lab.record(self.cfg,self.data,self.p)
        self.assertEqual(s["state"],"trial")
        self.data["finished"].append(dict(id="part_003",folder="part_003",receipt_sha256="3"*64,decision="review"))
        lab.record(self.cfg,self.data,self.p)
        self.assertEqual(s["state"],"active")
        r["rejected"]="geometry"
        lab.feedback(self.data)
        self.assertEqual(s["state"],"withdrawn")
        self.assertEqual(lab.brief(self.cfg,self.data),{})

    def test_replay_is_tied_to_actual_inputs(self):
        self.teach()
        self.p["studio"]={}
        control,_=lab._fixtures()
        self.p["hashes"]={k+".png":v for k,v in control["render"].items()}
        lab.check_phase(self.cfg,self.data,"evidence",lab.evidence(self.p))
        for phase in ("geometry","render"):lab.check_phase(self.cfg,self.data,phase,control[phase])
        lab.validate(self.p,control["geometry"])
        self.p["photos"][0]["sha256"]="different"
        with self.assertRaisesRegex(ValueError,"observation"):lab.validate(self.p,control["geometry"])

    def test_partial_checkpoint_rejects_changed_project_epoch_and_corruption(self):
        self.p["studio"]=dict(object=self.z["id"],profile=self.profile,sheets=[self.sheet.receipt()])
        rows.retain(self.data,self.z["id"],"order",1)
        self.data.pop("part")
        self.assertFalse(rows.resume(deepcopy(self.data),"another",1))
        self.assertFalse(rows.resume(deepcopy(self.data),"order",2))
        copied=deepcopy(self.data)
        copied["team"]["partial"][self.z["id"]]["part"]["tamper"]=1
        with self.assertRaises(ValueError):rows.resume(copied,"order",1)
        self.assertTrue(rows.resume(self.data,"order",1))
        self.assertFalse(rows.resume(self.data,"order",1))

    def test_rows_decimal_metres_and_limits(self):
        ok=r"box steel 0 2 0 3 2 0.4 0\ntower steel 5 0 0 1 1 10 0"
        output=rows.parse(ok,self.z,2)
        self.assertIn("0.4",output)
        for bad in (ok+" 3 1 2 0",ok.replace("steel","unknown"),ok.replace("0.4","nan"),ok+"\ncmd bad"):
            with self.assertRaises(ValueError):rows.parse(bad,self.z,2)

    def test_priority_does_not_skip_the_interrupted_queue(self):
        self.data["catalog"].extend([dict(id="part_002"),dict(id="part_003")])
        self.data.update(cursor=2,finished=[dict(id="part_002",rejected="evidence")],
                         unresolved=[dict(id="part_002",stage="fabricate")],
                         held=[dict(id="part_001",stage="fabricate")])
        self.data["team"].update(retried_format=True,compact_dimensions=True)
        scene_atlas.revisit(self.data)
        self.assertEqual(self.data["cursor"],0)
        self.assertEqual(scene_atlas.next_part(self.data),"gather")
        self.assertEqual(self.data["cursor"],2)
        scene_atlas.revisit(self.data)
        self.assertEqual(self.data["revision"]["id"],"part_002")

    def test_rejected_form_keeps_only_the_category(self):
        from streamxr.roy.codex_mcp import CliFailure
        cause=CliFailure(b'[{"is_error":true,"error":"model did not produce structured output private"}]')
        self.assertEqual((cause.category,cause.hint),("schema","no_call"))
        self.assertNotIn("private",repr(vars(cause)))

    def test_index_suffix_variations_must_belong_to_the_correct_name(self):
        from streamxr.roy import scene_photo_index as idx
        target={"label":"Альфа плюс"}
        for s in ("Альфа-плюс","Альфа+","Альфа Плюс","Альфа +","Альфа Plus"):
            self.assertTrue(idx.score(target,s))
        for s in ("Альфа","Альфа и Бета плюс","Альфа +309","Альфа++"):
            self.assertFalse(idx.score(target,s))
        self.assertEqual(idx.alternate("Завод Альфа плюс фото"),"Завод Альфа+ фото")

    def test_safe_mcp_error_detail(self):
        spec=dict(type="object",required=["note"],properties={"note":dict(type="string",maxLength=2)})
        self.assertEqual(mcp._diagnosis({"note":"private"},spec),"note")
        self.assertEqual(mcp._diagnosis({"private":"secret"},spec),"fields")
        self.assertEqual(mcp.CallError("schema","private").hint,"")
        self.assertEqual(mcp.CallError("schema","note").hint,"note")
