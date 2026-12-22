import unittest
from unittest.mock import patch
from tests import test_roy_peer_work as fixture
from streamxr.roy import brain_service, brain, core, goal_profile, peer_checks


class Timeline(unittest.TestCase):
    def setUp(self):
        fx=fixture.Orders()
        fx.setUp()
        self.addCleanup(fx.doCleanups)
        db=self.db=fx.db
        self.n=fx.register()
        goal_profile.install(db)
        peer_checks.install(db)
        db.execute("UPDATE goals SET state='paused' WHERE id=?",(self.n,))
        db.commit()
        self.req=dict(action="project_stream", project="hidden", session="hidden:dev:test",channel="Qwen Code",model="test")
        self.enterContext(patch.object(core,"_heartbeat",return_value=dict(projectId="hidden",session="hidden:dev:test",
            view="workspace",selectedChat=dict(client="Qwen Code",model="test"))))
        self.enterContext(patch.object(brain,"catalog",return_value={"qwen":{"available":True,"models":["test"],"efforts":["high"],"efforts_by_model":{"test":["high"]}}}))

    def test_scoped(self):
        global_state=brain.snapshot(self.db)
        data=brain_service.request(self.db,self.req)
        self.assertTrue(data["rows"])
        self.assertTrue(any(r["author"]=="peer" for r in data["rows"]))
        self.assertEqual(brain_service.request(self.db,dict(action="status",projectScope=self.n))["state"]["provider"],"qwen")
        self.assertEqual(brain.snapshot(self.db),global_state)
        with self.assertRaises(ValueError):
            brain_service.request(self.db,dict(action="status",projectScope=self.n+1))

    def test_other_session(self):
        with self.assertRaises(brain.Unavailable):
            brain_service.request(self.db,dict(self.req,session="hidden:other"))

    def test_owner_feedback_and_isolation(self):
        db=self.db
        stamp=db.execute("SELECT stamp FROM dialogue WHERE mid=12").fetchone()[0]
        with db:
            db.execute("INSERT INTO roy_peer_reports VALUES(?,1,'job',?,NULL,NULL)",(self.n,stamp))
        self.assertNotIn("ответил",brain_service.request(db,self.req)["work"]["label"])
        with db:
            for mid,actor,text in [(13,11,"Рой, как дела?"),(14,22,"WORK-1234 замечание"),(15,77,"private"),(16,22,"WORK-9999 чужое")]:
                db.execute("""INSERT INTO dialogue(chat,mid,actor,owner,body,peer,state,stamp,publish,quote_kind)
                    VALUES(-111,?,?,11,?,?,'done',?,0,'')""",(mid,actor,text,int(actor==22),stamp))
        view=brain_service.request(db,self.req)
        self.assertIn("№14",view["work"]["label"])
        self.assertTrue(any(x["author"]=="owner" for x in view["rows"]))
        self.assertFalse(any(x["text"] in ("private","WORK-9999 чужое") for x in view["rows"]))
        self.assertIsNone(db.execute("SELECT verdict FROM roy_peer_reports").fetchone()[0])

    def test_desktop_roy(self):
        route=dict(project="hidden",session="hidden:dev:test",client="Qwen Code",model="test")
        previous=brain.snapshot(self.db)
        brain_service.request(self.db,self.req)
        status=brain_service.request(self.db,dict(action="status",desktopRoute=route))
        self.assertEqual(status["state"]["model"],"test")
        self.assertEqual(status["context"]["goal"],self.n)
        self.assertEqual(status["context"]["Нолик"],[10,12])
        self.assertNotIn("WORK-1234",str(status["context"]))
        with patch("streamxr.roy.brain_mcp.call",return_value={"reply":"ok"}) as model:
            out=brain_service.request(self.db,dict(action="infer",desktopRoute=route,revision=status["state"]["revision"],
                messages=[dict(role="system",content="test"),dict(role="user",content="test")],
                format={"type":"object"},budget=256))
            self.assertEqual(out["model"],"test")
            self.assertEqual(model.call_args.args[0]["provider"],"qwen")
        self.assertEqual(brain.snapshot(self.db),previous)
        for override in (dict(session="hidden:other"),dict(model="other"),dict(project="other")):
            with self.assertRaises(brain.Unavailable):
                brain_service.request(self.db,dict(action="status",desktopRoute={**route,**override}))

    def test_check_without_model_or_updates(self):
        before=self.db.total_changes
        with patch("streamxr.roy.control._receiver_sync",(11,1234)),patch.object(brain,"catalog",side_effect=AssertionError):
            data=brain_service.request(self.db,dict(self.req,inspect=True))
            self.assertEqual(data["latest"]["mid"],12)
            self.assertEqual(data["polled"],1234)
            self.assertEqual(data["rows"],[])
            self.assertEqual(self.db.total_changes,before)
            with self.assertRaises(brain.Unavailable):
                brain_service.request(self.db,dict(self.req,inspect=True,session="hidden:other"))

    def test_scoped_lessons_preserve_return_and_proof(self):
        from streamxr.roy import peer_lessons,peer_work
        w=peer_work.lookup(self.db,self.n)
        with self.db:
            peer_lessons.capture(self.db,w,31,"WORK-9999 W-03")
            self.assertEqual(peer_lessons.read(self.db,w),[])
            for _ in range(2):
                peer_lessons.capture(self.db,w,32,"WORK-1234 Блок A на возврате W-03")
            peer_lessons.record(self.db,w,"W-03",b'{"ok":true}')
            rows=peer_lessons.read(self.db,w)
            self.assertEqual(len(rows),2)
            self.assertTrue(next(x["localProof"] for x in rows if x["code"]=="W-03"))
            self.assertFalse(next(x["localProof"] for x in rows if x["code"]=="A"))
            self.assertEqual(peer_lessons.read(self.db,dict(w,plan="elsewhere")),[])
