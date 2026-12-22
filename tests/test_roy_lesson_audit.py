import json
from unittest import TestCase
from tests import test_roy_workshop_decision as fx
from streamxr.roy import brain, brain_service, lesson_audit, workshop_feedback


class Audit(TestCase):
    def setUp(self):
        case = fx.Decision()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.db = case.db
        w = self.w = case.data["workshop"]
        proof = {key:letter*64 for key,letter in zip(("scope","before","after","blend","inputs","mesh"),"abcdef")}
        w["verified_lessons"] = [dict(proof,signal=s) for s in ("axis","path")]
        w["lessons"] = [workshop_feedback._LESSONS[s] for s in ("axis","path")]
        with self.db:
            self.db.execute("UPDATE roy_scene_jobs SET state_json=? WHERE goal=2", (json.dumps(case.data),))
        self.job = self.db.execute("SELECT * FROM roy_scene_jobs WHERE goal=2").fetchone()

    def details(self):
        return lesson_audit.details(self.db,{"id":2},self.job, True)

    def toggle(self, **args):
        defaults=dict(action="workshop_lesson",project="local",goal=2,scope=self.details()[0]["scope"],
                      confirm=True,enabled=False,version=0)
        return brain_service.request(self.db,{**defaults,**args})

    def test_scoped_reversible_no_public_outbox(self):
        self.assertNotEqual(self.details()[0]["scope"],self.details()[1]["scope"])
        prev = self.job["state_json"]
        self.assertTrue(self.toggle()["ok"])
        self.assertEqual(lesson_audit.advice(self.db,self.w,2,self.job["binding"]), self.w["lessons"][1:])
        self.assertEqual(lesson_audit.advice(self.db,self.w,1,self.job["binding"]), self.w["lessons"])
        with self.assertRaises(brain.Unavailable): self.toggle()
        self.toggle(enabled=True,version=self.details()[0]["version"])
        self.assertEqual([x["enabled"] for x in self.details()[0]["changes"]],[True,False])
        self.assertEqual(lesson_audit.advice(self.db,self.w,2,self.job["binding"]), self.w["lessons"])
        self.assertEqual(self.db.execute("SELECT state_json FROM roy_scene_jobs WHERE goal=2").fetchone()[0],prev)
        self.assertEqual(self.db.execute("SELECT count(*) FROM outbox").fetchone()[0],0)

    def test_owner_only_no_invalid_proof(self):
        for args in ({"scope":"0"*64},{"confirm":1},{"project":"other"},{"enabled":0},{"goal":True}):
            with self.assertRaises(brain.Unavailable): self.toggle(**args)
        with self.db:
            self.db.execute("""UPDATE meta SET v='{"local":"read"}' WHERE k='rights'""")
        with self.assertRaises(brain.Unavailable): self.toggle()
        self.assertEqual(self.details()[0]["version"],0)
