import json
import unittest
from unittest.mock import patch

from streamxr.roy import peer_work as pw, escalation, rooms, governance
from tests import test_roy_escalation as fixture


class Orders(unittest.TestCase):
    def setUp(self):
        fx = self.fx = fixture.EscalationTests()
        fx.setUp()
        self.addCleanup(fx.doCleanups)
        self.enterContext(patch("streamxr.roy.peer_work.time.time",return_value=fx.now))
        db=self.db=fx.db
        rooms.install(db)
        db.execute("UPDATE roy_rooms SET mode='talk' WHERE chat=-111")
        for mid in (10,12):
            db.execute("""INSERT INTO dialogue(chat,mid,actor,owner,body,peer,state,stamp,publish,quote_kind)
               VALUES(-111,?,22,11,'WORK-1234',1,'done',?,0,'')""",(mid,fx.now))
        db.commit()
        self.plan=dict(schema="urn:streamxr:roy:execution:1",goal_key="WORK-1234",title="Review",
            ordered=True,coordinator="roy",reviewer="verifier",steps=[
            dict(seq=i,block=chr(64+i),kind="bad",work_type=t,assigned_to="architect" if i==1 else "coder",
                 reviewed_by="verifier",title="Step",criterion="check",criterion_sha256=pw.sha(b"check"),
                 depends_on=[i-1] if i>1 else []) for i,t in enumerate(["planning","code","test"],1)])

    def register(self):
        raw=json.dumps(self.plan).encode()
        return pw.register(self.db,"hidden",raw,pw.sha(raw),12,10,"b"*64)

    def test_duplicates_and_assignments(self):
        n=self.register()
        self.assertEqual(self.register(),n)
        row=self.db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
        steps=governance.schedule(self.db,row)
        self.assertEqual([x["work_type"] for x in steps],["architecture","code","code"])
        self.assertEqual([x["depends_on"] for x in steps],[[],[1],[2]])
        self.assertEqual(len(self.fx.queued()),1)

    def test_delivery_binding(self):
        self.register()
        row,=self.fx.queued()
        self.assertTrue(escalation.deliverable(self.fx.bot,row))
        self.db.execute("UPDATE outbox SET body='@changed' WHERE id=?",(row["id"],))
        self.assertFalse(escalation.deliverable(self.fx.bot,self.fx.queued()[0]))

    def test_body_and_dependency_integrity(self):
        for key,value in (("criterion","different"),("depends_on",[]),("reviewed_by","coder")):
            with self.subTest(key=key):
                r=self.plan["steps"][1]
                before=r[key]
                r[key]=value
                with self.assertRaises(ValueError):
                    self.register()
                r[key]=before
        self.assertFalse(self.fx.queued())

    def test_activity_expires_and_wait_is_separate(self):
        from streamxr.roy import peer_checks,activity,project_progress
        n=self.register()
        with self.db:
            peer_checks.install(self.db)
            self.db.execute("UPDATE goals SET state='paused' WHERE id=?",(n,))
            self.db.execute("INSERT INTO roy_peer_reports VALUES(?,1,'job',?,NULL,NULL)",(n,self.fx.now))
            self.db.execute("INSERT INTO roy_parallel_checks VALUES(?,5,13,0,'running','W-02',?,?,?)",
                            (n,self.fx.now,self.fx.now,''))
        pulse=activity.snapshot(self.db)
        self.assertEqual(pulse['work']['state'],'running')
        self.assertEqual(project_progress.snapshot(self.db,"hidden")['goals'][0]['state'],'active')
        with self.db:
            self.db.execute("UPDATE roy_parallel_checks SET heartbeat=0 WHERE goal=?",(n,))
        self.assertEqual(activity.snapshot(self.db)['work']['state'],'blocked')
        with self.db:
            self.db.execute("UPDATE roy_parallel_checks SET state='checked',proof=? WHERE goal=?",
                            (json.dumps({"W-02":{"ok":True},"W-03":{"ok":False}}),n))
        self.assertIn("1/2",activity.snapshot(self.db)['work']['label'])
