from unittest import TestCase
from unittest.mock import patch
from copy import deepcopy
from tempfile import TemporaryDirectory
import sqlite3
from pathlib import Path
import json

from streamxr.roy import (scene_team as team,scene_plan as plan,scene_atlas as atlas,
    scene_visual as vision,scene_pixels as pixels,scene_acceptance as ac,scene_worker as worker)


class Team(TestCase):
    def setUp(self):
        self.cfg=dict(atlas=1,overhead=[1],public_qwen_xhigh=True,public_cache=True,topic="sample")
        self.profile=plan.selection(self.cfg)
        binding=plan._active.set((self.profile,lambda:None))
        self.addCleanup(plan._active.reset,binding)
        self.z=dict(id="part_001",label="sample",family="unit")
        self.sheet=pixels.Sheet("jpeg","12345",("M1","site top","P1","P2"),"a"*64)
        self.views=pixels.Sheet("jpeg","54321",tuple("new "+v for v in atlas.VIEWS),"b"*64)
        self.p=p=dict(sources=[dict(id="S1",kind="page",title="sample",excerpt="sample")],
            photos=[dict(source="S1",caption="sample",id="P1"),dict(source="S1",caption="test",id="P2")],
            visual=dict(method=vision.VERSION,classification={"P1":dict(kind="candidate",view="top"),
                "P2":dict(kind="candidate",view="front")},views=["top","front"],map="compared",
                change="sample",sheets=[self.sheet.receipt()]),video=dict(frames=[]))
        self.data=dict(team=dict(version=team.VERSION,profile=self.profile,base_id=""),part=p,
            catalog=[self.z],cursor=0,finished=[],map={"missing":"uncertain"})
        self.enterContext(patch.object(atlas,"part_path",return_value=Path.cwd()))
        self.enterContext(patch.object(vision,"sheets",side_effect=lambda *a,render=False:
            [self.sheet,self.views] if render else [self.sheet]))
        self.reply={}
        def fake(args):
            plan.brain_mcp._validate(args)
            self.assertEqual(self.profile,{k:args[k] for k in self.profile})
            result=dict(self.reply,sheet_codes="12345 54321" if len(args["images"])==2 else "12345")
            plan.brain_mcp._check(result,args["schema"])
            return result
        self.call=self.enterContext(patch.object(plan.brain_mcp,"call",side_effect=fake))

    def step(self,stage,**reply):
        self.reply=reply
        return atlas.advance(stage,self.cfg,self.data,None,None,lambda:None,None)

    def brief(self):
        self.assertEqual(self.step("draft"),"briefing")
        self.assertEqual(self.step("briefing",brief="study",sources="S1 S9",photos="P1 P2 P9",**team.SLOTS),"fabricate")
        self.assertEqual(self.p["refs"],["S1"])
        self.assertEqual(self.p["matches"],["P1","P2"])

    def program(self,x,z=0):
        return self.step("fabricate",program=f"DEF duo\nbox steel 0 0 0 1 1 1 0\nEND\nUSE duo {x} 0 {z} 0 2 1 2 0",note="sample")

    def design(self):
        self.brief()
        for i,k in enumerate(team.SLOTS):
            self.assertEqual(self.p["studio"]["next"],k)
            self.assertEqual(self.program(i*6),"integrate" if i==3 else "fabricate")
        self.assertEqual(self.step("integrate"),"angles")
        self.assertEqual(len(self.p["items"]),8)

    def review(self,mark,module="NONE"):
        self.p.update(hashes={"result.blend":mark*64},observed={},frames={})
        return self.step("assess",review="ok",gaps="side",redo="adjust" if module!="NONE" else "NONE",
                         module=module,lesson="compare every view")

    def receipt(self):
        self.assertEqual(self.step("lesson"),"store")
        s=self.p["studio"]
        rec=dict(id=self.z["id"],method=team.VERSION,studio_sha256=s["sha256"],sha256=self.p["hashes"]["result.blend"])
        doc=dict(self.p,object=self.z)
        scene=dict(parts=[dict(items=deepcopy(self.p["items"]))])
        return doc,rec,scene,self.profile

    def test_module_specific_visual_change_and_replay(self):
        self.design()
        old=team._records(self.p["studio"])
        self.assertEqual(self.review("a","links"),"fabricate")
        self.assertEqual(self.p["studio"]["next"],"links")
        self.assertEqual(self.program(13),"integrate")
        self.assertEqual(len(self.call.call_args.args[0]["images"]),2)
        self.assertEqual(self.step("integrate"),"angles")
        self.assertEqual(self.review("b"),"lesson")
        doc,rec,scene,model=self.receipt()
        self.assertEqual([k for k,v in team._records(doc["studio"]).items() if old[k]!=v],["links"])
        self.assertEqual(team.verify(doc,rec,scene,model),[])
        scene["parts"][0]["items"][0]["x"]+=.5
        with self.assertRaises(ValueError):team.verify(doc,rec,scene,model)

    def test_previous_combination_and_sheet_coverage_are_verified(self):
        self.design()
        self.assertEqual(self.review("a","form"),"fabricate")
        self.program(-2)
        self.step("integrate")
        self.review("b")
        doc,rec,scene,model=self.receipt()
        self.assertEqual(team.verify(doc,rec,scene,model),[])
        doc["inspections"][0]["sheets"].pop()
        with self.assertRaisesRegex(ValueError,"incomplete visual"):
            team.verify(doc,rec,scene,model)
        doc["inspections"][0]["sheets"].append(self.views.receipt())
        studio=doc["studio"]
        studio["passes"][0]["modules"]["form"]="c"*64
        rec["studio_sha256"]=studio["sha256"]=team.digest({k:v for k,v in studio.items() if k!="sha256"})
        with self.assertRaisesRegex(ValueError,"unknown module"):
            team.verify(doc,rec,scene,model)

    def test_format_repair_reopens_only_the_held_base_and_uses_same_brain(self):
        self.data.update(cursor=1,held=[dict(id=self.z["id"],stage="fabricate")],rework={})
        self.data["catalog"].append(dict(id="part_002"))
        self.data["team"].update(base_id=self.z["id"])
        atlas.revisit(self.data)
        self.assertEqual(self.data["cursor"],0)
        self.brief()
        item=dict(kind="box",material="steel",x=0,y=0,z=0,w=10,d=10,h=17,yaw=0)
        self.assertEqual(self.step("fabricate",items=[item,dict(item,x=20)],note="test"),"fabricate")
        module=self.p["studio"]["modules"]["form"]
        self.assertEqual(module["encoding"],"dimensions-dm")
        self.assertEqual(team._expanded(self.p["studio"],self.z)["form"][0]["h"],1.7)
        self.assertEqual(atlas.next_part(self.data),"gather")
        self.assertEqual(self.data["cursor"],1)
        self.assertNotIn("typed",self.data["team"])
        self.assertFalse(self.data["held"])

    def test_input_binding_mismatch_blocks_before_inference(self):
        self.data["team"]["profile"]=dict(self.profile,effort="low")
        with self.assertRaises(PermissionError):self.step("briefing")
        self.call.assert_not_called()

    def test_faulty_geometry_returned_before_render(self):
        self.brief()
        for i in range(4):self.program(i*6,1 if i==2 else 0)
        self.assertEqual(self.step("integrate"),"fabricate")
        self.assertEqual(self.p["studio"]["next"],"links")
        self.assertEqual(self.program(12),"integrate")
        self.assertEqual(self.step("integrate"),"angles")

    def test_no_blind_pass_after_budget(self):
        self.brief()
        for i in range(4):self.program(i*6,1 if i==2 else 0)
        for z in [2,3]:
            self.assertEqual(self.step("integrate"),"fabricate")
            self.program(12,z)
        self.assertEqual(self.step("integrate"),"angles")
        self.assertEqual(self.review("a"),"fabricate")
        self.program(12,4)
        self.assertEqual(self.step("integrate"),"angles")
        self.assertEqual(self.review("b"),"lesson")
        self.assertEqual(team.verify(*self.receipt()),["structure"])

    def test_regression_keeps_reviewed_mesh_and_does_not_render_worse_patch(self):
        from streamxr.roy import scene_rows
        self.design()
        self.assertEqual(self.review("a","links"),"fabricate")
        studio=self.p["studio"]
        accepted=team._records(studio)
        self.data["team"]["codec"]=scene_rows.VERSION
        bad="box steel 10 0 11 1 1 1 0\nbox steel 12 0 12 1 1 1 0"
        for expected in ["fabricate","fabricate","lesson"]:
            self.assertEqual(self.step("fabricate",rows=bad,note="test"),expected)
            self.assertEqual(team._records(studio),accepted)
        self.assertEqual(len(studio["declined"]),3)
        self.assertEqual(team.verify(*self.receipt()),[])

    def test_lessons_remain_in_project_no_digests_in_mcp(self):
        self.design()
        self.review("a")
        doc,rec,scene,model=self.receipt()
        for _ in range(2):team.learn(self.data,self.p,self.z)
        self.assertEqual(len(self.data["team"]["lessons"][self.z["id"]]),1)
        self.brief()
        lesson,=self.call.call_args.args[0]["data"]["prior_lessons"]
        self.assertEqual(set(lesson),{"lesson","changes","unresolved"})

    def test_real_receipt_inspection_and_changed_program(self):
        self.design()
        self.review("a")
        root=Path(self.enterContext(TemporaryDirectory()))
        obs=dict(parts=[dict(id=self.z["id"],items=8,meshes=9,faces=30)],cameras=["top","overview"],
                 base=dict(meshes=0,faces=0),blender="5.2")
        (root/"observed.json").write_text(json.dumps(obs))
        scene=dict(parts=[dict(id=self.z["id"],items=self.p["items"])])
        (root/"scene.json").write_text(json.dumps(scene))
        for k in ["result.blend",*(v+".png" for v in atlas.VIEWS)]:
            (root/k).write_text(k)
        self.p["hashes"]={f.name:atlas.order.sha(f) for f in root.iterdir()}
        self.p["studio"]["passes"][-1]["render"]=self.p["inspections"][-1]["render"]=self.p["hashes"]["result.blend"]
        for i,row in enumerate(self.p["photos"]):
            f=root/("photo-"+str(i)*24+".jpg")
            f.write_bytes(bytes([i]))
            row.update(filename=f.name,sha256=atlas.order.sha(f))
        doc,rec,_,model=self.receipt()
        doc.update(route="roy_infer",visual_method=vision.VERSION,**model)
        out=root/"review.json"
        out.write_text(json.dumps(doc))
        self.assertEqual(ac.inspect(root,rec,model),[])
        doc["studio"]["modules"]["form"]["program"]+=" "
        out.write_text(json.dumps(doc))
        with self.assertRaises(ValueError):ac.inspect(root,rec,model)

    def test_feedback_at_store_and_legacy_exclusion(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        ac.install(db)
        row=dict(id=self.z["id"],folder="part_001",sha256="e"*64,visual_method=vision.VERSION)
        db.execute("INSERT INTO roy_scene_feedback VALUES(?,?,?,?,?,?,?,?)",
                   (1,"x",4,row["id"],row["folder"],row["sha256"],"support",5))
        self.data.update(finished=[row],revision={"id":row["id"]})
        self.assertFalse(worker._late_feedback(db,1,"x",4,self.data))
        row.update(method=team.VERSION)
        self.assertTrue(worker._late_feedback(db,1,"x",4,self.data))
        new=dict(self.data,finished=[dict(row,sha256="f"*64,folder="part_001_v2")])
        self.assertTrue(ac.follow_up(db,1,"x",4,self.data,new))
        self.assertEqual(ac.guidance(new,row["id"]),[ac.REASONS["support"]])
        self.assertFalse(worker._late_feedback(db,1,"x",4,new))
        self.assertEqual(new["rework"],{row["id"]:"shape"})
