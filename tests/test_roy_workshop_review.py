"""Main-window workshop controls, using the in-memory local reviewer fixture."""
import json
from unittest import TestCase

from streamxr.roy import brain, brain_service
from streamxr.roy.workshop_review import choices_for
from tests import test_roy_workshop_decision as fx


class DesktopReview(TestCase):
    def setUp(self):
        self.case = fx.Decision()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.db = self.case.db
        self.data = self.case.data

    def send(self, **args):
        body = dict(action="workshop_review", project="local", goal=2, subject=fx.SUBJECT,
                    receipt=fx.RECEIPT, decision="m01", comment=fx.COMMENT, confirm=True)
        return brain_service.request(self.db, {**body, **args})

    def test_decide_once_with_default_connection_factory(self):
        before = choices_for(self.data)
        self.assertEqual(before["subject"], fx.SUBJECT)
        self.assertEqual(before["receipt"], fx.RECEIPT)
        self.assertIn("m01", before["choices"])
        self.assertIn("replan", before["choices"])
        self.db.row_factory = None
        self.assertEqual(self.send(), dict(ok=True, goal=2, decision="m01", stage="fabricate"))
        self.assertIsNone(self.db.row_factory)
        self.assertFalse(self.db.in_transaction)
        self.assertIsNone(choices_for(json.loads(self.db.execute(
            "SELECT state_json FROM roy_scene_jobs WHERE goal=2").fetchone()[0])))
        with self.assertRaises(brain.Unavailable):
            self.send()
        self.case.verify.assert_called_once()

    def test_no_grant_from_client_supplied_fields(self):
        for args in (dict(project="other"), dict(goal=True), dict(goal=1), dict(extra=1),
                     dict(confirm=False), dict(confirm=1), dict(subject="part_018"),
                     dict(receipt="1"*64), dict(comment=""), dict(comment="a@b.org"),
                     dict(decision="stop"), dict(decision="accept", verified=True)):
            with self.subTest(args=args), self.assertRaises(brain.Unavailable):
                self.send(**args)
        with self.db:
            self.db.execute("""UPDATE meta SET v='{"local":"read"}' WHERE k='rights'""")
        with self.assertRaises(brain.Unavailable):
            self.send()
        self.case.verify.assert_not_called()
        self.assertEqual(self.case.goal()["state"], "paused")

    def test_insufficient_evidence_blocks_accept_even_if_forced(self):
        self.assertIn("accept", choices_for(self.data)["choices"])
        self.data["part"]["visual"]["map"] = "нет"
        self.case.put(self.data)
        self.assertNotIn("accept", choices_for(self.data)["choices"])
        with self.assertRaisesRegex(brain.Unavailable, "Принять нельзя"):
            self.send(decision="accept", comment="")
        self.assertEqual(self.case.goal()["state"], "paused")

    def test_failed_phase_can_only_retry_current_module_or_research(self):
        self.data["workshop"]["reports"][-1]["incomplete"] = True
        self.data["workshop"]["draft"]["next"] = "m02"
        self.assertEqual(choices_for(self.data)["choices"], ["m02", "research"])
        self.data["workshop"]["pilot_wait"] = "0"*64
        self.assertIsNone(choices_for(self.data))

    def test_pass_requires_confirmed_current_visual_study(self):
        self.assertEqual(self.send(decision="accept", comment="")["stage"], "store")
        self.assertEqual(self.case.files.call_count, 2)

    def test_stale_file_exposes_no_path(self):
        self.case.verify.side_effect = FileNotFoundError("sensitive local path")
        with self.assertRaises(brain.Unavailable) as exc:
            self.send()
        self.assertNotIn("sensitive", str(exc.exception))
        self.assertEqual(self.case.goal()["state"], "paused")

    def test_racing_revocation_before_write_wins(self):
        def revoke(*_):
            with self.db:
                self.db.execute("UPDATE meta SET v='{}' WHERE k='rights'")
            return True

        self.case.verify.side_effect = revoke
        with self.assertRaises(brain.Unavailable):
            self.send(decision="replan")
        self.assertEqual(self.case.goal()["state"], "paused")
        self.assertEqual(json.loads(self.case.job()["state_json"]), self.data)
