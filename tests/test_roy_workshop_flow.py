"""Offline workshop integration. In-memory queue, synthetic assets, no model or editor."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from streamxr.roy import dispatch, executor, goals, scene_atlas as atlas, scene_order as order
from streamxr.roy import scene_pixels as pixels, scene_plan as plan, scene_visual as vision
from streamxr.roy import scene_worker as worker, workshop, workshop_blender, workshop_code
from streamxr.roy import workshop_lessons, workshop_order


MODEL = dict(provider="qwen", model="qwen4-max", effort="xhigh")
PINS = dict(manifest="a"*64, blender="b"*64)
MEMORY = dict(history="c"*64, lessons=["Проверяй стыки в двух проекциях."])
JOBS = ("P1|Боковая панель|Край у основания|Проверить наклон слева\n"
        "P2|Верхняя крышка|Ось по центру|Проверить верхний край")
BRIEF = dict(profile="Макет", axes="Локальные", modules=JOBS, gaps="Сзади не видно.")
SETS = dict(sets="Состояние | m01 m02", decision="Кадр одного периода")
FIX = "Уточни высоту боковой панели по левой кромке."
REVIEW = dict(findings="Вид спереди", gaps="Задняя стенка", module="m01",
              change=FIX, lesson="PRIVATE: предметная подсказка")
ITEM = dict(id="part_002", label="Учебный объект")
SHEET = pixels.Sheet("sample", "32145", ("P1", "P2"), "e"*64)


def piece(x, h):
    src = f"def layout():\n    group('Sample')\n    box(({x},0,2),(4,2,{h}),'steel')"
    return dict(code=src, rationale="Объём", joints="Стык")


class WorkshopFlow(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()/"StreamXR_Projects"/"Test"
        self.root.mkdir(parents=True)
        self.cfg = dict(root=str(self.root), title="Test", directory="Archive", id="study",
                        project="local", atlas=1, public_cache=True, overhead=["fixture"],
                        model_profile=MODEL.copy())
        self.base = atlas.initialize(self.cfg)
        self.old = self.base / ITEM["id"]
        self.old.mkdir()
        photos = []
        for i in [1, 2]:
            path = self.old / ("photo-" + sha256(bytes([i])).hexdigest()[:24] + ".jpg")
            path.write_bytes(bytes([i]))
            photos.append(dict(id=f"P{i}", source="S1", filename=path.name, sha256=order.sha(path),dhash=str(i)*32))
        self.doc = dict(object=ITEM, photos=photos, video=dict(frames=[]), queries=["test"],
                        sources=[dict(id="S1", kind="page", title="Материалы", excerpt="Обзор")],
                        studio=dict(profile=MODEL, layout="PRIVATE: previous design"),
                        hashes={"result.blend":"d"*64},
                        visual=dict(method=vision.VERSION, classification={
                            ref["id"]:dict(kind="candidate") for ref in photos},
                            views=["top","front"], map="Есть ориентир", change="Без изменений"))
        receipt = self.old / "review.json"
        atlas.run.dump(receipt, self.doc)
        finished = dict(id=ITEM["id"], folder=self.old.name, visual_method=vision.VERSION,
                        sha256=self.doc["hashes"]["result.blend"], receipt_sha256=order.sha(receipt))
        state = dict(finished=[finished], catalog=[dict(id="part_001", label="Другой"), ITEM])
        self.db = db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT)")
        db.executemany("INSERT INTO meta VALUES(?,?)",
                       [("owner","1"), ("rights",json.dumps({"local":"submit"}))])
        db.execute("CREATE TABLE outbox(id INTEGER PRIMARY KEY, owner INTEGER, body TEXT, buttons TEXT, due INTEGER)")
        goals.install(db)
        order.install(db)
        db.execute("INSERT INTO goals(id,owner,project,title,body,created,state) "
                   "VALUES(1,1,'local','Test','Study',0,'paused')")
        self.current = lambda n: db.execute("SELECT * FROM goals WHERE id=?", (n,)).fetchone()
        raw = json.dumps(self.cfg)
        db.execute("INSERT INTO roy_scene_jobs(goal,config,binding,stage,state_json) "
                   "VALUES(1,?,?,'store',?)", (raw,order.binding(self.current(1),raw),json.dumps(state)))
        db.commit()
        self.runner = SimpleNamespace(db=db, stop=Event(), current=self.current, clock=lambda: 123,
                                      notify=Mock(), defer=Mock())
        self.enterContext(patch.object(executor, "_agent"))
        self.model = self.enterContext(patch.object(order.brain, "snapshot", return_value=MODEL.copy()))
        self.learn = self.enterContext(patch.object(workshop_lessons, "learn", return_value=deepcopy(MEMORY)))
        self.builder = self.enterContext(patch.object(workshop_blender, "build", side_effect=self.build))
        self.enterContext(patch.object(vision, "sheets", return_value=[SHEET]))
        self.contact = self.enterContext(patch.object(pixels, "contact", side_effect=lambda entries:
            pixels.Sheet("sample", SHEET.mark, tuple(k for k, _ in entries), "a"*64)))
        self.replies = []
        self.mcp = self.enterContext(patch.object(plan.brain_mcp, "call", side_effect=self.infer))
        self.addCleanup(plan._active.reset, plan._active.set((MODEL.copy(), lambda:None)))

    def infer(self, args):
        plan.brain_mcp._validate(args)
        self.assertEqual({k:args[k] for k in MODEL}, MODEL)
        self.assertNotIn(str(self.root), str(args))
        if "measurements" in args["data"]:
            self.assertNotIn("geometry_sha256", str(args["data"]))
            for record in args["data"]["measurements"].values():
                self.assertIn("bounds", record)
                self.assertIn("faces", record)
        reply = deepcopy(self.replies.pop(0))
        if args.get("images"):
            reply.setdefault("sheet_codes", " ".join(SHEET.mark for _ in args["images"]))
        plan.brain_mcp._check(reply, args["schema"])
        return reply

    def build(self, root, pins, run, modules, guard):
        self.assertTrue(guard())
        self.assertEqual(root, self.root)
        self.assertTrue(run.is_relative_to(self.out))
        self.assertEqual(pins["history"], MEMORY["history"])
        run.mkdir()
        def fake(name):
            path = run / name
            path.write_bytes((run.name + name).encode())
            return order.sha(path)
        blend = fake("result.blend")
        parts = {k:dict(meshes=1, faces=6, vertices=8, bounds=[[0,0,0],[4,2,4]],
                        geometry_sha256=workshop.digest(src)) for k,src in modules.items()}
        n = len(parts)
        geometry = dict(modules=parts, meshes=n, faces=n*6, vertices=n*8, blend=blend,
                        inputs=workshop.digest(modules))
        views={k:dict(sha256=fake(k+".png")) for k in ("top","front","right","iso")}
        atlas.run.dump(run/"inputs.json",modules)
        geometry["inputs"]=order.sha(run/"inputs.json")
        atlas.run.dump(run/"build.json",geometry)
        atlas.run.dump(run/"readback.json",dict(geometry,views={k:v["sha256"] for k,v in views.items()}))
        return dict(sha256=blend,geometry=geometry,views=views)

    def assign(self, project="local"):
        return workshop_order.assign(self.db, 1, project, ITEM["id"], PINS.copy())

    def start(self):
        self.n = self.assign()
        job = worker.entry(self.db, self.n)
        self.cfg, self.data = json.loads(job["config"]), json.loads(job["state_json"])
        self.out = atlas.work(self.cfg)

    def advance(self, stage):
        return workshop.advance(stage, self.cfg, self.data, "a"*32, lambda:True, lambda:None, self.db)

    def run_step(self, expected):
        worker.advance(self.runner, self.current(self.n), worker.entry(self.db,self.n))
        job = worker.entry(self.db,self.n)
        self.assertEqual(job["stage"], expected, self.current(self.n)["note"])
        self.assertIsNone(job["token"])
        self.assertEqual(job["lease"], 0)
        self.data = json.loads(job["state_json"])

    def test_local_effort_change_preserves_parent_and_old_code_and_rejects_replay(self):
        from streamxr.roy import qwen_mcp
        cfg={**self.cfg,"public_qwen_xhigh":True}
        cfg.pop("model_profile")
        raw=json.dumps(cfg)
        with self.db:
            self.db.execute("UPDATE roy_scene_jobs SET config=?,binding=? WHERE goal=1",
                            (raw,order.binding(self.current(1),raw)))
        self.start()
        self.replies=[BRIEF,piece(1,2)]
        for stage in ("briefing","fabricate","fabricate"):
            self.run_step(stage)
        parent=dict(worker.entry(self.db,1))
        job=worker.entry(self.db,self.n)
        old=json.loads(job["state_json"])["workshop"]["draft"]
        self.assertIn("m01",old["code"])
        self.assertEqual(MODEL,old["code"]["m01"]["profile"])
        self.addCleanup(plan._active.reset,plan._active.set(None))
        def change():
            return workshop_order.reduce_effort(self.db,self.n,"local",job["binding"])
        with patch.object(qwen_mcp,"probe",return_value=dict(available=True,efforts_by_model={"qwen4-max":["high"]})):
            with self.assertRaises(PermissionError):
                change()
            with self.db:
                self.db.execute("UPDATE goals SET state='paused' WHERE id=?",(self.n,))
            self.assertEqual(change(),dict(MODEL,effort="high"))
            updated=worker.entry(self.db,self.n)
            self.assertEqual(dict(worker.entry(self.db,1)),parent)
            self.assertEqual(json.loads(updated["state_json"])["workshop"]["draft"],old)
            self.assertEqual(plan.selection(json.loads(updated["config"])),dict(MODEL,effort="high"))
            self.assertEqual(order.binding(self.current(self.n),updated["config"]),updated["binding"])
            with self.assertRaises(PermissionError):
                change()

    def test_owner_fork_uses_only_bound_evidence_and_does_not_replace_checkpoint(self):
        old = dict(worker.entry(self.db,1))
        self.start()
        self.assertEqual(self.assign(), self.n)
        self.assertEqual(dict(worker.entry(self.db,1)), old)
        self.assertEqual(self.data["catalog"][0], ITEM)
        self.assertEqual(self.data["finished"], [])
        self.assertNotIn("PRIVATE", str(self.data))
        self.assertEqual(self.data["workshop"]["lessons"], MEMORY["lessons"])
        self.assertIn(MEMORY["lessons"][0], (self.out/"SKILL.md").read_text("utf8"))
        self.assertEqual(self.data["part"]["origin"], order.sha(self.old/"review.json"))
        for ref in self.data["part"]["photos"]:
            local = atlas.part_path(self.cfg,self.data)/ref["filename"]
            self.assertEqual(order.sha(local), ref["sha256"])
            self.assertNotEqual(local.parent, self.old)

    def test_wrong_project_and_withdrawn_rights_cannot_start(self):
        with self.assertRaises(PermissionError):
            self.assign("other")
        self.db.execute("UPDATE meta SET v='{}' WHERE k='rights'")
        with self.assertRaises(PermissionError):
            self.assign()
        self.learn.assert_not_called()
        self.mcp.assert_not_called()

    def test_changed_evidence_refused_before_model(self):
        (self.old/self.doc["photos"][0]["filename"]).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.assign()
        self.assertEqual(self.db.execute("SELECT count(*) FROM goals").fetchone()[0], 1)
        self.mcp.assert_not_called()

    def test_worker_stops_at_model_switch(self):
        self.start()
        self.model.return_value = dict(MODEL, effort="low")
        self.run_step("teach")
        self.runner.defer.assert_called_once()
        self.mcp.assert_not_called()

    def test_no_photos_research_once_then_record_gap(self):
        self.start()
        p = self.data["part"]
        p["photos"] = []
        p["visual"]["classification"] = {}
        self.assertEqual(self.advance("briefing"), "formulate")
        self.assertNotIn("part",self.data)
        self.data["part"] = p
        self.assertEqual(self.advance("briefing"), "store")
        report = self.data["workshop"]["reports"][0]
        self.assertTrue(report["problem"])
        self.assertFalse(report["verified_identity"])
        self.assertIsNone(report["sha256"])
        self.builder.assert_not_called()
        self.mcp.assert_not_called()

    def test_research_does_not_commission_another_blind_rebuild(self):
        self.start()
        p=self.data["part"]
        self.data["workshop"].update(research_views=True,research_previous=["f"*64])
        for r in p["visual"]["classification"].values():
            r["view"]="oblique"
        self.assertEqual(self.advance("briefing"),"formulate")
        self.data["part"]=p
        self.assertEqual(self.advance("briefing"),"store")
        self.assertTrue(self.data["workshop"]["reports"][-1]["incomplete"])
        self.assertEqual(self.data["cursor"],0)
        self.mcp.assert_not_called()
        self.builder.assert_not_called()

    def test_plan_rejects_missing_sources_and_duplicate_tasks(self):
        for text in ("", JOBS.replace("P1","P9"), JOBS + "\n" + JOBS.splitlines()[0],
                     JOBS.replace("Край у основания","?")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                workshop._plan(dict(modules=text), {"P1":"S1","P2":"S1"})

    def test_invalid_visual_receipt_does_not_start_coding(self):
        self.start()
        self.replies = [dict(BRIEF, sheet_codes="99999")]
        with self.assertRaises(plan.brain_mcp.CallError):
            self.advance("briefing")
        self.assertNotIn("draft", self.data["workshop"])
        self.builder.assert_not_called()

    def test_code_requires_module_image_receipt_before_compilation(self):
        self.start()
        self.replies=[BRIEF,dict(piece(0,2),sheet_codes="99999")]
        self.assertEqual(self.advance("briefing"),"fabricate")
        with self.assertRaises(plan.brain_mcp.CallError) as err:
            self.advance("fabricate")
        self.assertEqual(err.exception.phase,"image_receipt")
        self.assertEqual([k for k,_ in self.contact.call_args.args[0]],["P1"])
        self.assertFalse(self.data["workshop"]["draft"]["code"])
        self.builder.assert_not_called()

    def test_untrusted_python_never_runs_or_reaches_editor(self):
        self.start()
        raw = "def layout():\n    print('unexpected execution')"
        self.replies = [BRIEF, dict(piece(0,2),code=raw),piece(0,2)]
        self.assertEqual(self.advance("briefing"), "fabricate")
        with patch("builtins.print") as output:
            self.assertEqual(self.advance("fabricate"), "fabricate")
            output.assert_not_called()
        d = self.data["workshop"]["draft"]
        self.assertEqual(d["code"], {})
        self.assertEqual(d["next"], "m01")
        self.assertEqual(len(d["attempts"]), 1)
        self.assertEqual(self.advance("fabricate"), "fabricate")
        self.assertEqual(d["next"], "m02")
        self.assertTrue(self.mcp.call_args.args[0]["data"]["compiler"])
        self.builder.assert_not_called()

    def test_repeated_structure_on_another_object_never_built(self):
        self.start()
        self.replies = [BRIEF,piece(1,2),piece(9,4),SETS]
        for stage in ("briefing","fabricate","fabricate","integrate"):
            self.advance(stage)
        signature = workshop_code.model_structure({"a":piece(21,2)["code"],"b":piece(29,4)["code"]})
        self.data["workshop"]["reports"].append(dict(id="part_001",signature=signature))
        self.assertEqual(self.advance("integrate"), "store")
        self.builder.assert_not_called()
        report = self.data["workshop"]["reports"][-1]
        self.assertTrue(report["problem"])
        self.assertFalse(report["verified_identity"])

    def test_worker_one_module_feedback_version_history_and_manual_review(self):
        self.start()
        self.replies = [BRIEF,piece(0,2),piece(9,4),SETS,REVIEW,piece(0,3),dict(REVIEW,module="NONE")]
        for stage in ("briefing","fabricate","fabricate","integrate","integrate","assess"):
            self.run_step(stage)
        first = self.data["workshop"]["draft"]["builds"][0]
        first_origin = self.out / first["run"] / "origin.json"
        old_hash = order.sha(first_origin)
        self.run_step("fabricate")
        d = self.data["workshop"]["draft"]
        self.assertEqual((d["next"],d["repair"],d["revisions"]), ("m01",FIX,1))
        self.run_step("integrate")
        args = self.mcp.call_args.args[0]["data"]
        self.assertEqual(args["object"], ITEM)
        self.assertEqual(args["change"], FIX)
        self.assertEqual(args["previous"], piece(0,2)["code"])
        self.assertEqual(set(args["interface"]), {"m02"})
        self.assertEqual(set(args["observations"]), {"P1"})
        for stage in ("assess","lesson","store","store"):
            self.run_step(stage)
        self.assertEqual(order.sha(first_origin), old_hash)
        self.assertEqual(self.builder.call_count,2)
        self.assertEqual(self.mcp.call_count,7)
        self.assertEqual(self.current(self.n)["state"], "paused")
        self.assertEqual(self.data["cursor"], 0)
        w = self.data["workshop"]
        self.assertIn(MEMORY["lessons"][0], w["lessons"])
        self.assertNotIn("PRIVATE", str(w["lessons"]))
        report = w["reports"][0]
        self.assertTrue(report["needs_review"])
        self.assertFalse(report["verified_identity"])
        self.assertEqual(order.sha(self.out/report["receipt"]),report["receipt_sha256"])
        versions = w["draft"]["builds"]
        self.assertEqual(len(versions),2)
        self.assertNotEqual(versions[0]["run"], versions[1]["run"])
        self.assertEqual(versions[0]["hashes"]["m02"], versions[1]["hashes"]["m02"])
        self.assertNotEqual(versions[0]["hashes"]["m01"], versions[1]["hashes"]["m01"])
        self.assertEqual([v["review"]["module"] for v in versions], ["m01","NONE"])
        self.assertEqual({key for key,path in self.contact.call_args.args[0]},
                         {f"{kind} {view}" for kind in ("old","new")
                          for view in ("top","front","right","iso")})

    def _reviewable(self):
        self.start()
        self.replies=[BRIEF,piece(0,2),piece(9,4),SETS,dict(REVIEW,module="NONE")]
        for stage in ("briefing","fabricate","fabricate","integrate","integrate","assess","lesson","store","store"):
            self.run_step(stage)
        self.assertEqual(self.current(self.n)["state"],"paused")
        self.assertTrue(workshop.verify_review(self.cfg,self.data))

    def test_full_rework_replaces_every_current_module_before_build(self):
        from streamxr.roy import workshop_decision
        self._reviewable()
        self.addCleanup(plan._active.reset,plan._active.set(None))
        receipt = self.data["workshop"]["pilot_wait"]
        old = self.data["workshop"]["draft"]["builds"][0]
        self.assertEqual(workshop_decision.decide(self.db,self.n,"local",ITEM["id"],receipt,"redesign",FIX),
                         "fabricate")
        self.replies=[piece(0,3),piece(9,2),dict(REVIEW,module="NONE")]
        for stage in ("fabricate","integrate"):
            self.run_step(stage)
            self.assertEqual(self.builder.call_count,1)
            packet = self.mcp.call_args.args[0]["data"]
            self.assertEqual((packet["previous"],packet["change"]),("",FIX))
        for stage in ("assess","lesson","store","store"):
            self.run_step(stage)
        d = self.data["workshop"]["draft"]
        self.assertNotIn("redesign",d)
        self.assertEqual(old,d["builds"][0])
        self.assertTrue(all(h!=d["builds"][-1]["hashes"][k] for k,h in old["hashes"].items()))
        self.assertEqual(self.current(self.n)["state"],"paused")
        self.assertTrue(workshop.verify_review(self.cfg,self.data))

    def test_resume_rechecks_evidence_then_new_subject(self):
        self._reviewable()
        self.assertEqual(self.advance("store"),"pilot_review")
        self._mark_reviewed()
        self.assertEqual(self.advance("store"),"formulate")
        self.assertNotIn("part",self.data)
        self.assertNotIn("draft",self.data["workshop"])
        self.assertEqual(self.data["cursor"],1)
        self.assertEqual(atlas.current(self.data)["id"],"part_001")
        self.assertFalse(self.data["workshop"]["reports"][0]["verified_identity"])

    def _mark_reviewed(self):
        w=self.data["workshop"]
        receipt=w.pop("pilot_wait")
        w["accepted_receipt"]=receipt
        w["decisions"]={receipt:dict(subject=ITEM["id"],decision="accept",visual_study=True)}

    def test_final_study_only_finishes_after_last_reviewed_receipt(self):
        self._reviewable()
        self.data["catalog"] = self.data["catalog"][:1]
        self.assertEqual(self.advance("store"), "pilot_review")
        self._mark_reviewed()
        with self.db:
            self.db.execute("UPDATE roy_scene_jobs SET state_json=? WHERE goal=?",
                            (json.dumps(self.data),self.n))
            self.db.execute("UPDATE goals SET state='active' WHERE id=?",(self.n,))
        self.run_step("done")
        self.assertEqual(self.current(self.n)["state"],"done")
        w=self.data["workshop"]
        path=self.out/w["registry"]["name"]
        self.assertEqual(order.sha(path),w["registry"]["sha256"])
        register=json.loads(path.read_bytes())
        self.assertEqual(register["records"],[w["reports"][-1]])
        self.assertFalse(register["verified_identity"])
        self.assertEqual(self.current(1)["state"],"paused")

    def test_readback_tamper_cannot_release_queue(self):
        self._reviewable()
        self._mark_reviewed()
        run=self.out/self.data["workshop"]["reports"][0]["run"]
        (run/"readback.json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            self.advance("store")
        self.assertEqual(self.data["cursor"],0)

    def test_connection_keeps_completed_modules_and_retries_only_missing_step(self):
        self.start()
        self.replies=[BRIEF,piece(0,2)]
        for stage in ("briefing","fabricate","fabricate"):
            self.run_step(stage)
        snapshot=deepcopy(self.data["workshop"]["draft"])
        self.assertEqual(list(snapshot["code"]),["m01"])
        self.assertTrue((self.out/"Модули"/(snapshot["archive"]["m01"]+".py")).exists())
        request=None
        for hint,wait in (("connection",120),("session_only",600)):
            self.mcp.side_effect=plan.brain_mcp.CallError("provider",hint)
            self.run_step("fabricate")
            row=self.current(self.n)
            self.assertEqual(row["due"],int(self.runner.clock())+wait)
            self.assertEqual(row["state"],"active")
            self.assertEqual(snapshot,self.data["workshop"]["draft"])
            self.assertEqual(self.mcp.call_args.args[0]["data"]["current"],"m02")
            self.assertNotIn("correction",self.data)
            if request is not None:
                self.assertEqual(self.mcp.call_args.args[0],request)
            request=deepcopy(self.mcp.call_args.args[0])
        self.run_step("fabricate")
        self.assertEqual(self.current(self.n)["state"],"blocked")
        self.assertEqual(self.builder.call_count,0)
        order.recover(self.db,None,self.n,"local")
        self.replies=[piece(9,4)]
        self.mcp.side_effect=self.infer
        self.run_step("integrate")
        self.assertEqual(self.data["workshop"]["draft"]["code"]["m01"],snapshot["code"]["m01"])
        self.assertEqual(self.mcp.call_args.args[0]["data"]["current"],"m02")

    def test_cli_classification_does_not_leak_content(self):
        from streamxr.roy.codex_mcp import CliFailure
        for reason,expected in [("network error","connection"),("bad request","bad_request"),
                                ("overloaded","availability"),("unknown option","cli_error")]:
            exc=CliFailure(json.dumps({"error":"private "+reason}).encode())
            self.assertEqual(exc.hint,expected)
            self.assertNotIn("private",str(exc))
        self.assertEqual(CliFailure(b'{"message":"quota exhausted"}').category,"quota")

    def test_chat_cannot_create_workshop_via_regular_order(self):
        with self.assertRaises(PermissionError):
            order.assign(self.db, Mock(), dict(self.cfg, workshop={}))
        self.learn.assert_not_called()

    def test_only_one_configuration_may_contain_the_same_set(self):
        self.start()
        self.replies = [BRIEF,piece(1,2),piece(9,4)]
        for stage in ("briefing","fabricate","fabricate"):
            self.advance(stage)
        for sets in ("A|m01", "A|m01 m02 m03", "A|m01 m02\nB|m02 m01", "A|m01 m02 m02"):
            self.replies = [dict(SETS,sets=sets)]
            with self.subTest(sets=sets), self.assertRaises(ValueError):
                self.advance("integrate")
            self.assertNotIn("configurations", self.data["workshop"]["draft"])
        self.builder.assert_not_called()

    def test_a_shared_fix_rebuilds_every_affected_phase_and_only_compares_its_own_views(self):
        self.start()
        sets = dict(SETS, sets="Полная | m01 m02\nПромежуточная | m01")
        done = dict(REVIEW,module="NONE")
        self.replies = [BRIEF,piece(1,2),piece(9,4),sets,done,REVIEW,piece(1,3),done,done]
        for stage in ("briefing","fabricate","fabricate","integrate","integrate","assess",
                      "integrate","assess","fabricate","integrate","assess","integrate","assess","lesson"):
            self.run_step(stage)
        phases = self.data["workshop"]["draft"]["builds"]
        self.assertEqual([x["phase"] for x in phases], [0,1,1,0])
        self.assertEqual([set(x["hashes"]) for x in phases],
                         [{"m01","m02"},{"m01"},{"m01"},{"m01","m02"}])
        self.assertNotEqual(phases[0]["hashes"]["m01"], phases[3]["hashes"]["m01"])
        self.assertEqual(phases[0]["hashes"]["m02"], phases[3]["hashes"]["m02"])
        old_views = [{path.parent.name for key,path in call.args[0] if key.startswith("old ")}
                     for call in self.contact.call_args_list if call.args[0][0][0].startswith("new ")]
        self.assertEqual(old_views,[set(),set(),{phases[1]["run"]},{phases[0]["run"]}])

    def test_changed_render_is_not_submitted_as_review_evidence(self):
        self.start()
        self.replies = [BRIEF,piece(1,2),piece(9,4),SETS]
        for stage in ("briefing","fabricate","fabricate","integrate","integrate","assess"):
            self.run_step(stage)
        run = self.data["workshop"]["draft"]["builds"][0]["run"]
        (self.out/run/"front.png").write_bytes(b"other")
        self.mcp.reset_mock()
        with self.assertRaises(ValueError):
            self.advance("assess")
        self.mcp.assert_not_called()

    def test_changed_object_or_classification_blocks_next_step(self):
        self.start()
        self.replies = [BRIEF]
        self.advance("briefing")
        self.mcp.reset_mock()
        self.data["cursor"] = 1
        with self.assertRaises(ValueError):
            self.advance("fabricate")
        self.data["cursor"] = 0
        self.data["part"]["visual"]["classification"]["P1"]["kind"] = "unrelated"
        with self.assertRaises(ValueError):
            self.advance("fabricate")
        self.mcp.assert_not_called()
        self.builder.assert_not_called()

    def test_hash_and_description_are_bound_even_with_stable_identifiers(self):
        self.start()
        self.replies = [BRIEF]
        self.advance("briefing")
        original = json.dumps(self.data)
        self.mcp.reset_mock()
        for field in ("photo_hash","label","observations"):
            self.data = json.loads(original)
            if field == "photo_hash":
                self.data["part"]["photos"][0]["sha256"] = "9"*64
            elif field == "label":
                self.data["catalog"][0]["label"] = "Подмена"
            else:
                self.data["part"]["visual"]["map"] = "Изменённая версия"
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.advance("fabricate")
        self.builder.assert_not_called()
        self.mcp.assert_not_called()

    def test_learn_only_replayed_diagnostics_after_checked_readback(self):
        self.start()
        bad = dict(piece(0,2), code="def layout():\n    box(")
        self.replies = [BRIEF,bad,piece(1,2),piece(9,4),SETS,dict(REVIEW,module="NONE")]
        for stage in ("briefing","fabricate","fabricate","fabricate","integrate","integrate",
                      "assess","lesson"):
            self.run_step(stage)
            self.assertNotIn("verified_lessons", self.data["workshop"])
        self.run_step("store")
        w = self.data["workshop"]
        self.assertEqual([x["signal"] for x in w["verified_lessons"]], ["syntax"])
        self.assertEqual(len(w["lessons"]), len(MEMORY["lessons"])+1)
        self.assertNotIn("PRIVATE", str(w["lessons"]))
        self.assertNotIn(bad["code"], str(w["lessons"]))

    def test_stop_during_mcp_discards_the_response(self):
        self.start()
        self.run_step("briefing")
        def cancel(args):
            dispatch.fence(self.db,self.n)
            return dict(BRIEF,sheet_codes=SHEET.mark)
        self.mcp.side_effect = cancel
        self.run_step("briefing")
        self.assertNotIn("draft", self.data["workshop"])
        self.builder.assert_not_called()


if __name__ == "__main__":
    unittest.main()
