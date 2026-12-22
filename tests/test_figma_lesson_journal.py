import json
import unittest
import sqlite3
from streamxr.runtime.figma_lesson_journal import measured_frame, planned_layers, author_assignment


class LessonJournalTest(unittest.TestCase):
    def setUp(self):
        self.row = dict(id="lesson", revision=2, artifact_revision=1, file_key="training", node_id="12:2", observe_job="read")
        self.data = dict(attempt_id="lesson", file_key="training", node_id="12:2", width=120, height=80,
                         children=[dict(id="12:3", name="Кнопка", x=12, y=12, width=72, height=32)])
        self.receipt = dict(id="read", status="answered", action="figma_exam_observe", data=self.data)

    def frame(self):
        self.row["observe_receipt"] = json.dumps(self.receipt)
        return measured_frame(self.row, "observe_receipt", "observe_job")

    def test_explanation_revision_keeps_original_measured_frame(self):
        frame = self.frame()
        self.assertEqual(frame["children"][0]["id"], "12:3")
        self.assertEqual(frame["children"][0]["x"], 12)
        self.assertEqual(frame["width"], 120)

    def test_proposed_or_unrelated_geometry_cannot_be_displayed_as_work(self):
        for key,value in (("id","unrelated"), ("status","failed"), ("action","figma_exam_apply")):
            before = self.receipt[key]
            self.receipt[key] = value
            self.assertIsNone(self.frame())
            self.receipt[key] = before
        for key,value in (("file_key","production"), ("node_id","14:1"), ("attempt_id","another")):
            before = self.data[key]
            self.data[key] = value
            self.assertIsNone(self.frame())
            self.data[key] = before

    def test_source_and_local_plan_stay_distinct(self):
        with sqlite3.connect(":memory:") as db:
            self.assertEqual(author_assignment(db, set(), "source"), {"status":"pending"})
            db.execute("CREATE TABLE source_assignments(source,status,title,steps_json,locator,checked_at,detail)")
            db.execute("INSERT INTO source_assignments VALUES(?,?,?,?,?,?,?)", ("source","found","Padding",'["Select a frame"]',"https://help.figma.com/","now",""))
            source = author_assignment(db, {"source_assignments"}, "source")
            self.assertEqual(source["steps"], ["Select a frame"])
        plan = [{"name":"Header","width":120,"height":48},{"name":"Navigation","width":180,"height":36}]
        self.assertEqual(planned_layers({"children":plan}, "initial"), plan)

    def test_malformed_bridge_result_is_not_a_measurement(self):
        self.receipt["data"] = "No geometry"
        self.assertIsNone(self.frame())
