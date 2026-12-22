from pathlib import Path
import json
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import scene_atlas as atlas, scene_acceptance as ac, scene_order, scene_visual


class Acceptance(TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.root = self.base / "part_011_v2"
        self.root.mkdir()
        scene = {"parts":[{"id":"part_011","items":[{}]}]}
        observation = dict(parts=[dict(id="part_011",items=1,meshes=2,faces=3)],
                       cameras=["top","overview"],base={"meshes":0,"faces":0},blender="5.2")
        (self.root/"scene.json").write_text(json.dumps(scene))
        (self.root/"observed.json").write_text(json.dumps(observation))
        for name in ["result.blend",*(v+".png" for v in ac.VIEWS)]:
            (self.root/name).write_text(name)
        hashes={f.name:scene_order.sha(f) for f in self.root.iterdir()}
        self.rec=dict(id="part_011",folder=self.root.name,sha256=hashes["result.blend"],visual_method=scene_visual.VERSION)
        files=[]
        for i in [1,2]:
            path=self.root/("photo-"+str(i)*24+".jpg")
            path.write_bytes(bytes([i]))
            files.append(dict(id=f"P{i}",filename=path.name,sha256=scene_order.sha(path),caption="test",source="S1"))
        checked=[dict(labels=["M1","site top","P1","P2"],checked=True)]
        review=dict(review="test",redo="NONE",gaps="test")
        self.model=dict(provider="qwen",model="test",effort="xhigh")
        self.doc=dict(object={"id":self.rec["id"]},route="roy_infer",**self.model,hashes=hashes,
          review=review,inspections=[dict(render=self.rec["sha256"],sheets=checked+
                [dict(checked=True,labels=["new "+v for v in ac.VIEWS])],**review)],
          photos=files,video={"frames":[]},visual_method=scene_visual.VERSION,sources=[dict(id="S1",kind="page")],
          matches=["P1"],refs=["S1"],visual=dict(sheets=checked,map="review",classification={
              "P1":dict(kind="candidate",view="front"),"P2":dict(kind="candidate",view="top")}))
        self.save()

    def save(self):
        (self.root/"review.json").write_text(json.dumps(self.doc))

    def test_receipt_must_be_bound_to_every_file_and_the_selected_model(self):
        self.assertEqual(ac.inspect(self.root,self.rec,self.model),[])
        with self.assertRaises(ValueError):
            ac.inspect(self.root,self.rec,dict(self.model,effort="low"))
        self.doc["inspections"][-1]["sheets"][-1]["labels"].pop()
        self.save()
        with self.assertRaises(ValueError):
            ac.inspect(self.root,self.rec,self.model)
        (self.root/"front.png").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"changed artifact"):
            ac.inspect(self.root,self.rec,self.model)

    def test_missing_proof_cannot_be_rescued_by_other_angles_or_a_stale_return(self):
        self.doc["matches"]=[]
        self.doc["visual"]["classification"]["P2"]["kind"]="general"
        self.doc["review"]["redo"]=self.doc["inspections"][0]["redo"]="change"
        self.save()
        data=dict(finished=[self.rec],catalog=[self.rec,dict(id="part_014")],cursor=1,rework={"part_014":"shape"})
        issue=dict(part=self.rec["id"],folder=self.rec["folder"],digest="stale",issue="isolated")
        with patch.object(atlas,"work",return_value=self.base):
            cfg=dict(model_profile=self.model)
            self.assertTrue(ac.evaluate(cfg,data,[issue]))
            self.assertEqual(self.rec["issues"],["sources","angles","geometry"])
            self.assertTrue(ac.evaluate(cfg,data,[dict(issue,digest=self.rec["sha256"])]))
            self.assertIn("isolated",self.rec["issues"])
            self.assertFalse(ac.evaluate(cfg,data))
            atlas.revisit(data)
            self.assertEqual(data["cursor"],1)
            self.assertEqual(data["rework"],{"part_011":"evidence"})
            self.assertIn("разрозненными"," ".join(ac.guidance(data,"part_011")))
            data["rework"].clear()
            self.rec.pop("decision")
            self.assertTrue(ac.evaluate(cfg,data))
            self.assertFalse(data["rework"])
        self.assertEqual(atlas.redraw(dict(finished=[self.rec],held=[])),"end")

    def test_uncaptioned_photos_require_cross_checked_publications(self):
        self.doc["object"]["label"]="Северная башня"
        self.doc["matches"]=[]
        self.doc["sources"]=[]
        self.doc["inspections"][-1]["corroborated"]="P1 P2"
        for i,r in enumerate(self.doc["photos"],1):
            sid="S"+str(i)
            r.update(caption="",provenance="page",source=sid)
            self.doc["refs"].append(sid)
            self.doc["sources"].append(dict(id=sid,title="Северная башня",excerpt="Северная башня на выставке",
                sha256=str(i)*64,kind="page",url="https://paper%d.example/story"%i))
            self.doc["visual"]["classification"][r["id"]]["why"]="Форма венца"
        self.save()
        self.assertEqual(ac.inspect(self.root,self.rec,self.model),[])
        for key,bad in (("url","https://second.paper1.example/x"),("sha256","1"*64),
                        ("kind","snippet"),("title","Южная мачта"),("excerpt","Описание")):
            with patch.dict(self.doc["sources"][1],{key:bad}):
                self.assertEqual(ac.corroboration(self.doc),[])
        with patch.dict(self.doc["visual"],map="Опознать невозможно"):
            self.assertEqual(ac.corroboration(self.doc),[])
        self.doc["inspections"][-1]["corroborated"]="NONE"
        self.save()
        self.assertEqual(ac.inspect(self.root,self.rec,self.model),["sources"])

    def test_require_overhead_side_and_map(self):
        for v in ("detail","side","rear","unknown"):
            self.doc["visual"]["classification"]["P2"]["view"]=v
            self.save()
            self.assertIn("angles",ac.inspect(self.root,self.rec,self.model))
        self.doc["visual"]["map"]="Опознать невозможно."
        self.save()
        self.assertIn("map",ac.inspect(self.root,self.rec,self.model))

    def test_admission_bound_to_review_and_not_just_output_digest(self):
        cfg=dict(model_profile=self.model)
        with patch.object(atlas,"work",return_value=self.base), patch.object(scene_visual,"enabled",return_value=True):
            self.assertFalse(ac.eligible(cfg,self.root,self.rec))
            ac.evaluate(cfg,dict(finished=[self.rec]))
            self.assertTrue(ac.eligible(cfg,self.root,self.rec))
            self.doc["visual"]["map"]="altered"
            self.save()
            with self.assertRaises(ValueError):
                ac.eligible(cfg,self.root,self.rec)

    def test_exhaustion_and_specific_owner_return(self):
        self.doc["matches"]=[]
        self.save()
        cfg=dict(model_profile=self.model)
        part=self.rec["id"]
        data=dict(finished=[self.rec],image_batch=dict(originals={part:"old"}))
        with patch.object(atlas,"work",return_value=self.base):
            ac.evaluate(cfg,data)
            self.assertIn(part,data.pop("rework"))
            second=dict(self.rec,folder="part_011_v3")
            second.pop("decision")
            self.root.rename(self.base/second["folder"])
            data["finished"]=[second]
            ac.evaluate(cfg,data)
            scene_visual.pending_retry(data)
            self.assertNotIn(part,data["rework"])
            self.assertEqual(data["unresolved"][0]["id"],part)
            note=dict(part=part,folder=second["folder"],digest=second["sha256"],issue="support")
            ac.evaluate(cfg,data,[note])
            self.assertIn(part,data["rework"])
            self.assertFalse(data["unresolved"])
            self.assertFalse(ac.evaluate(cfg,data,[note]))
