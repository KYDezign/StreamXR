import unittest
from unittest.mock import patch
from tests import test_roy_escalation as fixture
from streamxr.roy import project_advice,brain,dialogue


class Advice(unittest.TestCase):
    def setUp(self):
        fx=self.fx=fixture.EscalationTests()
        fx.setUp()
        self.addCleanup(fx.doCleanups)
        self.db=fx.db
        self.enterContext(patch("streamxr.roy.core._snapshot",return_value={
            "projectId":"hidden","project":"StreamXR","session":"hidden:dev","ready":True}))
        self.enterContext(patch("streamxr.roy.project_advice.time.time",return_value=fx.now))
        self.base=dict(project="hidden",session="hidden:dev")
        self.req=dict(**self.base,action="project_advice",ticket="b"*32,issue="project_mcp")

    def test_isolation(self):
        for key in ["project","session","issue"]:
            with self.assertRaises((brain.Unavailable,ValueError)):
                project_advice.request(self.db,{**self.req,key:"other"})
        self.assertFalse(self.fx.queued())

    def test_no_promotion_without_receipt(self):
        fx=self.fx
        self.assertTrue(project_advice.request(self.db,self.req)["queued"])
        self.assertTrue(project_advice.request(self.db,self.req)["duplicate"])
        self.assertEqual(len(fx.queued()),1)
        fx.flush(77).assert_called_once()
        msg={"chat":{"id":-111},"from":{"id":22,"is_bot":True},"date":fx.now,
          "text":"Рой, проверь sx_read VERSION. Текст ответа не переносить.","message_id":88,
          "reply_to_message":{"message_id":77,"from":{"id":55,"is_bot":True}}}
        with self.db:
            dialogue.accept(fx.bot,msg,owner=False,private=False)
        self.assertEqual(self.db.execute("SELECT mid FROM roy_project_review").fetchone()[0],88)
        req=dict(**self.base,action="project_lessons")
        with patch("streamxr.roy.core._call",return_value="wrong"):
            self.assertFalse(project_advice.checked(self.db,req)["rules"])
        with patch("streamxr.roy.core._call",return_value=(project_advice_path()/"VERSION").read_text()):
            self.assertEqual(project_advice.checked(self.db,req)["rules"],[project_advice.RULES["project_mcp"][0]])


def project_advice_path():
    from pathlib import Path
    return Path(project_advice.__file__).resolve().parents[2]
