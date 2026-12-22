import sqlite3
import unittest
from streamxr.runtime.learning_evidence import evaluate_claim
from streamxr.runtime.figma_course_memory import known_practice, record_practice, register_baseline


class CourseEvidenceTests(unittest.TestCase):
    scope = 'training-file/example@rev1/layout'
    finding = {'operation':'set-padding','condition':'auto-layout','outcome':'inset-matches'}

    def sample(self, value, **overrides):
        return dict({'kind':'readback','scope':self.scope,'ref':'node:123','available':True,'value':value}, **overrides)

    def test_distinguishes_ground_truth_from_unsupported_or_conflicting_claims(self):
        single = self.sample(8)
        scenarios = [
            ([single], 'verified'),
            ([self.sample(4)], 'contradicted'),
            ([single, self.sample(4, ref='recheck')], 'conflicting'),
            ([self.sample(8, scope='other revision')], 'unverified'),
            ([self.sample(8, stale=True)], 'outdated'),
            ([self.sample(8, kind='model')], 'unverified'),
            ([self.sample(8, kind='source', excerptMatched=True)], 'source_only'),
            ([self.sample(8, available=False)], 'unverified'),
            ([], 'unverified'),
        ]
        for records, status in scenarios:
            with self.subTest(status=status, records=records):
                self.assertEqual(evaluate_claim(8, records, scope=self.scope)['status'], status)
        self.assertEqual(evaluate_claim(False,[self.sample(0)],scope=self.scope)['status'], 'contradicted')

    def test_known_lesson_adds_only_new_observations_and_is_retry_safe(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        def apply(attempt, finding, actual=8):
            verdict = evaluate_claim(8,[self.sample(actual)],scope=self.scope)
            return record_practice(db, technique='figma.auto-layout.padding', finding=finding,
                verified=verdict['status']=='verified', attempt_id=attempt, source='material',
                artifact='editor/node', verdict=verdict)
        with db:
            register_baseline(db,'figma.auto-layout.padding',self.finding)
            self.assertTrue(known_practice(db,'figma.auto-layout.padding'))
            self.assertEqual(apply('a', self.finding),'confirmed')
            self.assertEqual(apply('a', self.finding),'replayed')
            other = {**self.finding,'condition':'nested-auto-layout'}
            self.assertEqual(apply('b',other),'new')
            self.assertEqual(apply('c',other,4),'failed')
            self.assertEqual(db.execute('select count(*),sum(confirmations) from course_experience').fetchone(),(2,2))
            self.assertEqual(db.execute('select count(*) from course_verifications').fetchone()[0],3)
            with self.assertRaises(ValueError):
                apply('a',other)
