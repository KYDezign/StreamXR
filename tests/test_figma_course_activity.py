from datetime import datetime, timezone
import json
import sqlite3
import unittest
from unittest.mock import patch

from streamxr.runtime import figma_course_activity as chart
from streamxr.runtime import figma_course_variables as variables
from streamxr.runtime.figma_course_model import CourseModel


def date(value):
    return datetime.fromisoformat(value+"T12:00:00+00:00")


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
          create table practice_attempts(id text primary key,technique text,state text,revision integer,artifact_revision integer,
             file_key text,agent_id text,agent_title text,updated_at text,apply_receipt text,observe_receipt text);
          create table practice_events(id integer primary key,attempt_id text,state text,created_at text);
          create table course_verifications(attempt_id text primary key,artifact text,fingerprint text,status text);
          create table course_experience(fingerprint text primary key,first_source text);
          create table course_mentor_reviews(attempt_id text,revision integer,status text,requested_at real,completed_at real,packet text,
              primary key(attempt_id,revision));
        """)

    def work(self,ident,technique,opened,agent=None,issued=True):
        date_at=date(opened).isoformat()
        self.db.execute("insert into practice_attempts values(?,?, 'ready',1,1,'file',?,?,?,null,null)",
                        (ident,technique,agent,agent,date_at))
        state="assigned" if issued else "ready"
        self.db.execute("insert into practice_events(attempt_id,state,created_at) values(?,?,?)",(ident,state,date_at))

    def review(self,ident,revision,state,time,fingerprint=None,real=True):
        node=f"3:{ident.strip('w')}"
        now=date(time).timestamp()
        link="https://www.figma.com/design/file?node-id="+node.replace(":","-")
        apply_id="apply-"+ident;observed="observe-"+ident
        make=lambda key,action:json.dumps({"id":key,"status":"answered","action":action,"data":{"node_id":node,"file_key":"file"}})
        self.db.execute("update practice_attempts set revision=?,apply_receipt=?,observe_receipt=? where id=?",
                        (revision,make(apply_id,"figma_exam_apply"),make(observed,"figma_exam_observe"),ident))
        packet={"evidence":{"artifact":link,"nodeId":node,"applyReceipt":apply_id,"observeReceipt":observed if real else "wrong"},
                "verdict":{"status":"verified","evidenceRefs":[link]}}
        self.db.execute("insert into course_mentor_reviews values(?,?,?,?,?,?)",(ident,revision,state,now-100,now,json.dumps(packet)))
        if fingerprint:
            self.db.execute("insert into course_verifications values(?,?,?,'verified')",(ident,link,fingerprint))

    def test_counts_full_history_and_boundary_carry_without_guessing(self):
        # The first pass on the same skill occurred before even the widest reporting window.
        self.db.execute("insert into course_experience values('historical','source')")
        self.db.execute("insert into course_experience values('baseline',null)")
        self.work("w1","old","2025-01-01");self.review("w1",1,"passed","2025-01-02","historical")
        self.work("w2","current","2026-10-03",issued=False)
        self.review("w2",1,"revise","2026-12-01")
        self.review("w2",2,"passed","2026-12-02","historical")
        self.work("w3","prior knowledge","2026-12-02",agent="agent-real");self.review("w3",1,"passed","2026-12-03","baseline",False)
        for i in range(4,35):
            self.work("w"+str(i),"unseen","2026-12-03")
        self.work("w44","new","2026-12-02");self.review("w44",1,"passed","2026-12-03","new")
        proj=chart.projection(self.db,at=date("2026-12-04"))
        window=proj["windows"]["7"]; stats=window["totals"]
        self.assertEqual((stats["submitted"],stats["approved"],stats["revisionRequested"]),(4,3,1))
        self.assertEqual((stats["assigned"],stats["carriedIn"],stats["carriedOut"]),(33,1,31))
        self.assertEqual((stats["firstVerified"],stats["reconfirmed"],stats["unclassifiedApproved"]),(1,2,0))
        self.assertEqual(proj["availability"]["legacyStarts"],1)
        self.assertEqual((len(window["daily"]),len(proj["windows"]["90"]["daily"])),(7,90))
        actions={a["id"]:a for a in window["tools"]}
        self.assertEqual(actions["figma_exam_observe"]["count"],2)
        self.assertTrue(actions["figma_exam_observe"]["firstVerifiedAt"].startswith("2025-01-02"))
        roles={a["id"]:a for a in window["actors"]}
        self.assertEqual(roles["course:figma"]["approved"],2)
        self.assertEqual(roles["agent-real"]["approved"],1)
        self.assertEqual(len(roles["agent-real"]["daily"]),7)
        tech={a["id"]:a for a in window["techniques"]}
        self.assertEqual(tech["current"]["latestProof"]["nodeId"],"3:2")
        self.assertIsNone(tech["prior knowledge"]["latestProof"])
        self.assertEqual(proj["windows"]["90"]["totals"]["firstObserved"],1)

    def test_untracked_history_has_no_fabricated_performer_or_results(self):
        blank=chart.projection(self.db,set(),at=date("2026-12-03"))
        self.assertFalse(blank["availability"]["hasPracticeLog"])
        self.assertEqual(blank["windows"]["7"]["actors"],[])
        self.assertFalse(any(blank["windows"]["7"]["totals"].values()))

    def test_local_model_chooses_values_with_schema_and_received_error(self):
        model=CourseModel()
        reply={"kind":"shared_variable","variableName":"Урок","initialColor":"#112233","secondColor":"#66CC88",
               "items":[{"name":"Тема"},{"name":"Текст"}]}
        messages=[{"role":"user","content":json.dumps({"previousValidationError":"Объект имеет только имя"})}]
        with patch.object(model,"_json",return_value={"message":{"content":json.dumps(reply)}}) as transport:
            result=variables.check_spec(json.loads(model.chat("local",messages,schema=variables.MODEL_SCHEMA)))
        payload=transport.call_args.args[1]
        self.assertFalse(payload["format"]["properties"]["items"]["items"]["additionalProperties"])
        self.assertIn("previousValidationError",payload["messages"][0]["content"])
        self.assertEqual(result,reply)

