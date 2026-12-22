"""Synthetic, offline scene commits. No editor, model, network or owner profile."""
import json
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import scene_acceptance as acceptance, scene_assembly as assembly
from streamxr.roy import dispatch, scene_atlas as atlas, scene_order as order, scene_worker as worker
from tests import test_roy_scene_acceptance, test_roy_scene_lane


class SceneCommit(TestCase):
    def setUp(self):
        fixture=test_roy_scene_lane.SceneCancellation()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.worker=fixture.worker
        self.db=self.worker.db
        study=test_roy_scene_acceptance.Acceptance()
        study.setUp()
        self.addCleanup(study.doCleanups)
        self.study=study
        self.rec=study.rec
        self.rec.update(receipt_sha256=order.sha(study.root/'review.json'),
                        decision='review',issues=[],feedback=[])
        self.cfg=dict(atlas=1,project="p",public_cache=True,overhead=True,model_profile=study.model,
                      sha256="",base=None)
        self.enterContext(patch.object(order.brain,'snapshot',return_value=study.model))
        self.enterContext(patch.object(atlas,'prior'))
        self.enterContext(patch.object(atlas,'work',return_value=study.base))
        self.enterContext(patch.object(assembly.scene_layout,'arrange',side_effect=AssertionError("unexpected planning")))
        self.index=self.enterContext(patch.object(atlas,'index',side_effect=self.outside_lock))
        self.compare=self.enterContext(patch.object(assembly.scene_overhead,'compare',side_effect=self.compare_top))
        self.path=study.base/".temporary"
        self.path.mkdir()
        self.enterContext(patch.object(assembly.run,'folder',return_value=self.path))
        self.public=study.base/"Обзор 1"
        for name in ('scene.json','observed.json','result.blend','overview.png','top.png'):
            (self.path/name).write_bytes(name.encode())
        self.data=dict(catalog=[study.doc["object"]],cursor=1,finished=[self.rec],held=[],gaps=[],
                       assembly_plan=dict(rows=[[self.rec["id"]]]),map=dict(correction="NONE"))
        raw=json.dumps(self.cfg)
        self.binding=order.binding(self.worker.current(1),raw)
        with self.db:
            self.db.execute("UPDATE roy_scene_jobs SET config=?,binding=?",(raw,self.binding))
        inputs=[]
        assembly.collect(self.cfg,self.data,self.db,inputs=inputs)
        self.data["assembly"]=dict(token="b"*32,base="",inputs=inputs,
                       hashes={p.name:order.sha(p) for p in self.path.iterdir()})
        self.save()

    def save(self,stage="rescan"):
        with self.db:
            self.db.execute("UPDATE roy_scene_jobs SET stage=?,state_json=?",(stage,json.dumps(self.data)))

    def step(self):
        worker.advance(self.worker,self.worker.current(1),worker.entry(self.db,1))
        row=worker.entry(self.db,1)
        self.assertIsNone(row["token"])
        return row["stage"], json.loads(row["state_json"])

    def outside_lock(self,*args):
        self.assertFalse(self.db.in_transaction)

    def compare_top(self,*args):
        self.outside_lock()
        return dict(correction="NONE")

    def feedback(self,folder=None):
        self.outside_lock()
        with self.db:
            self.db.execute("""INSERT INTO roy_scene_feedback VALUES(1,?,0,?,?,?,'support',1)""",
                 (self.binding,self.rec["id"],folder or self.rec["folder"],self.rec["sha256"]))

    def test_return_arriving_inside_final_check_prevents_publication(self):
        def late(*args):
            self.feedback()
            return self.compare_top()
        self.compare.side_effect=late
        stage,state=self.step()
        self.assertEqual(stage,"joint")
        self.assertNotIn("versions",state)
        self.assertNotIn("assembly",state)
        self.assertTrue(self.path.exists())
        self.assertFalse(self.public.exists())
        self.assertEqual(self.worker.current(1)["state"],"active")
        stage,state=self.step()
        self.assertEqual(stage,"gather")
        self.assertIn(self.rec["id"],state["rework"])
        self.assertIn("support",state["finished"][0]["feedback"])
        self.compare.assert_called_once()

    def test_old_folder_feedback_cannot_invalidate_new_study(self):
        self.feedback(self.rec["id"])
        stage,state=self.step()
        self.assertEqual(stage,"refresh")
        self.assertTrue(self.public.exists())
        self.assertEqual(state["versions"][0]["inputs"],self.data["assembly"]["inputs"])
        self.assertEqual(self.worker.current(1)["state"],"blocked")
        self.index.assert_called_once()

    def test_stop_during_rescan_leaves_source_private(self):
        def stop(*args):
            with self.db:
                dispatch.fence(self.db,1)
            return self.compare_top()
        self.compare.side_effect=stop
        stage,state=self.step()
        self.assertEqual(stage,"rescan")
        self.assertNotIn("versions",state)
        self.assertFalse(self.public.exists())
        self.assertTrue(self.path.exists())
        self.index.assert_not_called()

    def test_occupied_destination_never_overwritten(self):
        self.public.mkdir()
        manual=self.public/"my notes"
        manual.write_text("unchanged")
        stage,state=self.step()
        self.assertEqual(stage,"rescan")
        self.assertNotIn("versions",state)
        self.assertEqual(manual.read_text(),"unchanged")
        self.compare.assert_not_called()

    def test_resume_rename_before_checkpoint_does_not_repeat_analysis(self):
        prepared=assembly.prepare_rescan(self.cfg,self.data,lambda:None,self.db)
        assembly.commit_rescan(self.data,prepared)
        self.assertTrue(self.public.exists())
        stage,state=self.step()
        self.assertEqual(stage,"refresh")
        self.assertEqual(len(state["versions"]),1)
        self.compare.assert_called_once()

    def test_report_and_visual_evidence_must_still_match(self):
        for name in ("review.json","front.png"):
            path=self.study.root/name
            saved=path.read_bytes()
            try:
                path.write_bytes(saved+b" ")
                with self.assertRaises(ValueError):
                    assembly.collect(self.cfg,self.data,self.db)
            finally:
                path.write_bytes(saved)
        self.rec["decision"]="return"
        with self.assertRaises(ValueError):
            assembly.collect(self.cfg,self.data,self.db)

    def test_foreign_scene_or_change_during_inspection_not_published(self):
        self.data["assembly"]["inputs"][0]["folder"]="other"
        with self.assertRaisesRegex(ValueError,"changed assembly inputs"):
            assembly.prepare_rescan(self.cfg,self.data,lambda:None,self.db)
        self.data["assembly"]["inputs"][0]["folder"]=self.rec["folder"]
        prepared=assembly.prepare_rescan(self.cfg,self.data,lambda:None,self.db)
        (self.path/"top.png").write_bytes(b"edited")
        with self.assertRaisesRegex(ValueError,"changed assembly"):
            assembly.commit_rescan(self.data,prepared)
        self.assertFalse(self.public.exists())
        self.compare.assert_called_once()

    def test_final_exhausted_revision_preserved_on_restart(self):
        self.data.update(cursor=0,part=dict(token="a"*32),revision=dict(id=self.rec["id"],resume=1))
        self.data["catalog"][0]["label"]="Test"
        self.rec["rejected"]="shape"
        self.save("angles")
        with patch.object(atlas,"advance",side_effect=ValueError("frame")):
            stage,state=self.step()
        self.assertEqual(stage,"refresh")
        self.assertEqual(self.worker.current(1)["state"],"blocked")
        self.assertEqual(state["cursor"],1)
        self.assertNotIn("revision",state)
        self.assertNotIn("part",state)
        self.assertEqual(state["unresolved"][-1]["id"],self.rec["id"])
        self.index.assert_called_once()
        self.compare.assert_not_called()
