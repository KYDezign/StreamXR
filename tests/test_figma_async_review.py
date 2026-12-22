import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from streamxr.runtime.course_mentor import get_review, recover_unread_reviews, request_review
from streamxr.runtime.figma_course_reviewer import dispatch_next, retry_interrupted


class ParallelReviewTest(unittest.TestCase):
    def test_student_can_submit_next_lesson_while_mentor_is_busy(self):
        packet = {"lesson":"Inset","learnerExplanation":"Measured the edge and the first child.",
                  "evidence":{"observed":16},"verdict":{"status":"verified","evidenceRefs":["node:1"]},
                  "acceptanceCriteria":[{"id":"edge","description":"16 px at edge"}]}
        reply = {"checks":[{"id":"edge","passed":True,"reason":"Independent read agrees."}],
                 "feedback":"Accepted."}
        received, release = threading.Event(), threading.Event()
        def review(_):
            received.set()
            if not release.wait(5): raise AssertionError("Student could not continue")
            return reply
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"course.db"
            with sqlite3.connect(path) as student:
                recover_unread_reviews(student)
                with student:
                    request_review(student, attempt_id="one", revision=1, packet=packet)
                def mentor():
                    mentor_db = sqlite3.connect(path)
                    try:
                        dispatch_next(mentor_db)
                    finally:
                        mentor_db.close()
                with patch("streamxr.runtime.course_mentor_dispatch.consult_codex",side_effect=review) as calls:
                    thread = threading.Thread(target=mentor)
                    thread.start()
                    try:
                        self.assertTrue(received.wait(3))
                        with student:
                            request_review(student,attempt_id="two",revision=1,packet={**packet,"lesson":"Two"})
                        self.assertEqual(get_review(student,"one",1)["status"],"reviewing")
                        self.assertEqual(get_review(student,"two",1)["status"],"queued")
                    finally:
                        release.set()
                        thread.join(5)
                    self.assertTrue(dispatch_next(student))
                    self.assertFalse(dispatch_next(student))
                    self.assertEqual(calls.call_count,2)
                    self.assertEqual(get_review(student,"one",1)["status"],"passed")
                    self.assertEqual(get_review(student,"two",1)["status"],"passed")
            student.close()

    def test_retry_only_current_interrupted_revision_and_keep_packet(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        recover_unread_reviews(db)
        db.execute("create table practice_attempts(id text primary key, revision integer)")
        db.execute("insert into practice_attempts values('lesson',2)")
        for revision in (1,2):
            db.execute("""insert into course_mentor_reviews(attempt_id,revision,packet,digest,status,requested_at)
                values('lesson',?,'packet','digest','needs_attention',1)""", (revision,))
        db.commit()
        with self.assertRaises(ValueError):
            retry_interrupted(db, "lesson", 1)
        retry_interrupted(db, "lesson", 2)
        retry_interrupted(db, "lesson", 2)
        self.assertEqual(list(db.execute("select revision,status,packet from course_mentor_reviews order by revision")),
                         [(1,"needs_attention","packet"),(2,"queued","packet")])
