"""Regression cases for the independent review. No network or live Telegram profile."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from streamxr.roy import prompts, dialogue, peer_conversation, review_router
from tests import test_roy_governance as gov, test_roy_review_router as routing


class Evidence(unittest.TestCase):
    def fixture(self, cls):
        fx=cls()
        fx.setUp()
        self.addCleanup(fx.doCleanups)
        return fx

    def test_seven_modules_and_missing_instructions(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,LOCALAPPDATA=tmp):
            for name in prompts.MODULES:
                source=prompts._SOURCE.with_name(name+".py").read_text(encoding="utf-8-sig")
                self.assertIn(f'prompts.use("{name}")',source)
                self.assertNotIn(prompts.get(name),source)
                value=prompts.use(name)
                self.assertIn(prompts.get("regulation"),value)
                self.assertIn("Как научить СТРИМ",value)
            rows=[json.loads(line) for line in (Path(tmp)/"StreamXR/Roy/prompt-use.jsonl").read_text(encoding="utf8").splitlines()]
            self.assertEqual([r["prompt_id"] for r in rows],list(prompts.MODULES))
            for r in rows:
                self.assertEqual(r["prompt_sha256"],hashlib.sha256(prompts.get(r["prompt_id"]).encode()).hexdigest())
                self.assertEqual(r["skill_id"],"stream-evidence")
                self.assertEqual(r["source_path"],str(prompts._SOURCE))
            copy=Path(tmp)/"prompts.json"
            copy.write_bytes(prompts._SOURCE.read_bytes())
            with patch.object(prompts,"_SOURCE",copy):
                copy.rename(copy.with_suffix(".missing"))
                with self.assertRaisesRegex(FileNotFoundError,"prompts.json"):
                    prompts.use("attention")

    def test_2000_character_review_and_fallback(self):
        f=self.fixture(routing.ReviewRouting)
        r=dict(f.r,body="Какие замечания требуют действий? ".ljust(2000,"я"))
        with patch.object(review_router.planning,"_dialog",return_value=f.data) as call:
            review_router.classify(f.db,r,"fixture")
            self.assertEqual(len(call.call_args.args[2]["question"]),2000)
            self.assertIn(prompts.get("regulation"),call.call_args.args[1])
        with patch.object(review_router.planning,"_dialog",side_effect=ValueError):
            review_router.respond(f.db,f.r,f.core)
        self.assertEqual(f.db.execute("SELECT source FROM roy_review_turns").fetchone()[0],"fallback")

    def test_scope_and_repeat(self):
        f=self.fixture(routing.ReviewRouting)
        body="- N-01. Версия и архив\n- N-02. Реестр"
        self.assertIsNone(review_router.bound(f.db,dict(f.r,body=body,actor=-5)))
        w=review_router.bound(f.db,dict(f.r,body=body))
        self.assertEqual(review_router.register_items(f.db,w,40,body),["N-01","N-02"])
        self.assertEqual(review_router.register_items(f.db,w,41,body),[])
        self.assertEqual(f.db.execute("SELECT count(*) FROM roy_review_items").fetchone()[0],2)

    def test_answer_longer_than_240_and_limit(self):
        text="Для сверки проверьте дату и источник. "*11
        with patch.object(peer_conversation.planning,"_dialog",return_value={"points":[text]}):
            self.assertGreater(len(peer_conversation.answer("fixture","Как проверить расчёт?")),240)
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE dialogue(chat,peer,stamp)")
        for i in range(5):
            self.assertFalse(dialogue.peer_quota_full(db,1,1000))
            db.execute("INSERT INTO dialogue VALUES(1,1,?)",(401+i,))
        self.assertTrue(dialogue.peer_quota_full(db,1,1000))
        self.assertFalse(dialogue.peer_quota_full(db,2,1000))
        self.assertFalse(dialogue.peer_quota_full(db,1,1001))

    def test_team_events_after_verified_action(self):
        f=self.fixture(gov.GovernanceTests)
        f.reviewed_action()
        events={r[0] for r in f.db.execute("SELECT event FROM goal_log WHERE goal=1 AND seq=1")}
        self.assertLessEqual({"team.inputs","team.lessons","received","review.pass"},events)

    def test_receipt_topic_scope_and_stale_plan(self):
        f=self.fixture(routing.ReviewRouting)
        f.db.execute("CREATE TABLE roy_evidence_files(goal,plan,mid,parent)")
        f.db.execute("INSERT INTO roy_evidence_files VALUES(?,?,36,30)",(f.goal,f.w["plan"]))
        for topic in (36,30):
            self.assertIsNotNone(review_router.bound(f.db,dict(f.r,topic=topic)))
        self.assertIsNone(review_router.bound(f.db,dict(f.r,topic=35)))
        self.assertIsNone(review_router.bound(f.db,dict(f.r,topic=36,actor=999)))
        f.db.execute("UPDATE roy_evidence_files SET plan='stale'")
        self.assertIsNone(review_router.bound(f.db,dict(f.r,topic=36)))

    def test_point_boundary_and_regulation(self):
        for length in (241,1400,1401):
            text=("abc "*360)[:length].rstrip()
            text=text.ljust(length,"x")
            with patch.object(peer_conversation.planning,"_dialog",return_value={"points":[text]}) as call:
                answer=peer_conversation.answer("fixture","\u041a\u0430\u043a \u043f\u0440\u043e\u0432\u0435\u0440\u0438\u0442\u044c \u0440\u0430\u0441\u0447\u0451\u0442?")
                self.assertIn(prompts.get("regulation"),call.call_args.args[1])
                self.assertEqual(text in answer,length<=1400)
