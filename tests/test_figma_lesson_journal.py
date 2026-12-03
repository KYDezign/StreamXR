import json
import unittest
from streamxr.runtime.figma_lesson_journal import measured_frame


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
