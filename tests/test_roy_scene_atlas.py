"""Synthetic tests of the owner-only reconstruction lifecycle, no user assets or network."""
from io import BytesIO
from pathlib import Path
import tempfile
import json
import unittest
from unittest.mock import patch

from streamxr.roy import scene_atlas as atlas, scene_audit, scene_movies, scene_overhead
from streamxr.roy import scene_plan as plan, scene_order as order

class Atlas(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()/"StreamXR_Projects"/"Test"
        self.root.mkdir(parents=True)
        self.cfg=dict(root=str(self.root),title="Test",directory="Result",id="study",
                      base_label="Base",query="Макет Альфа",topic="Макет Альфа из открытых данных")
        self.ctx=plan._active.set((plan.selection(dict(public_qwen_xhigh=True)),lambda:None))
        self.addCleanup(plan._active.reset,self.ctx)
        self.data=dict(sources=[],map=dict(difference="?",missing="?",correction="?"))
    def test_inventory_expands_beyond_previous_limits_and_rejects_urls(self):
        rows=[f"unit|Узел {i}|Установка {i}|Функция {i}" for i in range(40)]
        rows+=["unit|Узел 1|Дубль|...", "unit|https://test.invalid|site|...", "loading|Base|Base|...."]
        with patch.object(plan,"request",return_value=dict(rows="\n".join(rows),gaps="unknown")):
            self.assertEqual(atlas.discover(self.cfg,self.data,[]),"names")
            self.assertEqual(len(self.data["catalog"]),40)
            self.assertEqual(atlas.discover(self.cfg,self.data,[],again=True),"end")
        path=atlas.initialize(self.cfg)
        atlas.index(self.cfg,self.data)
        summary=json.loads((path/"Реестр.json").read_text("utf8"))
        self.assertEqual(summary['remaining'],40)
        self.assertFalse(summary['verified_identity'])
        self.assertEqual(summary['effort'],'xhigh')
        with self.assertRaises(ValueError):atlas.initialize(dict(self.cfg,id="other"))
    def test_failed_components_revisited_once(self):
        data=dict(catalog=[dict(id=str(n)) for n in range(4)],cursor=3,finished=[dict(id="0")],
                  held=[dict(id="1"),dict(id="3")],gaps=["x"]*3)
        self.assertEqual(atlas.next_part(data),"gather")
        self.assertEqual(atlas.current(data)["id"],"1")
        self.assertEqual(atlas.next_part(data),"gather")
        self.assertEqual(atlas.current(data)["id"],"3")
        self.assertEqual(atlas.next_part(data),"joint")
    def test_no_candidate_becomes_proof_from_mcp_alone(self):
        path=atlas.run.folder(self.cfg,'a'*32)
        path.mkdir()
        z=dict(id="part_001",alias="Макет",label="Узел")
        self.data.update(catalog=[z],cursor=0,part=dict(sources=[dict(id="S1",kind="title",title="x",excerpt="")],
            token='a'*32,photos=[dict(id="P1",source="S1",caption="общий вид")]))
        answer=dict(photos="P1",sources="S1",brief="hypothesis",lines="part_001 tank steel 0 0 0 1 1 3 0 8 1 3 0")
        with patch.object(atlas,"photo_info",return_value=[]),patch.object(plan,"request",return_value=answer):
            self.assertEqual(atlas.draft(self.cfg,self.data,lambda:None),'angles')
        self.assertEqual(self.data['part']['refs'],[])
        self.assertEqual(self.data['part']['matches'],[])
    def test_changed_overhead_rejected_before_provider(self):
        files=["a.png","b.png","top.png"]
        for n in files:(self.root/n).write_bytes(b"old")
        self.cfg["overhead"]=scene_audit.images(self.root,files,overhead=True)
        (self.root/"b.png").write_bytes(b"different")
        with patch.object(plan,"request") as ask,self.assertRaises(ValueError):
            scene_overhead.compare(self.cfg, self.data,lambda:None)
        ask.assert_not_called()
    def test_top_view_inputs_are_numeric_only(self):
        from PIL import Image
        files=["first.png","second.png","third.png"]
        for i,k in enumerate(files):Image.new("L",(136,100),color=i).save(self.root/k)
        self.cfg["overhead"]=scene_audit.images(self.root,files,overhead=True)
        with patch.object(plan,"request",return_value=dict(correction="NONE")) as ask:
            reply=scene_overhead.compare(self.cfg,self.data,lambda:None)
        self.assertEqual(len(reply["images"]),3)
        payload=json.dumps(ask.call_args[0][1])
        self.assertNotIn("first.png",payload)
        self.assertNotIn(self.temp.name,payload)
        self.assertIn("edge_fraction_percent",payload)
    def test_clip_measurements_not_raw_media(self):
        from PIL import Image
        buf=BytesIO()
        Image.new("L",(1280,720),color=130).save(buf,"JPEG")
        measured=scene_movies.frames(dict(sheets=[(0,buf.getvalue())],cell_seconds=3))
        self.assertEqual(len(measured),16)
        self.assertEqual(measured[-1]["t"],46.5)
        self.assertTrue(all(f["change"]==0 for f in measured))
    def test_reject_other_projects_video(self):
        (self.root/"Референсы").mkdir()
        (self.root/"bad.mp4").write_bytes(b"0123456789"*3)
        with self.assertRaises(ValueError):scene_movies.pin(self.cfg,"../bad.mp4")


class RevisionTest(unittest.TestCase):
    def test_refuse_removing_most_equipment_to_make_a_revision_pass(self):
        z=dict(id="part_001")
        rows=[f"part_001 tank steel {i*2} 0 0 1 1 3 0" for i in range(16)]
        part=dict(lines="\n".join(rows),redo="check",items=plan.expand("\n".join(rows),[z])["part_001"])
        response=dict(patches="\n".join(f"{i+1} DROP" for i in range(8)))
        with patch.object(plan,"request",return_value=response),self.assertRaisesRegex(ValueError,"массового"):
            atlas.revise_lines(part,z,"")
        self.assertEqual(len(part['items']),16)

    def test_patch_replaces_only_the_named_primitive(self):
        z=dict(id="part_001")
        def line(x):return f"part_001 tank steel {x} 0 0 1 1 3 0"
        rows=[line(2*i) for i in range(10)]
        part=dict(lines="\n".join(rows),redo="check",items=plan.expand("\n".join(rows),[z])["part_001"])
        with patch.object(plan,"request",return_value=dict(patches="2 "+line(300))):
            with self.assertRaises(ValueError):atlas.revise_lines(part,z,"")
        self.assertEqual(part["lines"],"\n".join(rows))
        with patch.object(plan,"request",return_value=dict(patches="2 "+line(-2)+"\n10 DROP\n0 "+line(42))):
            atlas.revise_lines(part,z,"")
        self.assertEqual([x['x'] for x in part['items']],[0,-2,4,6,8,10,12,14,16,42])

    def test_suggested_merges_are_local_and_recorded(self):
        rows=[dict(id=f"part_{n:03}",label=f"Unit {n}",alias=f"Unit {n}",family="unit") for n in range(1,5)]
        state=dict(catalog=rows,cursor=1,finished=[dict(id=rows[0]['id'])])
        reply=dict(pairs="part_002 part_004\npart_003 part_001\nunknown part_002",separate="none")
        with patch.object(plan,"request",return_value=reply):
            self.assertEqual(atlas.resolve(state,lambda:None),"gather")
        self.assertEqual([x['id'] for x in state['catalog']],['part_001','part_002'])
        self.assertEqual(len(state['synonyms']),2)
        state['rework']=dict(part_001='shape')
        atlas.revisit(state)
        self.assertEqual(state['cursor'],0)
        self.assertEqual(atlas.next_part(state),"gather")
        self.assertEqual(state['cursor'],1)

    def test_wiki_only_fixed_hosts_and_matching_records(self):
        from streamxr.roy import scene_publications as library
        def serve(job):
            host,args=job
            self.assertIn(host,('ru.wikipedia.org','commons.wikimedia.org'))
            if host=='ru.wikipedia.org':
                return [dict(title="Учебный макет",extract="Учебный макет из металла и древесины.")]
            return [dict(title="Учебный макет",imageinfo=[dict(url='https://invalid.example/x.jpg')])]
        with patch.object(library,'_read',side_effect=serve) as call:
            self.assertFalse(library.lookup("https://invalid.example",lambda:True))
            call.assert_not_called()
            self.assertEqual(len(library.lookup("Учебный макет",lambda:True)),1)

    def test_archived_photo_requires_matching_publication_and_digest(self):
        from PIL import Image
        from streamxr.roy import scene_photos
        with tempfile.TemporaryDirectory() as name:
            path=Path(name).resolve()
            refs=path/"Референсы"
            photos=refs/"Фотографии"
            photos.mkdir(parents=True)
            out=path/"out"
            out.mkdir()
            check=path/"Проверка"
            check.mkdir()
            src=dict(id="S1",url="https://example.org/public",kind="reference")
            run=scene_photos.archived
            (refs/"41.json").write_text(json.dumps(dict(url=src["url"],images=["photo.jpg"])))
            original=photos/"41-00.jpg"
            Image.new("RGB",(321,180)).save(original)
            data={'files':{original.relative_to(path).as_posix():dict(sha256=order.sha(original))}}
            (check/"Сверка.json").write_text(json.dumps(data))
            self.assertEqual(len(run(refs,[src],lambda:True,out)),1)
            self.assertEqual(run(refs,[dict(src,url="https://example.org/other")],lambda:True,out),[])
            original.write_bytes(b"other")
            self.assertEqual(run(refs,[src],lambda:True,out),[])

if __name__=="__main__":unittest.main()
