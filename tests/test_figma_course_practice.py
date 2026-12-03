"""The real course never advances from a source or readback alone."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from streamxr.runtime import figma_course_practice as course
from streamxr.runtime.course_mentor import complete_review, get_review


class PracticeGateTest(unittest.TestCase):
    def setUp(self):
        self.workspace = tempfile.TemporaryDirectory()
        self.addCleanup(self.workspace.cleanup)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        course.migrate_practice(self.db)
        self.db.execute("create table notes(source text,skill text,evidence text,exercise text,criterion text,level text)")
        self.db.execute("insert into notes values(?,?,?,?,?,?)",
                        (course.FIRST,"Padding","Auto layout padding in the frame",
                         "Test insets","Measure distances","awaiting_practice"))
        self.row,self.note = course.start_attempt(self.db,"local-model",course.TARGET)
        self.ident = self.row["id"]
        self.spec = {"direction":"HORIZONTAL","spacing":6,"padding":10,"children":[
                     {"name":"A","width":18,"height":20},{"name":"B","width":22,"height":12}]}
        self.observation = {"file_key":course.TARGET,"attempt_id":self.ident,"node_id":"3:101","page_id":"3:69",
                      "width":66,"height":40,"direction":"HORIZONTAL","spacing":6,"padding":[10]*4,
                      "children":[{"id":"3:102","x":10,"y":10,**self.spec["children"][0]},
                                  {"id":"3:103","x":34,"y":10,**self.spec["children"][1]}]}
        course.move(self.db,self.ident,"observe_queued",spec=json.dumps(self.spec),node_id="3:101",observe_job="b"*32,apply_job="a"*32)

    def row_now(self):
        return self.db.execute("select * from practice_attempts where id=?",(self.ident,)).fetchone()

    def test_observation_is_not_final_grade_and_mentor_requires_every_criterion(self):
        course.complete_exam(self.db,self.row_now(),{"data":self.observation})
        self.assertEqual(self.row_now()["state"],"locally_verified")
        self.assertEqual(self.db.execute("select level from notes").fetchone()[0],"awaiting_practice")
        with patch.object(course.CourseModel,"chat",return_value=json.dumps({"explanation":"Inset 10 is measured at x=10; the second object starts at 34 after the gap of 6."})), \
             patch("streamxr.runtime.course_mentor_dispatch.dispatch_pending",side_effect=get_review):
            course.mentor_step(Path(self.workspace.name),self.db,self.row_now(),self.note)
        self.assertEqual(self.row_now()["state"],"awaiting_mentor")
        self.db.execute("update course_mentor_reviews set status='reviewing'")
        complete_review(self.db,self.ident,1,{"feedback":"All measurements match.","checks":[
            {"id":c["id"],"passed":True,"reason":"Fixture matches."} for c in course.CRITERIA]})
        course.mentor_step(Path(self.workspace.name),self.db,self.row_now(),self.note)
        self.assertEqual(self.row_now()["state"],"passed")
        self.assertEqual(self.db.execute("select confirmations from course_experience").fetchone()[0],1)
        course.mentor_step(Path(self.workspace.name),self.db,self.row_now(),self.note)
        self.assertEqual(self.db.execute("select confirmations from course_experience").fetchone()[0],1)

    def test_only_exact_known_source_skips_generation(self):
        from streamxr.runtime.figma_community_course import route_known_procedure
        from streamxr.runtime.figma_course_memory import register_baseline
        sample="Auto layout padding in the frame"
        self.assertFalse(route_known_procedure(self.db,"https://example.invalid/lesson",sample))
        register_baseline(self.db,course.TECHNIQUE,course.FINDING)
        self.assertFalse(route_known_procedure(self.db,"https://example.invalid/lesson","Auto layout is mentioned"))
        self.assertTrue(route_known_procedure(self.db,"https://example.invalid/lesson",sample))
        self.assertTrue(route_known_procedure(self.db,"https://example.invalid/lesson",sample))
        count=self.db.execute("select count(*) from practice_targets where source='https://example.invalid/lesson'").fetchone()[0]
        self.assertEqual(count,1)
        self.assertEqual(self.db.execute("select count(*) from notes").fetchone()[0],1)

    def test_incomplete_and_wrong_bounds_are_distinct(self):
        self.observation["children"][0].pop("x")
        course.complete_exam(self.db,self.row_now(),{"data":self.observation})
        self.assertEqual(self.row_now()["state"],"unverified")
        self.observation["children"][0]["x"] = 9
        course.complete_exam(self.db,self.row_now(),{"data":self.observation})
        self.assertEqual(self.row_now()["state"],"contradicted")
        course.revise(self.db,self.row_now(),"Review padding")
        self.assertEqual(self.row_now()["revision"],2)
        self.assertTrue(course.artifact_attempt(self.row_now()).endswith("-r2"))
        self.assertEqual(self.db.execute("select count(*) from practice_revisions").fetchone()[0],1)

    def test_explanation_revision_reuses_primary_measurements(self):
        course.complete_exam(self.db,self.row_now(),{"data":self.observation})
        before=self.row_now()
        course.revise_explanation(self.db,before,"Уточните размеры на том же фрейме.")
        after=self.row_now()
        self.assertEqual(after["revision"],2)
        self.assertEqual(course.artifact_attempt(after),self.ident)
        for key in ("node_id","spec","apply_job","observe_job","observe_receipt","verdict"):
            self.assertEqual(after[key],before[key])
        self.assertIsNone(after["explanation"])

    def test_native_grid_advances_only_after_two_independent_widths(self):
        from streamxr.runtime import figma_course_grid as grid
        self.db.execute("insert into notes values(?,?,?,?,?,?)",(grid.SOURCE,"Native grid","rows, columns and span",
                            "Resize","Columns respond","awaiting_practice"))
        first,_=course.start_attempt(self.db,"local-model",course.TARGET)
        self.assertEqual(first["id"],self.ident)
        # This fixture models a previously approved prerequisite in an in-memory DB.
        self.db.execute("update practice_attempts set state='passed' where id=?",(self.ident,))
        row,_=course.start_attempt(self.db,"local-model",course.TARGET)
        self.assertEqual(row["technique"],grid.TECHNIQUE)
        spec=grid.check_spec({"kind":"grid_resize","width":360,"secondWidth":600,"columns":2,"margin":20,"gutter":12,
                        "rowHeight":44,"tiles":[{"name":"Hero","row":0,"col":0,"span":2},{"name":"Card","row":1,"col":1,"span":1}]})
        ident=row["id"]
        course.move(self.db,ident,"observe_queued",spec=json.dumps(spec),node_id="4:1",observe_job="c"*32,apply_job="d"*32)
        latest=lambda:self.db.execute("select * from practice_attempts where id=?",(ident,)).fetchone()
        def receipt(stage,width,hero_width,card_width,card_x,receipt_id):
            return {"id":receipt_id,"data":{"file_key":course.TARGET,"attempt_id":ident,"page_id":"3:69","node_id":"4:1",
                    "stage":stage,"layoutMode":"GRID","width":width,"height":140,"gridColumnCount":2,"gridRowCount":2,
                    "gridColumnGap":12,"gridRowGap":12,"padding":[20]*4,
                    "gridColumnSizes":[{"type":"FLEX"}]*2,"gridRowSizes":[{"type":"FIXED","value":44}]*2,"children":[
                    {"id":"4:2","name":"Hero","row":0,"col":0,"span":2,"x":20,"y":20,"width":hero_width,"height":44},
                    {"id":"4:3","name":"Card","row":1,"col":1,"span":1,"x":card_x,"y":76,"width":card_width,"height":44}]}}
        initial=receipt("initial",360,320,154,186,"c"*32)
        course.complete_exam(self.db,latest(),initial)
        self.assertEqual(latest()["state"],"resize_pending")
        course.move(self.db,ident,"observe_queued",observe_job="e"*32,resize_job="f"*32)
        resized=receipt("resized",600,560,274,306,"e"*32)
        course.complete_exam(self.db,latest(),resized)
        self.assertEqual(latest()["state"],"locally_verified")
        self.assertEqual(self.db.execute("select level from notes where source=?",(grid.SOURCE,)).fetchone()[0],"awaiting_practice")
        resized["data"]["children"][0]["id"]="4:99"
        course.complete_exam(self.db,latest(),resized)
        self.assertEqual(latest()["state"],"contradicted")
