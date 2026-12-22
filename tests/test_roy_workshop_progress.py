"""Показатели мастерской на синтетических контрольных точках."""
import json
import sqlite3
import unittest

from streamxr.roy import goals, project_progress, scene_order


SUBJECT = "part_017"
RECEIPT = "e"*64


def report(subject=SUBJECT, receipt=RECEIPT, problem="Требуется проверка сходства", **extra):
    return dict(dict(id=subject,sha256="b"*64,receipt_sha256=receipt,
                     problem=problem,needs_review=True),**extra)


class WorkshopProgress(unittest.TestCase):
    def setUp(self):
        self.db = db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT)")
        db.execute("CREATE TABLE outbox(id INTEGER PRIMARY KEY,body TEXT,owner INTEGER)")
        db.executemany("INSERT INTO meta VALUES(?,?)",[("owner","42"),("rights",'{"a":"read"}')])
        goals.install(db)
        scene_order.install(db)
        goal = dict(id=9,owner=42,project="a",title="private_title",body="private_body")
        db.execute("INSERT INTO goals(id,owner,project,title,body,created) VALUES(9,42,'a','private_title','private_body',0)")
        raw = json.dumps(dict(project="a",public_qwen_xhigh=True,workshop=dict(version="workshop-v1")))
        db.execute("INSERT INTO roy_scene_jobs(goal,config,binding,stage,state_json) VALUES(9,?,?,'fabricate','{}')",
                   (raw,scene_order.binding(goal,raw)))
        jobs = {f"m0{i}":dict(task="Боковая панель") for i in range(1,8)}
        self.d = dict(id=SUBJECT,jobs=jobs,code={k:dict(hash="c"*64,code="private_code") for k in jobs},
                      attempts=[],builds=[],revisions=0)
        self.w = dict(reports=[],draft=self.d)
        self.data = dict(catalog=[dict(id=SUBJECT,label="Тестовый объект"),dict(id="part_018",label="Другой")],
                         cursor=0,workshop=self.w)

    def build(self, digest, module="", phase=0):
        hashes = {k:v["hash"] for k,v in self.d["code"].items()}
        b = dict(phase=phase,sha256=digest*64,hashes=hashes,
                 geometry=dict(blend=digest*64,inputs="d"*64,modules={k:{} for k in hashes}),
                 views={k:"a"*64 for k in ("top","front","right","iso")})
        if module:
            b["review"] = dict(module=module,change="private_review")
        self.d["builds"].append(b)
        return b

    def read(self, counts, stage="fabricate", state="active"):
        with self.db:
            self.db.execute("UPDATE goals SET state=?",(state,))
            self.db.execute("UPDATE roy_scene_jobs SET stage=?,state_json=?",(stage,json.dumps(self.data)))
        before = self.db.total_changes
        goal = project_progress.snapshot(self.db,"a")["goals"][0]
        self.assertEqual(self.db.total_changes,before)
        self.assertNotIn("private_",json.dumps(goal))
        self.assertEqual(tuple(goal[k] for k in ("studies","returned","review")),counts)
        return goal

    def test_pulse_uses_real_calls_and_live_project_permissions(self):
        from streamxr.roy import activity, brain_service
        from unittest.mock import patch
        self.w["verified_lessons"] = [
            dict(signal="syntax",before="a"*64,after="b"*64,mesh="c"*64,blend="d"*64,inputs="e"*64,scope="f"*64),
            dict(signal="syntax",before="invalid"),dict(signal="unknown")]
        self.read((0,0,0))
        def pulse():
            return brain_service.request(self.db,{"action":"pulse"})
        with patch.object(activity,"_last",None), patch.object(activity,"_inflight",{}):
            self.assertEqual(pulse()["active"],[])
            self.assertIsNone(pulse()["last"])
            self.assertEqual(pulse()["lessons"],1)
            self.assertEqual(pulse()["latest"]["id"],9)
            with activity.track("qwen","model","high"):
                with self.assertRaises(RuntimeError):
                    with activity.track("local","local",""):
                        self.assertEqual(len(pulse()["active"]),2)
                        raise RuntimeError("private_failure")
                self.assertFalse(pulse()["last"]["ok"])
                self.assertEqual(pulse()["active"][0]["effort"],"high")
            self.assertTrue(pulse()["last"]["ok"])
            self.assertNotIn("private_",str(pulse()))
            with self.db:
                self.db.execute("UPDATE meta SET v='{}' WHERE k='rights'")
            res = pulse()
            self.assertIsNone(res["latest"])
            self.assertFalse(res["active"])
            self.assertEqual(res["lessons"],0)

    def test_history_matches_preview_and_only_uses_commit_stamp_from_that_goal(self):
        for i,k in enumerate(("a","b")):
            b = self.build(k,"m03")
            b["run"] = "run-"+k*32
            for key,meta in b["geometry"]["modules"].items():
                meta["geometry_sha256"] = (k if key=="m03" else "c")*64
        self.db.executemany("INSERT INTO goal_log VALUES(?,?,0,?,?,?)",[
            (9,112,"scene.integrate.start","b"*32,"private_detail"),
            (3,113,"scene.integrate.ok","a"*32,"assess"),
            (9,114,"scene.integrate.ok","b"*32,"assess"),
            (9,114,"scene.assess.start","c"*32,"private_model"),
            (9,127,"scene.assess.ok","c"*32,"fabricate")])
        self.d["attempts"] = [dict(module="m02",problem="private_secret",rejected="private_code",sha="f"*64)]
        g = self.read((1,1,0),"assess")
        self.assertEqual((g["buildCount"],g["failedAttempts"],g["accepted"]),(2,1,0))
        self.assertEqual(g["catalogItems"],[dict(name="Тестовый объект",status="На доработке"),
                                            dict(name="Другой",status="Без оценки")])
        self.assertEqual(g["modulesInfo"][0],dict(id="m01",name="Боковые панели"))
        self.assertEqual([(h["version"],h["revision"]) for h in g["history"]],
                         [(p["version"],p["revision"]) for p in g["previews"]])
        last, first = g["history"]
        self.assertEqual((last["stamp"],first["stamp"]),(114,0))
        self.assertEqual((last["hash"],last["file"],last["module"]),("b"*64,"result.blend","m03"))
        self.assertEqual(last["verdict"],"На доработке")
        self.assertIn("Изменены m03",last["observation"])
        self.assertEqual(g["events"][0]["status"],"return")
        self.assertEqual(last["logRow"],g["events"][2]["id"])
        self.assertIn("Сборка №2",g["events"][2]["label"])
        self.assertEqual(g["failures"],[dict(module="m02",observation="Код не прошёл проверку",hash="")])
        from streamxr.roy import preview
        preview.archive(self.w,self.d)
        self.w.pop("draft")
        g = self.read((1,0,0),"briefing")
        self.assertEqual(g["buildCount"],2)
        self.assertEqual([r["revision"] for r in g["history"]],[last["revision"],first["revision"]])

    def test_headings_are_closed_vocabulary_and_snapshot_fits_service(self):
        self.d["jobs"]["m01"]["task"] = "private_prompt Заменить колонну и каркас. Крышу не трогать"
        self.d["jobs"]["m02"]["task"] = "private_prompt"
        for i in range(34):
            self.build("a","m03")["run"] = f"run-{i:032x}"
        g = self.read((1,1,0))
        self.assertEqual(g["modulesInfo"][:2],[dict(id="m01",name="Колонны и каркасы"),dict(id="m02",name="m02")])
        self.assertEqual(g["omitted"],dict(history=2,previews=2))
        from copy import deepcopy
        from streamxr.roy import brain_service
        g["catalogItems"] = [dict(name="Видимое название объекта",status="На доработке") for _ in range(90)]
        reply = project_progress._fit(dict(goals=[deepcopy(g) for _ in range(5)]))
        self.assertLessEqual(len(json.dumps(reply,ensure_ascii=False).encode()),brain_service._LIMIT)
        self.assertEqual(reply["goals"][0],g)
        for old in reply["goals"][1:]:
            self.assertEqual(old["omitted"]["catalogItems"]+len(old["catalogItems"]),90)
            self.assertEqual(old["omitted"]["history"]+len(old["history"]),34)
            self.assertEqual(len(old["previews"]),len(old["history"]))

    def test_decision_requires_submit_paused_unclaimed_latest_receipt(self):
        self.w.update(reports=[report(incomplete=True,problem="Код требует проверки после четырёх попыток")],
                      pilot_wait=RECEIPT)
        self.d.update(next="m01",diagnostic="неизвестный материал")
        def paused():
            return self.read((1,1,0),"store","paused")
        self.assertNotIn("decision",paused())
        self.db.execute("""UPDATE meta SET v='{"a":"submit"}' WHERE k='rights'""")
        g = paused()
        self.assertEqual(g["decision"],dict(subject=SUBJECT,receipt=RECEIPT,choices=["m01","research"]))
        self.assertIn("Код требует проверки после четырёх попыток",g["returnReasons"])
        self.assertNotIn("decision",self.read((1,1,0),"store","active"))
        self.db.execute("UPDATE roy_scene_jobs SET lease=400,token='private_claim'")
        self.assertNotIn("decision",paused())
        self.db.execute("UPDATE roy_scene_jobs SET lease=0,token=NULL")
        self.w.update(pilot_wait="a"*64)
        self.assertNotIn("decision",paused())
        self.w.update(pilot_wait=RECEIPT,decisions={RECEIPT:dict(subject=SUBJECT,decision="research")})
        self.assertNotIn("decision",paused())

    def test_accepted_requires_receipt_and_committed_owner_vote(self):
        self.w.pop("draft")
        self.w.update(reports=[report()],accepted={SUBJECT:RECEIPT})
        self.assertEqual(self.read((1,0,1),"store","paused")["accepted"],0)
        self.w.update(decisions={RECEIPT:dict(subject=SUBJECT,decision="accept",visual_study=True)})
        self.assertEqual(self.read((1,0,0),"store","paused")["accepted"],1)
        self.w.pop("accepted")
        self.w.update(accepted_receipt=RECEIPT)
        self.assertEqual(self.read((1,0,0),"store","paused")["accepted"],0)

    def test_two_versions_one_return_even_before_report(self):
        self.build("a","m03")
        self.build("b","m04")
        self.d.update(next="m04",repair="private_repair",revisions=2)
        self.data["attempt"] = 1
        goals.log(self.db,9,"scene.fabricate.error",detail="MCP provider · stream interrupted")
        g = self.read((1,1,0))
        self.assertEqual((g["catalog"],g["modules"],g["modulesTotal"]),(2,7,7))
        self.assertEqual((g["returnedObject"],g["returnReasons"]),("Тестовый объект",["исправить m04"]))
        self.assertNotIn("Боковая панель",g["module"])  # Original free-form prompts are not event labels.
        for item in ("m04","Проверка кода 7/7","сборок 2","рецензий 2","доработок 2","ошибок шага 1"):
            self.assertIn(item,g["module"])
        self.assertEqual(g["events"][0]["detail"],"MCP provider · stream interrupted")

    def test_code_and_failed_attempts_do_not_prove_a_build(self):
        self.d["code"]["m07"]["hash"] = "broken"
        self.d["code"]["foreign"] = dict(hash="c"*64)
        self.d.update(next="m07",diagnostic="неизвестный материал. строка 1, private_details",
                      attempts=[dict(rejected="private_code")])
        g = self.read((0,1,0))
        self.assertEqual((g["modules"],g["modulesTotal"]),(6,7))
        self.assertIn("неизвестный материал",g["module"])
        self.assertIn("неудачных попыток 1",g["module"])
        self.d.pop("diagnostic")
        self.d.pop("next")
        self.build("b","m07")["geometry"]["blend"] = "a"*64
        self.read((0,0,0),"integrate")

    def test_last_review_per_phase_and_no_promotion_without_receipt(self):
        self.build("a","m02",phase=1)
        self.build("c","NONE")
        self.d["revisions"] = 1
        self.read((1,1,0),"integrate")
        b = self.build("d",phase=1)
        self.read((1,1,0),"assess")
        b["review"] = dict(module="NONE")
        self.read((1,0,0),"lesson")
        self.w["reports"] = [report(receipt="invalid")]
        self.read((1,0,0),"store","paused")
        self.w["reports"] = [report()]
        self.read((1,0,0),"store","paused")
        self.w["reports"] = [report(sha256="c"*64,phases=[dict(phase=0,sha256="c"*64),dict(phase=1,sha256="a"*64)])]
        self.read((1,0,0),"store","paused")
        self.w["reports"][0]["phases"][1]["sha256"] = "d"*64
        self.read((1,0,1),"store","paused")

    def test_owner_return_persists_until_a_new_matching_receipt(self):
        self.build("b","NONE")
        self.w["reports"] = [report()]
        self.w["decisions"] = {RECEIPT:dict(subject=SUBJECT,decision="m01")}
        self.read((1,1,0),"integrate")
        self.build("c","NONE")
        self.read((1,1,0),"lesson")
        self.w["reports"].append(report(receipt="d"*64,sha256="c"*64))
        self.w["pilot_wait"] = RECEIPT
        self.read((1,0,0),"store","paused")
        self.w["pilot_wait"] = "d"*64
        self.read((1,0,1),"store","paused")

    def test_latest_decision_bound_to_subject_and_receipt(self):
        self.w.pop("draft")
        self.w["reports"] = [report(receipt="a"*64,problem="Требуется доработка"),report()]
        self.w["decisions"] = {RECEIPT:dict(subject="part_018",decision="research")}
        self.read((1,0,1),"store","paused")
        vote = self.w["decisions"][RECEIPT]
        vote["subject"] = SUBJECT
        self.assertEqual(self.read((1,1,0),"formulate")["returnReasons"],["нужны новые материалы"])
        vote["decision"] = "m02"
        self.assertEqual(self.read((1,1,0))["returnReasons"],["исправить m02"])
        vote.update(decision="accept",visual_study=True)
        self.w["accepted_receipt"] = RECEIPT
        self.read((1,0,0),"store")
        self.w["accepted"] = {SUBJECT:self.w.pop("accepted_receipt")}
        self.data["cursor"] = 1
        self.w["reports"].append(report("part_018","c"*64))
        self.read((2,0,1),"store","paused")

    def test_reports_without_build_and_ambiguous_subjects(self):
        self.w.pop("draft")
        self.w["reports"] = [report(problem="Нет связанного изображения и публикации",sha256=None,incomplete=True),
                             report("outside","d"*64),report("part_018","a"*64)]
        self.data["catalog"].append(dict(id="part_018",label="Повтор"))
        g = self.read((0,1,0),"store","paused")
        self.assertEqual(g["catalog"],1)
        self.assertEqual(g["returnReasons"],["Нет связанного изображения и публикации"])
