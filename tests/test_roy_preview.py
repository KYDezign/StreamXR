"""Read workshop previews through the desktop service using only a temporary project."""
import base64
import hashlib
import io
import json
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image

from streamxr.roy import (brain, brain_service, goals, preview, project_progress,
                          scene_atlas, scene_order, workshop_blender, workshop_decision)


COLORS = {"iso": (190, 60, 30), "front": (40, 100, 220),
          "right": (70, 180, 90), "top": (230, 160, 40)}
SIZE = workshop_blender.WIDTH, workshop_blender.HEIGHT
BEAUTY_COLOR = (133, 86, 182)
BEAUTY_SIZE = (1536, 960)


class WorkshopPreview(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve() / "StreamXR_Projects" / "Test"
        root.mkdir(parents=True)
        cfg = dict(project="a", title=root.name, root=str(root), directory="Workshop", id="test-order",
                   model_profile=dict(provider="qwen", model="qwen4-max", effort="high"))
        self.out = scene_atlas.initialize(cfg)
        self.build = self.render(1)
        self.draft = dict(id="part_001", jobs={"m01": {}}, code={"m01": {"hash": "c"*64}},
                          builds=[self.build])
        self.workshop = dict(reports=[], draft=self.draft)
        self.data = dict(catalog=[dict(id="part_001", label="Первый объект"),
                                  dict(id="part_002", label="Другой объект")],
                         cursor=0, workshop=self.workshop)
        self.db = db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT)")
        db.executemany("INSERT INTO meta VALUES(?,?)", [("owner", "42"), ("rights", '{"a":"read","b":"submit"}')])
        db.execute("CREATE TABLE outbox(id INTEGER PRIMARY KEY,body TEXT,owner INTEGER)")
        goals.install(db)
        scene_order.install(db)
        row = dict(id=9, owner=42, project="a", title=root.name, body="private task")
        db.execute("""INSERT INTO goals(id,owner,project,title,body,created)
                      VALUES(:id,:owner,:project,:title,:body,1)""", row)
        raw = json.dumps(cfg)
        db.execute("""INSERT INTO roy_scene_jobs(goal,config,binding,stage,state_json)
                      VALUES(9,?,?,'assess',?)""", (raw,scene_order.binding(row,raw),json.dumps(self.data)))
        db.commit()
        self.request = self.select(self.visible()[0])

    def render(self, number, phase=0):
        folder = self.out / f"run-{number:032x}"
        folder.mkdir()
        views = {}
        for angle, rgb in COLORS.items():
            path = folder / (angle + ".png")
            Image.new("RGB", SIZE, rgb if number==1 else rgb[::-1]).save(path)
            views[angle] = scene_order.sha(path)
        return dict(run=folder.name, phase=phase, views=views, sha256="d"*64, hashes={"m01":"c"*64},
                    geometry=dict(modules={"m01":{}}, blend="d"*64, inputs="e"*64))

    def save(self, stage="assess"):
        with self.db:
            self.db.execute("UPDATE roy_scene_jobs SET state_json=?,stage=? WHERE goal=9",
                            (json.dumps(self.data),stage))

    def visible(self):
        return project_progress.snapshot(self.db,"a")["goals"][0]["previews"]

    @staticmethod
    def select(meta):
        return dict(action="preview",project="a",goal=9,revision=meta["revision"],
                    version=meta["version"],view="iso")

    def check_image(self, req, rgb, size=SIZE):
        result = brain_service.request(self.db,req)
        self.assertLessEqual(len(json.dumps(result).encode()),brain_service._LIMIT)
        prefix, encoded = result.pop("image").split(",",1)
        self.assertEqual(result,{k:v for k,v in req.items() if k!="action"})
        self.assertEqual(prefix,"data:image/jpeg;base64")
        with Image.open(io.BytesIO(base64.b64decode(encoded,validate=True))) as image:
            self.assertEqual((image.format,image.size),("JPEG",size))
            for value, expected in zip(image.getpixel((1,1)),rgb):
                self.assertAlmostEqual(value,expected,delta=4)

    def test_four_real_views_read_only_and_no_filesystem_metadata(self):
        self.db.execute("PRAGMA query_only=ON")
        count = self.db.total_changes
        meta, = self.visible()
        self.assertIs(meta["hasBeauty"],False)
        key = [self.draft["id"],0,self.build["run"],self.build["sha256"],self.build["views"]]
        self.assertEqual(meta["revision"],hashlib.sha256(json.dumps(key,sort_keys=True).encode()).hexdigest())
        self.assertNotIn(self.build["run"],json.dumps(meta))
        self.assertNotIn("views",meta)
        for angle, rgb in COLORS.items():
            with self.subTest(angle=angle):
                self.check_image(dict(self.request,view=angle),rgb)
        self.assertEqual(self.db.total_changes,count)
        self.assertIsNone(self.db.row_factory)
        self.assertFalse(self.db.in_transaction)

    def beauty(self, rgb=BEAUTY_COLOR, size=BEAUTY_SIZE):
        path = self.out / self.build["run"] / "beauty.png"
        Image.new("RGB",size,rgb).save(path)
        self.build["beauty"] = scene_order.sha(path)
        self.save()
        return dict(self.select(self.visible()[0]),view="beauty")

    def test_beauty_is_optional_and_bound_to_its_own_revision(self):
        request = self.beauty()
        self.assertIs(self.visible()[0]["hasBeauty"],True)
        self.assertNotEqual(request["revision"],self.request["revision"])
        self.assertNotIn(self.build["beauty"],json.dumps(self.visible()))
        self.check_image(request,BEAUTY_COLOR,BEAUTY_SIZE)
        self.check_image(dict(request,view="iso"),COLORS["iso"])
        replacement = self.beauty(rgb=BEAUTY_COLOR[::-1])
        self.assertNotEqual(replacement["revision"],request["revision"])
        with self.assertRaises(ValueError):
            brain_service.request(self.db,request)
        self.check_image(replacement,BEAUTY_COLOR[::-1],BEAUTY_SIZE)

    def test_legacy_and_invalid_beauty_hash_never_allow_a_file_on_disk(self):
        self.beauty()
        del self.build["beauty"]
        with patch.object(preview,"_encode") as encode:
            for digest in (None,"f"*63,"y"*64,False):
                if digest is not None:
                    self.build["beauty"] = digest
                self.save()
                meta, = self.visible()
                self.assertIs(meta["hasBeauty"],False)
                self.assertEqual(self.select(meta),self.request)
                with self.assertRaises(ValueError):
                    brain_service.request(self.db,dict(self.request,view="beauty"))
            encode.assert_not_called()
        preview.archive(self.workshop,self.workshop.pop("draft"))
        self.assertNotIn("beauty",self.workshop["preview_archive"]["items"][0])

    def test_wrong_size_or_modified_beauty_is_unavailable_without_a_substitute(self):
        wrong_size = self.beauty(size=SIZE)
        with self.assertRaises(brain.Unavailable):
            brain_service.request(self.db,wrong_size)
        req = self.beauty()
        path = self.out / self.build["run"] / "beauty.png"
        Image.new("RGB",BEAUTY_SIZE,(0,0,0)).save(path)
        with self.assertRaises(brain.Unavailable):
            brain_service.request(self.db,req)
        self.check_image(dict(req,view="front"),COLORS["front"])

    def test_archive_preserves_beauty_and_safe_phase_name_across_a_new_draft(self):
        self.draft["configurations"] = [dict(label="Первый монтаж",modules=["m01"])]
        req = self.beauty()
        self.assertEqual(self.visible()[0]["label"],"Первый монтаж")
        preview.archive(self.workshop,self.draft)
        self.draft["configurations"] = [dict(label="Новый монтаж"),dict(label="../secret.png")]
        self.draft["builds"] = [self.render(2),self.render(3,phase=1)]
        self.save()
        second, first, archived = self.visible()
        self.assertEqual([x["label"] for x in (second,first,archived)],
                         ["Этап 2","Новый монтаж","Первый монтаж"])
        self.assertIs(archived["hasBeauty"],True)
        self.assertIs(first["hasBeauty"],False)
        self.assertEqual(archived["revision"],req["revision"])
        self.check_image(req,BEAUTY_COLOR,BEAUTY_SIZE)
        self.workshop["preview_archive"]["items"][0]["label"] = "<img src=secret>"
        self.save()
        self.assertEqual(self.visible()[-1]["label"],"Основная сцена")

    def test_only_exact_visible_version_and_request_are_accepted(self):
        self.draft["builds"].append(self.render(2,phase=1))
        self.save()
        newest, first = self.visible()
        self.assertEqual([newest["version"],first["version"]],[2,1])
        self.check_image(self.select(newest),COLORS["iso"][::-1])
        self.check_image(self.request,COLORS["iso"])
        with patch.object(preview,"_encode") as encode:
            for change in (dict(project="b"),dict(goal=8),dict(goal=True),dict(version=True),
                           dict(version=0),dict(version=2),dict(revision=newest["revision"]),
                           dict(revision="0"*64),dict(file="front.png"),dict(path=str(self.out)),
                           dict(view="left"),dict(view="front.png"),dict(view="../top"),dict(view=None),
                           dict(view=["beauty"]),dict(view="beauty.png")):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    brain_service.request(self.db,dict(self.request,**change))
            for key in ("goal","revision","version","project","view"):
                with self.subTest(missing=key), self.assertRaises(ValueError):
                    brain_service.request(self.db,{k:v for k,v in self.request.items() if k!=key})
            encode.assert_not_called()
        self.assertFalse(self.db.in_transaction)

    def test_revocation_and_job_binding_checked_without_closing_callers_transaction(self):
        self.db.row_factory = sqlite3.Row
        self.db.execute("BEGIN")
        self.check_image(self.request,COLORS["iso"])
        with patch.object(preview,"_encode") as encode:
            for sql in ("UPDATE roy_scene_jobs SET binding='different'",
                        "UPDATE meta SET v='{}' WHERE k='rights'",
                        "UPDATE meta SET v='43' WHERE k='owner'"):
                self.db.execute("SAVEPOINT change")
                self.db.execute(sql)
                with self.subTest(sql=sql), self.assertRaises((brain.Unavailable,ValueError)):
                    brain_service.request(self.db,self.request)
                self.assertTrue(self.db.in_transaction)
                self.assertIs(self.db.row_factory,sqlite3.Row)
                self.db.execute("ROLLBACK TO change")
                self.db.execute("RELEASE change")
            encode.assert_not_called()
        self.db.rollback()

    def test_goal_outside_visible_progress_page_does_not_grant_file_access(self):
        self.db.executemany("""INSERT INTO goals(id,owner,project,title,body,created)
                               VALUES(?,42,'a','Other','Task',1)""",[(n,) for n in range(10,15)])
        self.db.commit()
        self.assertNotIn(9,[g["id"] for g in project_progress.snapshot(self.db,"a")["goals"]])
        with patch.object(preview,"_encode") as encode, self.assertRaises(ValueError):
            brain_service.request(self.db,self.request)
        encode.assert_not_called()

    def test_existing_file_of_a_version_no_longer_listed_is_unavailable(self):
        self.draft["builds"].extend(dict(self.build,run=f"run-{n:032x}") for n in range(2,34))
        self.save()
        self.assertEqual([x["version"] for x in self.visible()],list(range(33,1,-1)))
        self.assertTrue((self.out / self.build["run"] / "iso.png").is_file())
        with self.assertRaises(ValueError):
            brain_service.request(self.db,self.request)

    def test_image_tampering_wrong_resolution_and_order_id_are_refused(self):
        folder = self.out / self.build["run"]
        iso = folder / "iso.png"
        iso.write_bytes((folder / "top.png").read_bytes())
        with self.assertRaises(brain.Unavailable) as error:
            brain_service.request(self.db,self.request)
        self.assertNotIn(str(self.out),str(error.exception))
        Image.new("RGB",(32,32)).save(iso)
        self.build["views"]["iso"] = scene_order.sha(iso)
        self.save()
        with self.assertRaises(brain.Unavailable):
            brain_service.request(self.db,self.select(self.visible()[0]))
        (self.out / "order.id").write_text("another-order",encoding="ascii")
        with self.assertRaises(brain.Unavailable):
            brain_service.request(self.db,dict(self.select(self.visible()[0]),view="top"))

    def test_research_archives_only_verified_projections_for_current_object(self):
        self.build["review"] = dict(module="m01",findings="private remarks")
        self.draft["builds"].append(dict(self.build,hashes={}))
        self.data["part"] = dict(photos=[],video=dict(frames=[]))
        stage,_ = workshop_decision._apply({},self.data,"a"*64,"research","Новые виды",True)
        self.save(stage)
        self.assertNotIn("draft",self.workshop)
        self.assertNotIn("private remarks",json.dumps(self.workshop["preview_archive"]))
        archived, = self.visible()
        self.assertEqual(self.select(archived),self.request)
        self.assertTrue(archived["reviewed"] and archived["rework"])
        self.check_image(self.request,COLORS["iso"])
        self.data["cursor"] = 1
        self.save(stage)
        self.assertEqual(self.visible(),[])
        with self.assertRaises(ValueError):
            brain_service.request(self.db,self.request)

    def test_malformed_archive_does_not_expose_a_run_or_resolve_arbitrary_paths(self):
        preview.archive(self.workshop,self.workshop.pop("draft"))
        items = self.workshop["preview_archive"]["items"]
        record, = items
        for change in (dict(run="../"+record["run"]),dict(phase=-1),dict(phase=True),
                       dict(views={"iso":record["views"]["iso"]})):
            with self.subTest(change=change):
                items[0] = dict(record,**change)
                self.save("formulate")
                self.assertEqual(self.visible(),[])
                with self.assertRaises(ValueError):
                    brain_service.request(self.db,self.request)
