"""Blind-image and stage-binding tests. No network, external service, or customer data."""
import base64
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from streamxr.roy import brain_mcp as mcp, qwen_mcp as qwen
from streamxr.roy import scene_atlas as atlas, scene_audit, scene_order as order
from streamxr.roy import scene_pixels as pixels, scene_plan as plan, scene_visual as vision


class Images(unittest.TestCase):
    def setUp(self):
        scope=tempfile.TemporaryDirectory()
        self.addCleanup(scope.cleanup)
        self.root=Path(scope.name).resolve()/"StreamXR_Projects"/"Test"
        self.root.mkdir(parents=True)
        self.image=self.root/"image.png"
        Image.new("RGB",(256,128),"yellow").save(self.image)
        self.sheet=pixels.contact([("P1",self.image)])
        self.mode=plan.selection(dict(public_qwen_xhigh=True))
        handle=plan._active.set((self.mode,lambda:None))
        self.addCleanup(plan._active.reset,handle)

    def test_blind_marker_not_in_prompt_and_required(self):
        def answer(args):
            mcp._validate(args)
            self.assertEqual(args['images'],[self.sheet.jpeg])
            self.assertNotIn(self.sheet.mark,json.dumps({k:v for k,v in args.items() if k!='images'}))
            self.assertEqual(args['model'],'qwen4-max')
            return dict(answer='yes',sheet_codes=self.sheet.mark)
        with patch.object(mcp,"call",side_effect=answer):
            self.assertEqual(plan.request("task",{},dict(answer=100),images=[self.sheet]),dict(answer='yes'))
        with patch.object(mcp,"call",return_value=dict(answer='yes',sheet_codes="MISSING")):
            with self.assertRaises(mcp.CallError) as fail:
                plan.request("task",{},dict(answer=100),images=[self.sheet])
            self.assertEqual(fail.exception.phase,'image_receipt')

    def test_reject_bad_payloads_and_other_model(self):
        for image in ("https://address","@secret","",base64.b64encode(b"not an image").decode()):
            with self.assertRaises((ValueError,OSError)):
                pixels.decode(image)
        args=dict(**self.mode,system="system",data={},schema={"type":"object"},budget=800)
        for override in (dict(images=[]),dict(images=[self.sheet.jpeg]*5),
                         dict(images=[self.sheet.jpeg],provider="codex"),dict(path="not-allowed"),
                         dict(images=[self.sheet.jpeg],data=dict(text="password=example"))):
            self.assertRaises(ValueError,mcp._validate,dict(args,**override))
        sheet=pixels.contact([("V1",self.image)])
        self.assertRaises(mcp.CallError,pixels.verify,[self.sheet,sheet],self.sheet.mark)
        self.assertRaises(ValueError,pixels.contact,[("../file",self.image)])

    def test_qwen_receives_only_checked_jpeg_in_long_workspace_path(self):
        def inspect(args,cwd,stdin,timeout,*,env):
            self.assertEqual(cwd,cwd.resolve())
            self.assertEqual((cwd/'plate01.jpg').read_bytes(),pixels.decode(self.sheet.jpeg))
            self.assertEqual(stdin.count(b"@"),1)
            self.assertTrue(stdin.startswith(b"@plate01.jpg\n"))
            self.assertIn(b"\\u0040",stdin)
            self.assertIn('--safe-mode',args)
            self.assertEqual(args[args.index('--max-tool-calls')+1],"0")
            return b"valid"
        with patch.object(qwen,'_catalog',return_value=(["node"],{"qwen4-max":["xhigh"]},"read_file")) as cat, \
             patch.object(qwen,'_run',side_effect=inspect), patch.object(qwen,'_result',return_value={"v":2}):
            self.assertEqual(qwen.complete("qwen4-max","xhigh","@arbitrary",{"x":"@arbitrary"},
                dict(type="object"),1000,images=[self.sheet.jpeg]),{"v":2})
            self.assertEqual(cat.call_args.kwargs["vision_model"],"qwen4-max")
            self.assertFalse(cat.call_args.args[0].exists())

    def test_one_row_per_image_and_no_secret_digests_to_prompt(self):
        rec=[dict(id="P1"),dict(id="V1")]
        rows="P1|candidate|side|one\nV1|reject|unknown|two"
        result=vision._classify(rows,rec)
        self.assertEqual(set(result),{"P1","V1"})
        for bad in (rows.splitlines()[0],rows.replace("V1","P1"),"NONE",rows.replace("side","north")):
            self.assertRaises(ValueError,vision._classify,bad,rec)
        data=dict(visual=dict(views=["side"],classification=result,change="...",map="...",
                              sheets=[self.sheet.receipt()]))
        self.assertNotIn("sha256",json.dumps(vision.findings(data)))

    def test_compare_draft_assess_and_independent_code_receipts(self):
        token="a"*32
        cfg=dict(plant="Test",title="Test",root=str(self.root),directory="Result",id="order",
                 atlas=1,public_cache=True,public_qwen_xhigh=True,query="Factory Test",topic="Test")
        for stem in ("map","top"):
            Image.new("RGB",(200,120),"lightblue").save(self.root/(stem+".png"))
        cfg["overhead"]=scene_audit.images(self.root,["map.png","top.png"],overhead=True)
        z=dict(id="part_001",alias="Unit",label="Plant")
        folder=atlas.run.folder(cfg,token)
        folder.mkdir()
        (folder/"photo.jpg").write_bytes(pixels.decode(self.sheet.jpeg))
        photo=dict(id="P1",filename="photo.jpg",sha256=order.sha(folder/"photo.jpg"),source="S1",caption="caption")
        p=dict(token=token,photos=[photo],sources=[],video=dict(frames=[]),expanded=True)
        data=dict(catalog=[z],cursor=0,part=p,map=dict(missing="..."))
        answers=iter([dict(rows="P1|general|side|unknown",map="map",change="...",queries="NONE"),
                      dict(brief="unknown",sources="NONE",photos="NONE",
                           lines="part_001 tank steel 0 0 0 1 1 2 0 8 1 4 0"),
                      dict(review="unknown",redo="NONE",gaps="more")])
        counts=[]
        def ask(args):
            mcp._validate(args)
            counts.append(len(args["images"]))
            return dict(**next(answers),sheet_codes=" ".join(["12345"]*counts[-1]))
        with patch.object(mcp,'call',side_effect=ask),patch.object(pixels.secrets,'randbelow',return_value=2345):
            self.assertEqual(vision.compare(cfg,data,lambda:None),'draft')
            self.assertEqual(atlas.draft(cfg,data,lambda:None),'angles')
            p.update(render="b"*32,observed={},hashes={"result.blend":"a"*64})
            dest=atlas.run.folder(cfg,p["render"])
            dest.mkdir()
            for v in atlas.VIEWS:
                f=dest/(v+".png")
                f.write_bytes(self.image.read_bytes())
                p["hashes"][f.name]=order.sha(f)
            self.assertEqual(atlas.assess(cfg,data,lambda:None),"store")
            self.assertEqual(counts,[2,2,3])
            self.assertFalse(p["visual"]["views"])
            self.assertEqual(p["inspections"][-1]["sheets"][-1]["labels"][1],"new top")
            (dest/'top.png').write_bytes(b"bad")
            self.assertRaises(ValueError,vision.sheets,cfg,data,render=True)

    def test_revisit_end_of_batch_after_failure_does_not_repeat_forever(self):
        data=dict(catalog=[dict(id="a"),dict(id="b"),dict(id="c")],cursor=1,
                  revision=dict(id="b",resume=2),image_batch=dict(originals={"a":"x","b":"y"}),
                  finished=[dict(id="a",visual_method=vision.VERSION,photo_candidates=2),dict(id="b")])
        self.assertEqual(atlas.next_part(data),"gather")
        self.assertEqual(data["rework"],{"b":"evidence"})
        atlas.revisit(data)
        self.assertEqual(data["cursor"],1)
        self.assertEqual(atlas.next_part(data),"gather")
        self.assertEqual(data["cursor"],2)
        self.assertEqual(data["rework"],{})

    def test_clean_short_designation_does_not_absorb_exclusion(self):
        from streamxr.roy import scene_photo_index as idx
        z=dict(label="Маяк РБ-42 вне Пилота",alias="маяк на берегу")
        self.assertEqual(idx.subject(z["label"]),"Маяк РБ-42")
        self.assertEqual(idx.subject("Башня (канд.)"),"Башня")
        self.assertFalse(idx.score(z,"Маяк РБ-41"))
        with patch.object(plan,"request",return_value=dict(queries="https://invalid")):
            data=dict(catalog=[z|dict(id="a")],cursor=0)
            self.assertEqual(vision.propose(dict(query="Условный порт"),data,lambda:None),"references")
            self.assertIn("Условный порт Маяк РБ-42 фото",data["specific_queries"])
            self.assertFalse(any("Пилота" in s for s in data["specific_queries"]))
