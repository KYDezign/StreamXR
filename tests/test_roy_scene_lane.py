"""Проверки заданий сцены на вымышленных данных без сети, моделей и редактора."""
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from streamxr.roy import dispatch, executor, goals, scene_order as order
from streamxr.roy import scene_plan as plan, scene_run as run, scene_worker as worker


SOURCES = [dict(id="S1", kind="page"), dict(id="S2", kind="snippet"),
           dict(id="S3", kind="reference")]
LINE = "a0 box blue 0 0 0 2 4 6 90 3 1 5 0"


def inventory(n=8):
    kinds = sorted(plan.FAMILIES)
    return "\n".join(f"a{i}|{kinds[i % len(kinds)]}|Образец {i}|S3,S2,S7,S1,S1|Три фигуры"
                     for i in range(n))


def parsed(text):
    return plan.parse_zones({"zones": text}, SOURCES, plan.FAMILIES)


def draft():
    zones = parsed(inventory())
    items = plan.expand("\n".join(LINE.replace("a0", z["id"]) for z in zones), zones)
    return dict(zones=zones, items=items, sources=deepcopy(SOURCES),
                analysis="Учебный пример", search={"terms": []}, audit="Проверено")


def report(scene):
    return dict(parts=[dict(id=p["id"], items=len(p["items"]), meshes=1, faces=18)
                       for p in scene["parts"]], cameras=["overview", "top"],
                base=dict(meshes=0, faces=0), blender="5.2.0 LTS", device="GPU")


