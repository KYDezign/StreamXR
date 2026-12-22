"""Paired owner evidence. No external files, network or learning jobs."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from streamxr.roy import scene_atlas, scene_comparison as compare, scene_team, scene_visual


class PairedRevisions(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.model={"provider":"test","model":"test","effort":"test"}
        self.ident="part_013"
        self.cfg={"root":str(self.base)}
        self.data={"team":dict(base_id=self.ident,profile=self.model),"revision":dict(id=self.ident),
                   "cursor":0,"catalog":[dict(id=self.ident)],"finished":[],"superseded":[]}
        for target in [patch.object(scene_atlas,"work",return_value=self.base),
                       patch("streamxr.roy.scene_plan.selection",return_value=self.model)]:
            target.start()
            self.addCleanup(target.stop)
        self.old=self.record(self.ident,"0")
        self.new=self.record(self.ident+"_v2","1")
        self.data.update(finished=[self.new],superseded=[self.old])

    def record(self,name,mark):
        root=self.base/name
        root.mkdir()
        record=dict(id=self.ident,folder=name,decision="return",rejected="evidence",
                    issues=["angles"],sha256=mark*64,method=scene_team.VERSION,skill_revision=1)
        body=dict(object=dict(id=self.ident,label="Test <script>"),hashes={"result.blend":record["sha256"]},
                  photos=[],visual=dict(views=[]),studio=dict(checks=[],modules={},profile=self.model),
                  review=dict(review="Test & <b>",gaps="?",redo="look again",module="support"))
        raw=json.dumps(body).encode()
        (root/"review.json").write_bytes(raw)
        record["receipt_sha256"]=hashlib.sha256(raw).hexdigest()
        return record

    @patch.object(compare.scene_acceptance,"inspect",return_value=["angles"])
    def test_two_columns_six_views_no_markup_from_reviewer(self,inspect):
        page=compare.publish(self.cfg,self.data,self.ident)
        text=page.read_text("utf8")
        self.assertEqual(inspect.call_count,2)
        self.assertEqual(text.count("<img "),12)
        for side in (self.old,self.new):
            for view in compare.VIEWS:
                self.assertIn(f'src="{side["folder"]}/{view}.png"',text)
        self.assertNotIn("<script>",text)
        self.assertIn("Test &amp; &lt;b&gt;",text)
        self.assertEqual(compare.publish(self.cfg,self.data,self.ident),page)
        page.write_text("changed")
        with self.assertRaises(ValueError):
            compare.publish(self.cfg,self.data,self.ident)
        self.assertEqual("changed",page.read_text())

    def test_cannot_compare_unrelated_revisions(self):
        self.old["skill_revision"]=0
        self.assertIsNone(compare.publish(self.cfg,self.data,self.ident))
        self.old["skill_revision"]=1
        self.old["receipt_sha256"]="a"*64
        with self.assertRaisesRegex(ValueError,"digest"):
            compare.publish(self.cfg,self.data,self.ident)
        self.old["folder"]="../part_013"
        with self.assertRaisesRegex(ValueError,"scope"):
            compare.publish(self.cfg,self.data,self.ident)

    def test_prior_review_is_bound_to_the_actual_object_and_receipt(self):
        self.assertEqual(scene_team.prior_review(self.cfg,self.data)["module"],"support")
        self.assertEqual(scene_team.prior_review(self.cfg,dict(self.data,revision={ })),{})
        self.data["revision"]["id"]="part_023"
        with self.assertRaises(ValueError):
            scene_team.prior_review(self.cfg,self.data)
        self.data["revision"]["id"]=self.ident
        self.new["receipt_sha256"]="a"*64
        with self.assertRaises(ValueError):
            scene_team.prior_review(self.cfg,self.data)

    def test_common_member_takes_priority_over_a_row(self):
        hits=[f"support #{i} — проверь пересечение box с links #3" for i in range(1,10)]
        self.assertEqual(scene_team._select({"history":[]},hits),"links")
        self.assertEqual(scene_team._select({"history":[dict(module="links")]},hits),"support")

    def test_old_views_and_references_reach_visual_check(self):
        part=dict(photos=[],video=dict(frames=[]),render="x",
                  hashes={v+".png":"0"*64 for v in compare.VIEWS})
        self.data["part"]=part
        old=[("old "+v,None) for v in compare.VIEWS]
        refs=[("reference 1",None),("baseline 1",None),("reference 2",None)]
        with patch.object(scene_atlas,"part_path"),patch.object(scene_visual,"maps",return_value=[]), \
             patch.object(scene_atlas.run,"folder"),patch.object(scene_visual,"checked"), \
             patch.object(scene_visual,"previous",return_value=old),patch.object(scene_team,"base_views",return_value=refs), \
             patch.object(scene_visual.pixels,"contact",side_effect=lambda xs:[k for k,_ in xs]):
            for render in [True,False]:
                sheets=scene_visual.sheets(self.cfg,self.data,render=render)
                labels=sum(sheets,[])
                self.assertTrue(all(k in labels for k,_ in old))
                self.assertIn("reference 2",labels)
                self.assertTrue(all(len(sheet)<=8 for sheet in sheets))
                self.assertLessEqual(len(sheets),4)
                if render:
                    self.assertIn("new overview",labels)
