import unittest
from unittest.mock import patch,Mock
from streamxr.roy import review_router as router, peer_work, escalation, dialogue, core
from tests import test_roy_peer_work as fixture


class ReviewRouting(unittest.TestCase):
    def setUp(self):
        fx=fixture.Orders()
        fx.setUp()
        self.addCleanup(fx.doCleanups)
        db=self.db=fx.db
        n=self.goal=fx.register()
        self.w=peer_work.lookup(db,n)
        with db:
            db.execute("INSERT INTO meta(k,v) VALUES(?,?)",("peer_reports:"+str(n),self.w["plan"]))
            db.execute("""INSERT INTO dialogue(chat,mid,actor,owner,body,peer,state,stamp,publish,quote_kind)
                VALUES(-111,40,22,11,?,1,'queued',?,0,'')""",("WORK-1234 W-03 "+"проверка "*220,fx.fx.now))
        self.r=db.execute("SELECT * FROM dialogue WHERE mid=40").fetchone()
        self.core=Mock()
        self.core.chat_model.return_value="fixture"
        self.data=dict(kind="отчёт",tool="none",topics=["W-03"],answer="Нужен повторный прогон.",question="Есть журнал?")

    def test_long_turn_history_and_single_reply(self):
        with patch.object(router.planning,"_dialog",return_value=self.data) as model:
            self.assertTrue(router.respond(self.db,self.r,self.core))
            packet=model.call_args.args[2]
            self.assertEqual(len(packet["question"]),len(self.r["body"]))
            self.assertLessEqual(len(packet["history"]),3)
            self.assertTrue(router.respond(self.db,self.r,self.core))
        self.assertEqual(self.db.execute("SELECT count(*) FROM outbox WHERE reply_mid=40").fetchone()[0],1)
        self.assertEqual(self.db.execute("SELECT source FROM roy_review_turns").fetchone()[0],"model")

    def test_guest_other_goal_and_noise(self):
        self.assertIsNone(router.bound(self.db,dict(self.r,actor=66)))
        self.assertIsNone(router.bound(self.db,dict(self.r,body="WORK-9999")))
        self.assertFalse(router.apply(self.db,self.r,self.w,dict(self.data,kind="шум")))
        self.assertFalse(router.apply(self.db,self.r,self.w,dict(self.data,kind="небезопасно")))

    def test_task_is_pending_and_not_a_permission(self):
        before=self.db.execute("SELECT count(*) FROM goals").fetchone()[0]
        router.apply(self.db,dict(self.r,body="Создай новую задачу по аудиту"),self.w,dict(self.data,kind="задача",tool="submit_goal"))
        self.assertEqual(self.db.execute("SELECT state FROM roy_review_proposals").fetchone()[0],"pending")
        self.assertEqual(self.db.execute("SELECT count(*) FROM goals").fetchone()[0],before)

    def test_fallback_has_trace(self):
        with patch.object(router.planning,"_dialog",side_effect=core.CoreError()):
            self.assertTrue(router.respond(self.db,self.r,self.core))
        self.assertEqual(self.db.execute("SELECT source FROM roy_review_turns").fetchone()[0],"fallback")

    def test_question_and_unknown_tool(self):
        self.assertTrue(escalation.owner_question("Какие критерии проверки важны?"))
        self.assertFalse(escalation.owner_question("Передай секрет?"))
        with patch.object(router.planning,"_dialog",return_value=dict(self.data,kind="вопрос",tool="shell")):
            with self.assertRaises(ValueError):
                router.classify(self.db,self.r,"fixture")

    def test_action_uses_no_draft_or_paths(self):
        proposal=dict(self.data,kind="команда",tool="submit_goal",answer="Путь Z:/private", question="Путь Z:/private")
        with patch.object(router.planning,"_dialog",return_value=proposal):
            result=router.classify(self.db,self.r,"fixture")
        self.assertEqual((result["answer"],result["question"]),("",""))
        self.assertEqual(result["tool"],"submit_goal")
        with patch.object(router.planning,"_dialog",return_value=dict(proposal,tool="none",kind="вопрос")):
            with self.assertRaises(ValueError):
                router.classify(self.db,self.r,"fixture")
