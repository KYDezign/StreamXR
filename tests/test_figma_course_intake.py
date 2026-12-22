import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from streamxr.runtime import figma_course_intake as intake
from streamxr.runtime import figma_course_practice as practice
from streamxr.runtime import figma_course_sources as author
from streamxr.runtime.course_mentor import get_review
from tests import test_figma_course_practice as proofs

import sqlite3


class IntakeTests(TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""
            create table sources(url text primary key, kind text, state text, title text);
            create table notes(source text primary key, skill text, evidence text, exercise text, criterion text, level text);
            create table practice_targets(source text primary key,reference_source text,technique text);
        """)
        for url,name in intake.SEEDS.items():
            self.db.execute("insert into notes values(?,?,?,?,?,?)",(url,name,"Canonical note","Own brief","Measure geometry","awaiting_practice"))

    def route(self,url,text):
        pub=author.PublishedBlocks()
        pub.feed("<main><article><p>"+text+"</p></article></main>")
        pub.close()
        return intake.route_source(self.db,url,text,pub,"Название источника")

    def test_full_catalog_still_discovers_a_runnable_source_without_a_model_or_grade(self):
        self.db.executemany("insert into notes values(?,?,?,?,?,?)",[
            (f"unsupported-{i}","Motion","Motion curves","Try it","Check","awaiting_practice") for i in range(29)])
        count=self.db.execute("select count(*) from notes where level!='practice_verified'").fetchone()[0]
        self.assertEqual(count,32)
        self.db.executemany("insert into sources values(?,?,?,?)",[
            ("unsupported","community","deferred","Stopped"),("next","article","queued","Usable")])
        self.assertEqual(intake.next_source(self.db,count,"community","design")["url"],"next")
        quote="Use auto layout padding to set the distance between the edges of a frame and its child layers."
        self.assertEqual(self.route("next",quote),intake.PADDING)
        self.assertEqual(self.route("new-copy",quote),intake.PADDING)
        self.assertEqual(self.route("next",quote),intake.PADDING)
        self.assertEqual(self.db.execute("select count(*) from practice_targets").fetchone()[0],1)
        self.assertEqual(self.db.execute("select equivalent_source from practice_target_sources where source='new-copy'").fetchone()[0],"next")
        self.assertEqual(self.db.execute("select count(*) from notes").fetchone()[0],32)
        original=self.db.execute("select * from notes where source=?",(intake.FIRST,)).fetchone()
        note=intake.source_note(self.db,original,"next",intake.PADDING)
        self.assertEqual((note["source"],note["title"],note["evidence"]),("next","Название источника",quote))
        self.assertTrue(note["locator"].startswith("next#:~:text="))
        self.db.execute("update sources set state='read' where url='next'")
        self.assertIsNone(intake.next_source(self.db,32,"community","design"))
        self.assertEqual(intake.next_source(self.db,31,"community","design")["url"],"unsupported")

    def test_each_supported_procedure_requires_one_explicit_affirmative_source_passage(self):
        cases=[
            ("grid","In a grid auto layout, flexible columns resize and tiles can span multiple columns.",intake.grid.TECHNIQUE),
            ("var","Apply a color variable to two layers and change its value to update the fills of both shapes.",intake.variables.TECHNIQUE),
            ("mixed","See resources on grid auto layout. Flexible columns span the space.",None),
            ("negative","A layout grid does not resize layers even when columns span the frame.",None),
            ("mention","Learn about color variables, examples, layers and shape updates.",None),
        ]
        for url,quote,expected in cases:
            with self.subTest(url=url):
                self.assertEqual(self.route(url,quote),expected)
        pub=author.PublishedBlocks()
        pub.feed("<main><p><a href='/'>"+cases[1][1]+"</a></p></main>")
        self.assertIsNone(intake.route_source(self.db,"indexing",cases[1][1],pub,"Index"))


class OutboxTests(TestCase):
    def test_three_pending_reviews_allow_finishing_and_persisting_independent_work(self):
        gate=proofs.PracticeGateTest("test_pending_mentor_does_not_hold_independent_lesson")
        gate.setUp()
        self.addCleanup(gate.doCleanups)
        db=gate.db
        get_review(db,"init",1)
        for i in range(3):
            db.execute("insert into course_mentor_reviews(attempt_id,revision,packet,digest,status,requested_at) values(?,1,'{}','0','reviewing',0)",(f"remote-{i}",))
        started,_=practice.start_attempt(db,"model",practice.TARGET)
        self.assertEqual(started["id"],gate.ident)
        practice.complete_exam(db,gate.row_now(),{"data":gate.observation})
        with TemporaryDirectory() as folder, patch("streamxr.runtime.figma_course_reviewer.notify_reviewer") as notify, \
             patch.object(practice.CourseModel,"chat",return_value=json.dumps({"explanation":"Проверил реальные измерения на обоих слоях и границах."})) as model:
            practice.mentor_step(Path(folder),db,gate.row_now(),gate.note)
            self.assertEqual(gate.row_now()["state"],"review_ready")
            self.assertTrue(gate.row_now()["explanation"])
            self.assertTrue(gate.row_now()["observe_receipt"])
            self.assertIsNone(get_review(db,gate.ident,1))
            notify.assert_not_called()
            src=practice.variables.SOURCE
            db.execute("insert into notes values(?,?,?,?,?,?)",(src,"Variables","variables store reusable values","Use a variable","Read bindings","awaiting_practice"))
            next_row,_=practice.start_attempt(db,"model",practice.TARGET)
            self.assertEqual(next_row["source"],src)
            db.execute("update course_mentor_reviews set status='needs_attention' where attempt_id='remote-0'")
            ready,_=practice.start_attempt(db,"model",practice.TARGET)
            self.assertEqual(ready["id"],gate.ident)
            practice.mentor_step(Path(folder),db,ready,gate.note)
            self.assertEqual(get_review(db,gate.ident,1)["status"],"queued")
            self.assertEqual(practice.review_slots(db),0)
            self.assertEqual(model.call_count,1)
            self.assertEqual(notify.call_count,1)
