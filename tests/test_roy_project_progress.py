"""The local desktop journal must never create work or infer progress from chat text."""
import json
import sqlite3
import unittest

from streamxr.roy import brain, brain_service, goals, scene_order, scene_team


class ProjectProgress(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT)")
        self.db.executemany("INSERT INTO meta VALUES(?,?)",
                            [("owner","42"),("rights",'{"a":"submit","b":"read"}')])
        self.db.execute("CREATE TABLE outbox(id INTEGER PRIMARY KEY,body TEXT,owner INTEGER)")
        goals.install(self.db)
        self.add(9)
        self.db.commit()

    def add(self,n,owner=42,project="a"):
        self.db.execute("""INSERT INTO goals(id,owner,project,title,body,created)
            VALUES(?,?,?,'private_title','private_body',500)""",(n,owner,project))
        goals.log(self.db,n,"accepted")

    def snapshot(self,project="a"):
        return brain_service.request(self.db,dict(action="progress",project=project))

    def scene(self):
        scene_order.install(self.db)
        cfg = json.dumps(dict(project="a",public_qwen_xhigh=True,root="private_path"))
        row = dict(id=9,owner=42,project="a",body="private_body",title="private_title")
        state = dict(team=dict(version=scene_team.VERSION),
                     catalog=[dict(id="o",label="Тестовый объект"),dict(id="b",label="Запасной")],
                     cursor=0,part=dict(studio=dict(object="o",next="support",modules=dict(form={}))),
                     finished=[dict(id="b",method="old",decision="review"),
                               dict(id="o",method=scene_team.VERSION,decision="return",
                                    rejected="shape",issues=["structure","geometry"])])
        self.db.execute("""INSERT INTO roy_scene_jobs VALUES(9,?,?,'private_id',1700,'fabricate',?)""",
                        (cfg,scene_order.binding(row,cfg),json.dumps(state)))
        self.db.execute("""INSERT INTO goal_log VALUES(9,800,0,'scene.fabricate.start','private_id','private_value')""")
        self.db.commit()

    def test_owner_scene_readout_uses_same_metric_names_and_scope(self):
        from types import SimpleNamespace
        self.scene()
        self.db.row_factory=sqlite3.Row
        sent=[]
        roy=SimpleNamespace(db=self.db,owner=42,rights=lambda:{"a":"submit"},
                            queue=lambda message,*args:sent.append(message),_incoming=(42,42))
        live=self.snapshot()["goals"][0]
        self.assertEqual(live["responsibility"],"engineer")
        self.assertEqual(set(live["definitions"]),{"catalog","studies","review","returned"})
        goals.command(roy,"/goals","9")
        self.assertIn("По текущей методике 1 из 2 · на проверку 0 · на доработку 1",sent[-1])
        roy._incoming=(42,-700)
        goals.command(roy,"/goals","9")
        self.assertNotIn("По текущей методике",sent[-1])

    def test_scoped_read_only_snapshot(self):
        self.add(10,owner=55)
        self.add(11,project="b")
        self.db.commit()
        self.db.execute("PRAGMA query_only=ON")
        count = self.db.total_changes
        self.assertEqual([r["id"] for r in self.snapshot()["goals"]],[9])
        self.assertEqual([r["id"] for r in self.snapshot("b")["goals"]],[11])
        self.assertEqual(self.db.total_changes,count)
        self.assertFalse(self.db.in_transaction)
        self.assertIsNone(self.db.row_factory)

    def test_no_access_by_default_or_after_revocation(self):
        with self.assertRaises(brain.Unavailable):
            self.snapshot("c")
        self.db.execute("DELETE FROM meta WHERE k='rights'")
        with self.assertRaises(brain.Unavailable):
            self.snapshot()
        self.assertTrue(self.db.in_transaction)
        self.db.execute("DELETE FROM meta WHERE k='owner'")
        with self.assertRaises(ValueError):
            self.snapshot()

    def test_bad_envelope(self):
        for bad in [None,"","a ","a/b",True,["a"],"*"]:
            with self.assertRaises(ValueError):
                self.snapshot(bad)
        with self.assertRaises(ValueError):
            brain_service.request(self.db,dict(action="progress",project="a",owner=42))

    def test_team_scope_pinned_profile_and_real_lease(self):
        self.scene()
        self.db.execute("PRAGMA query_only=ON")
        reply = self.snapshot()
        goal = reply["goals"][0]
        self.assertEqual(goal["object"],"Тестовый объект")
        self.assertEqual((goal["catalog"],goal["studies"],goal["review"],goal["returned"]),(2,1,0,1))
        self.assertEqual((goal["modules"],goal["modulesTotal"]),(1,len(scene_team.SLOTS)))
        self.assertEqual(goal["module"],scene_team.SLOTS["support"])
        self.assertEqual(goal["returnReasons"],["стыки и конструкции","геометрия"])
        self.assertEqual((goal["provider"],goal["model"],goal["effort"]),("qwen","qwen4-max","xhigh"))
        self.assertEqual((goal["started"],goal["lease"]),(800,1700))
        self.assertGreater(reply["now"],goal["lease"])  # Do not extend an expired lease.
        self.assertNotIn("private_",json.dumps(reply))

    def test_checkpoint_not_active_and_no_error_leak(self):
        self.scene()
        goals.log(self.db,9,"scene.fabricate.error",job="private_id",detail="MCP schema · rows")
        goal = self.snapshot()["goals"][0]
        self.assertEqual((goal["started"],goal["lease"]),(0,0))
        self.assertEqual(goal["events"][0]["detail"],"MCP schema · rows")
        goals.log(self.db,9,"scene.fabricate.error",job="private_id",detail="MCP schema · token=private_token")
        self.assertNotIn("private_",json.dumps(self.snapshot()))

    def test_paused_and_bad_binding(self):
        self.scene()
        self.db.execute("UPDATE goals SET state='paused'")
        goal = self.snapshot()["goals"][0]
        self.assertEqual((goal["stage"],goal["started"],goal["lease"]),("paused",0,0))
        self.db.execute("UPDATE roy_scene_jobs SET binding='changed'")
        with self.assertRaises(brain.Unavailable):
            self.snapshot()

    def test_non_scene_steps_and_project_specific_leases(self):
        self.db.execute("UPDATE goals SET phase='steps'")
        self.db.execute("""INSERT INTO steps(goal,seq,role,task,criterion,kind,state,sent,attempts)
                         VALUES(9,1,'r','private_task','private_c','answer','sending',123,1)""")
        self.db.execute("""INSERT INTO roy_operations(operation_id,idempotency_key,project,goal,seq,
            attempt,phase,lease_until) VALUES('private_op','private_key','b',9,1,1,'preparing',456)""")
        self.assertEqual(self.snapshot()["goals"][0]["started"],0)
        self.db.execute("UPDATE roy_operations SET project='a'")
        goal = self.snapshot()["goals"][0]
        self.assertEqual((goal["started"],goal["lease"]),(123,456))
        self.assertNotIn("private_",json.dumps(goal))

    def test_limits_and_order(self):
        for n in range(10,18):
            self.add(n)
        self.db.execute("UPDATE goals SET state='done' WHERE id>9")
        for _ in range(15):
            goals.log(self.db,9,"research.reference",detail="private_url")
        reply = self.snapshot()
        self.assertEqual([r["id"] for r in reply["goals"]],[9,17,16,15,14])
        ids = [e["id"] for e in reply["goals"][0]["events"]]
        self.assertEqual(len(ids),12)
        self.assertEqual(ids,sorted(ids,reverse=True))
        self.assertNotIn("private_",json.dumps(reply))
