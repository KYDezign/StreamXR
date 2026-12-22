import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from streamxr.runtime.course_mentor import get_review, recover_unread_reviews, request_review
from streamxr.runtime.course_mentor_dispatch import dispatch_pending
from streamxr.runtime import course_mentor_mcp


class TestMentor(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.packet = {'lesson':'layout','learnerExplanation':'Offset equals measured padding.',
                    'acceptanceCriteria':[{'id':'layout','description':'Measure inset'},{'id':'explain','description':'Explain the result'}],
                    'evidence':{'expected':8,'observed':8},'verdict':{'status':'verified','evidenceRefs':['node/12']}}
        self.approval = {'feedback':'Both checks passed.','checks':[{'id':x,'passed':True,'reason':'Observed in the frame.'} for x in ['layout','explain']]}

    def queue(self, revision=1):
        with self.db:
            request_review(self.db,attempt_id='lesson-1',revision=revision,packet=self.packet)

    def test_no_model_call_in_idle_and_after_replayed_signal(self):
        with patch('streamxr.runtime.course_mentor_dispatch.consult_codex',return_value=self.approval) as mentor:
            self.assertIsNone(dispatch_pending(self.db,'lesson-1',1))
            self.assertEqual(mentor.call_count,0)
            self.queue()
            self.queue()
            self.assertEqual(dispatch_pending(self.db,'lesson-1',1)['status'],'passed')
            self.assertEqual(dispatch_pending(self.db,'lesson-1',1)['status'],'passed')
            self.assertEqual(mentor.call_count,1)

    def test_correction_is_revision_specific(self):
        self.queue()
        revise={'feedback':'Explain the inset independently','checks':[{'id':'layout','passed':True,'reason':'OK'},
                  {'id':'explain','passed':False,'reason':'Missing justification'}]}
        with patch('streamxr.runtime.course_mentor_dispatch.consult_codex',return_value=revise):
            self.assertEqual(dispatch_pending(self.db,'lesson-1',1)['status'],'revise')
        self.packet['learnerExplanation']='Compared actual positions of frame and first child in the independent read.'
        with self.assertRaises(ValueError):
            self.queue()
        self.queue(2)
        with patch('streamxr.runtime.course_mentor_dispatch.consult_codex',return_value=self.approval):
            self.assertEqual(dispatch_pending(self.db,'lesson-1',2)['status'],'passed')
        self.assertEqual(get_review(self.db,'lesson-1',1)['status'],'revise')

    def test_no_full_score_with_missing_criterion_or_unverified_evidence(self):
        self.queue()
        invalid = {**self.approval,'checks':self.approval['checks'][:1]}
        with patch('streamxr.runtime.course_mentor_dispatch.consult_codex',return_value=invalid):
            self.assertEqual(dispatch_pending(self.db,'lesson-1',1)['status'],'needs_attention')
        self.packet['verdict']={'status':'unverified','evidenceRefs':[]}
        self.queue(2)
        with patch('streamxr.runtime.course_mentor_dispatch.consult_codex',return_value=self.approval):
            self.assertEqual(dispatch_pending(self.db,'lesson-1',2)['status'],'needs_attention')

    def test_upgrade_requeues_only_unread_reviews_once(self):
        self.queue()
        diagnostic = "Наставник не подтвердил чтение задания через MCP."
        with self.db:
            self.db.execute("update course_mentor_reviews set status='needs_attention',feedback=?", (diagnostic,))
        recover_unread_reviews(self.db)
        self.assertEqual(get_review(self.db,'lesson-1',1)['status'], 'queued')
        with self.db:
            self.db.execute("update course_mentor_reviews set status='needs_attention',feedback=?", (diagnostic,))
        recover_unread_reviews(self.db)
        self.assertEqual(get_review(self.db,'lesson-1',1)['status'], 'needs_attention')

    def test_real_mcp_transport_reads_only_assigned_lesson(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'lesson.json'
            file.write_text(json.dumps(self.packet),encoding='utf8')
            requests=[{'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-06-18'}},
                      {'jsonrpc':'2.0','id':2,'method':'tools/list'},
                      {'jsonrpc':'2.0','id':3,'method':'tools/call','params':{'name':'lesson_evidence','arguments':{}}},
                      {'jsonrpc':'2.0','id':4,'method':'tools/call','params':{'name':'lesson_evidence','arguments':{'path':'other'}}}]
            result=subprocess.run([sys.executable,course_mentor_mcp.__file__,str(file)],
              input=''.join(json.dumps(r)+'\n' for r in requests),text=True,capture_output=True,timeout=5,check=True)
            replies=[json.loads(line) for line in result.stdout.splitlines()]
            self.assertTrue(replies[1]["result"]["tools"][0]["annotations"]["readOnlyHint"])
            self.assertFalse(replies[1]["result"]["tools"][0]["annotations"]["openWorldHint"])
            self.assertEqual(replies[1]['result']['tools'][0]['name'],'lesson_evidence')
            self.assertEqual(json.loads(replies[2]['result']['content'][0]['text']),self.packet)
            self.assertIn('error',replies[3])
