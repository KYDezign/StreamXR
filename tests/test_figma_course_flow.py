import sqlite3
import unittest
from streamxr.runtime.figma_course_flow import live_flow, load_model


class CourseFlowTest(unittest.TestCase):
    def test_parallel_work_pause_and_unknown_state(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("create table course_mentor_reviews(status,claimed_at,requested_at,completed_at)")
        db.execute("insert into course_mentor_reviews values('reviewing',100,99,null)")
        research = {"state":"studying","current":{"title":"Grid"}}
        practice = {"state":"model_pending","revision":2,"detail":"Исправляет слой"}
        def run(paused):
            return live_flow(db, {"course_mentor_reviews"}, research, practice,
                             alive_research=True, alive_practice=True, paused=paused)
        self.assertEqual([r["phase"] for r in run(False)["lanes"]], ["study","revision","review"])
        self.assertEqual([r["phase"] for r in run(True)["lanes"]], ["paused"]*3)
        research["state"] = "future-phase"
        self.assertEqual(run(False)["lanes"][0]["phase"],"unknown")
        identifiers={node["id"] for node in load_model()["nodes"]}
        for path in run(False)["model"]["paths"]:
            self.assertTrue(set(path["nodes"])<=identifiers)