class ScenePlan(unittest.TestCase):
    def test_inventory_evidence_and_scope(self):
        zones = parsed(inventory())
        self.assertEqual(len(zones), 8)
        self.assertEqual(zones[0]["refs"], ["S1", "S3"])
        self.assertEqual(parsed(inventory().replace("S3,S2,S7,S1,S1", "?"))[0]["refs"], [])
        for bad in (inventory(7), inventory(25), inventory().replace("unit", "storage"),
                    inventory().replace("a0", "a1"), inventory().replace("a0", "../other"),
                    inventory().replace("a0", "x"*29), inventory().replace("support", "custom"),
                    inventory().replace("Три фигуры", ""), inventory()+"|extra"):
            with self.subTest(bad=bad[:25]), self.assertRaises(ValueError):
                parsed(bad)

    def test_queries_stay_within_owner_topic(self):
        query, topic = "Макет Альфа", "Макет Альфа АБВ"
        safe = [query, query+" общий вид", "АБВ сверху"]
        bad = ["https://example.invalid", query+" abc", query+" 34", "общий вид",
               "Альфа Макет", query+" | фото", query+" localhost", query+" ../план",
               "АБВ сверху; план", "АБВ "+"план "*7, query+"\tфото", "АБВ 📌"]
        self.assertEqual(plan.approved_terms("\n".join([*safe, safe[0], *bad]), query, topic), safe)
        for text in bad:
            with self.subTest(text=text), self.assertRaises(ValueError):
                plan.approved_terms(text, query, topic)
        queries = [query+" "+word for word in "вид план фото монтаж панорама схема видео карта парк".split()]
        self.assertEqual(plan.approved_terms("\n".join(queries), query, topic), queries[:8])

    def test_repeat_and_rotation_preserve_local_positions(self):
        rows = plan.expand(LINE, [{"id": "a0"}])["a0"]
        self.assertEqual([o["x"] for o in rows], [0, 5, 10])
        self.assertEqual(rows[1], dict(x=5, y=0, z=0, w=2, d=4, h=6, yaw=90,
                                       kind="box", material="blue"))
        with self.assertRaises(ValueError):
            plan.expand(LINE, [{"id": "a0"}, {"id": "missing"}])

    def test_only_bounded_numeric_geometry(self):
        for i, bad in enumerate(("../other", "script", "file://local", "89", "-60", "-1",
                                 "0", "nan", "141", "45", "11", "11", "inf", "361")):
            fields = LINE.split()
            fields[i] = bad
            with self.subTest(field=i, bad=bad), self.assertRaises(ValueError):
                plan.expand(" ".join(fields), [{"id": "a0"}])
        for text in ("", LINE+" extra", LINE.replace("3 1", "2 1"), LINE.replace("3 1", "9 6"),
                     LINE+"\npython: do_something()"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                plan.expand(text, [{"id": "a0"}])

    def test_no_repetition_at_zero_spacing(self):
        for repeat in ("3 1 0 0", "1 3 0 0", "3 2 5 0", "2 3 0 5"):
            with self.subTest(repeat=repeat), self.assertRaises(ValueError):
                plan.expand(LINE.replace("3 1 5 0", repeat), [{"id": "a0"}])

    def test_compose_reserves_center_without_mutating_the_draft(self):
        data = draft()
        original = deepcopy(data)
        for has_base in (True, False):
            scene = run.compose(data, has_base)
            self.assertEqual([p["id"] for p in scene["parts"]], [z["id"] for z in data["zones"]])
            centers = {(p["items"][0]["x"], p["items"][0]["y"]) for p in scene["parts"]}
            self.assertEqual(len(centers), len(data["zones"]))
            self.assertEqual((0, 0) in centers, not has_base)
            self.assertEqual(data, original)
        data["items"]["a0"] *= plan.LIMIT
        with self.assertRaises(ValueError):
            run.compose(data, False)
        original["zones"][0]["id"] = "a1"
        with self.assertRaises(ValueError):
            run.compose(original, True)


class SceneReadback(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.scene = run.compose(draft(), False)

    def read(self, record, has_base=False):
        (self.folder/"observed.json").write_text(json.dumps(record), encoding="utf-8")
        return run.observed(self.folder, self.scene, has_base)

    def test_report_and_blender_camera_suffixes(self):
        expected = report(self.scene)
        self.assertEqual(self.read(expected), expected)
        expected.update(cameras=["top.001", "overview.002"], base=dict(meshes=1, faces=6))
        self.assertEqual(self.read(expected, True), expected)

    def test_forged_counts_and_missing_parts(self):
        for field, value in (("id", "a1"), ("items", 2), ("items", 3.0), ("meshes", "1"),
                             ("meshes", True), ("faces", -1), ("faces", 0), ("extra", "text")):
            record = report(self.scene)
            record["parts"][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.read(record)
        record = report(self.scene)
        record["parts"].pop()
        with self.assertRaises(ValueError):
            self.read(record)

    def test_reject_other_cameras_and_malformed_base(self):
        for cameras in (["top", "top"], ["left", "right"], ["top", "top.001"],
                        ["overview", "top", "top"], ["overview", "top.abc"]):
            with self.subTest(cameras=cameras), self.assertRaises(ValueError):
                self.read(dict(report(self.scene), cameras=cameras))
        for has_base, meshes, faces in ((True, 1, 0), (False, 1, 2), (True, -1, 1),
                                        (False, 0, 5), (True, True, 6), (True, 0, 0)):
            with self.subTest(meshes=meshes, faces=faces), self.assertRaises(ValueError):
                self.read(dict(report(self.scene), base=dict(meshes=meshes, faces=faces)), has_base)


class SceneFiles(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()/"StreamXR_Projects"/"Sample"
        root.mkdir(parents=True)
        self.cfg = dict(title=root.name, root=str(root), directory="Output", base="")
        token=plan._active.set((plan.selection({"public_qwen_xhigh": True}),lambda:None))
        self.addCleanup(plan._active.reset,token)
        self.data = draft()
        self.enterContext(patch.object(run, "metrics", return_value={"overview": 100, "top": 100}))
        with patch.object(run, "render", side_effect=self.render):
            self.data["build"] = run.build(self.cfg, self.data, "a"*32, lambda: None)
        self.folder = run.verify(self.cfg, self.data)
        self.destination = order.output(self.cfg)

    def render(self, path, mode, check, base=None):
        check()
        (path/(mode+".log")).write_bytes(b"fixture")
        if mode == "build":
            for name in ("result.blend", "top.png", "overview.png"):
                (path/name).write_bytes(b"fixture")
        else:
            run.dump(path/"observed.json", report(run.compose(self.data, False)))

    def test_publish_once_and_keep_original(self):
        run.publish(self.cfg, self.data)
        self.assertFalse(self.folder.exists())
        audit = json.loads((self.destination/"review.json").read_text(encoding="utf-8"))
        self.assertEqual(audit["sha256"], self.data["build"]["hashes"])
        with self.assertRaises(FileExistsError):
            run.publish(self.cfg, self.data)

    def test_changed_files_block_publication_after_first_verification(self):
        (self.folder/"result.blend").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            run.publish(self.cfg, self.data)
        self.assertFalse(self.destination.exists())

    def test_refuse_untracked_directory_or_replaced_report(self):
        (self.folder/"foreign").mkdir()
        with self.assertRaises(ValueError):
            run.verify(self.cfg, self.data)
        other = self.folder/"review.json"
        other.write_bytes(b"preserve")
        with self.assertRaises((ValueError, FileExistsError)):
            run.publish(self.cfg, self.data)
        self.assertEqual(other.read_bytes(), b"preserve")

    def test_reject_changed_state_with_original_file_hashes(self):
        for key in ("position", "record", "analysis", "sources"):
            changed = deepcopy(self.data)
            if key == "position":
                changed["items"]["a0"][0]["x"] += 1
            elif key == "record":
                changed["build"]["observed"]["parts"][0]["faces"] += 1
            elif key == "analysis":
                changed["analysis"] = "Изменено"
            else:
                changed["sources"].pop()
            with self.subTest(key=key), self.assertRaises(ValueError):
                run.verify(self.cfg, changed)

    def test_base_checksum(self):
        base = self.folder.parent/"sample.blend"
        base.write_bytes(b"base")
        cfg = dict(self.cfg, base=str(base), sha256=order.sha(base))
        self.assertEqual(order.base(cfg), base)
        base.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            order.base(cfg)


class RenderCancellation(unittest.TestCase):
    def test_render_kills_only_its_child_on_cancellation(self):
        path = Path(self.enterContext(TemporaryDirectory())).resolve()
        launch = self.enterContext(patch.object(run.subprocess, "Popen"))
        self.enterContext(patch.object(run.subprocess, "CREATE_NO_WINDOW", 0, create=True))
        self.enterContext(patch.object(Path, "is_file", return_value=True))
        child = launch.return_value
        child.poll.return_value = None
        check = Mock(side_effect=[None, worker.Cancelled()])
        with self.assertRaises(worker.Cancelled):
            run.render(path, "build", check)
        child.kill.assert_called_once_with()
        child.wait.assert_called_once()
        args = launch.call_args.args[0]
        self.assertIn("--disable-autoexec", args)
        self.assertIn("--factory-startup", args)
        self.assertNotIn("--python-expr", args)


class SceneCancellation(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT)")
        db.execute("CREATE TABLE outbox(id INTEGER PRIMARY KEY, owner INTEGER, body TEXT, buttons TEXT, due INTEGER)")
        goals.install(db)
        order.install(db)
        db.execute("INSERT INTO goals(id,owner,project,title,body,created) VALUES(1,1,'p','Test','Test',1)")
        current = lambda n: db.execute("SELECT * FROM goals WHERE id=?", (n,)).fetchone()
        cfg = json.dumps(dict(public_qwen_xhigh=True))
        db.execute("INSERT INTO roy_scene_jobs(goal,config,binding,stage) VALUES(1,?,?,'publish')",
                   (cfg, order.binding(current(1), cfg)))
        db.commit()
        self.worker = SimpleNamespace(db=db, stop=Event(), current=current, clock=lambda: 123,
                                      notify=Mock(), defer=Mock())
        self.enterContext(patch.object(executor, "_agent"))
        self.publish = self.enterContext(patch.object(run, "publish"))
        self.verify = self.enterContext(patch.object(run, "verify"))

    def test_epoch_change_during_verification_blocks_publish(self):
        db = self.worker.db
        self.verify.side_effect = lambda *_: dispatch.fence(db, 1)
        worker.advance(self.worker, self.worker.current(1), worker.entry(db, 1))
        self.verify.assert_called_once()
        self.publish.assert_not_called()
        self.assertEqual(dispatch.epoch(db, 1), 1)
        self.assertIsNone(worker.entry(db, 1)["token"])
        self.assertEqual(worker.entry(db, 1)["stage"], "publish")
        self.assertEqual(self.worker.current(1)["state"], "active")
        self.worker.notify.assert_not_called()

    def test_binding_changed_before_claim(self):
        db = self.worker.db
        db.execute("UPDATE goals SET body='Changed' WHERE id=1")
        worker.advance(self.worker, self.worker.current(1), worker.entry(db, 1))
        self.worker.defer.assert_called_once()
        self.verify.assert_not_called()
        self.publish.assert_not_called()
