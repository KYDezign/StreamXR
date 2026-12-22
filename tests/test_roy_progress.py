from unittest import TestCase
from unittest.mock import Mock,patch
from streamxr.roy.editor_progress import observed
from streamxr.roy.presence import Indicator
from streamxr.roy.transport import Telegram, TransportError
import sqlite3

JOB='f'*32
WHEN=1800000000

def readings():
    req=dict(type='request',taskId='t1',projectId='project',projectPath=r'Z:\test',localExecution=True,
             origin={'channel':'mcp','reference':JOB},t=WHEN*1000)
    base=dict(taskId='t1',callId='12345678-0000-0000-0000-000000000001',actor='app-agent',session='editor-1',
              connector='editors',tool='editor_call',policyRevision='p')
    return [req,dict(base,type='work_call_start',t=(WHEN+1)*1000,status='running',target={'tool':'ue_tree'}),
            dict(base,type='work_call_finish',t=(WHEN+6)*1000,status='ok',result='{"actors":3,"level":"Test"}')]


class ProgressTests(TestCase):
    def measure(self,events,prev=0,now=WHEN+9):
        return observed(events,JOB,'project',WHEN,prev,now)

    def test_require_real_matching_result(self):
        self.assertEqual(self.measure(readings()),(WHEN+6)*1000)
        self.assertEqual(self.measure(readings()[:-1]),0)
        for key,value in [('status','running'),('status','error'),('session','other'),('actor','guest'),
                          ('t',(WHEN+300)*1000),('projectId','foreign'),('result','{"ok":true}'),
                          ('result','{"error":"unavailable"}'),('result','{}'),('result','open')]:
            rows=readings()
            rows[2][key]=value
            self.assertEqual(self.measure(rows),0,key)
        rows=readings()
        rows[1]['target']['tool']='ue_session'
        self.assertEqual(self.measure(rows),0)
        rows=readings()
        rows[0]['origin']['reference']='c'*32
        self.assertEqual(self.measure(rows),0)
        self.assertEqual(self.measure(readings(),now=WHEN+40),0)

    def test_repeated_result_does_not_extend(self):
        rows=readings()
        for row in rows[1:]:
            rows.append({**row,'callId':'12345678-0000-0000-0000-000000000002','t':row['t']+2000})
        self.assertEqual(self.measure(rows,prev=(WHEN+6)*1000),0)
        rows[-1]['result']='{"actors":4}'
        self.assertEqual(self.measure(rows,prev=(WHEN+6)*1000),(WHEN+8)*1000)

    def test_activity_is_scoped_to_the_actual_request_and_editor_result(self):
        for result in ('{"status":"running","level":"A"}','{"projectId":"other","actors":4}',
                       '{"info":{"heartbeat":123,"elapsed_ms":60},"progress":30}',
                       '{"state":"failed","objects":12}','{"errors":["failed"],"meshes":7}'):
            rows=readings()
            rows[-1]["result"]=result
            self.assertEqual(self.measure(rows),0,result)
        rows=readings()
        rows[1]["taskId"]=rows[2]["taskId"]="t2"
        self.assertEqual(self.measure(rows),0)
        rows=readings()
        rows[-1]["result"]='{"actors":0,"metadata":{"timestamp":123}}'
        self.assertEqual(self.measure(rows),(WHEN+6)*1000)

    def test_figma_requires_bound_read_and_fresh_exec(self):
        req=readings()[0]
        base=dict(taskId='t1',callId='12345678-0000-0000-0000-000000000001',
                  connector='figma_bridge',tool='figma_tree')
        query=dict(node_id="1:3",depth=1)
        proof=dict(session="session1",fileKey="Example1",policyRevision="a"*64,
                   digest="b"*64,page="1:2",pageId="1:2",target="1:3",query=query,
                   count=4,width=100,height=100)
        rows=[req,dict(base,type="work_call_start",t=(WHEN+1)*1000,status="running",target=query),
              dict(base,type="work_call_finish",t=(WHEN+6)*1000,status="ok",figmaProof=proof),
              dict(base,type="exec",t=(WHEN+7)*1000,status="ok",changed=False,risk="read")]
        self.assertEqual(self.measure(rows),(WHEN+6)*1000)
        self.assertEqual(self.measure(rows[:-1]),0)
        self.assertEqual(self.measure(rows,now=WHEN+37),0)
        for field,value in (("actor","other"),("session","wrong"),("changed",True),("risk","write")):
            with patch.dict(rows[-1],{field:value}):
                self.assertEqual(self.measure(rows),0)
        with patch.dict(proof,{"digest":""}):
            self.assertEqual(self.measure(rows),0)


class PresenceTests(TestCase):
    def setUp(self):
        self.api=Mock()
        self.indicator=Indicator(self.api)
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""
        CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
        INSERT INTO meta VALUES('owner','101'),('group','-99'),('public_talk','-99');
        CREATE TABLE dialogue(chat,mid,actor,owner,peer,stamp,publish,state);
        INSERT INTO dialogue VALUES(-99,23,202,101,0,100,1,'queued');
        INSERT INTO dialogue VALUES(-97,29,202,101,0,100,1,'queued');
        INSERT INTO dialogue VALUES(-99,33,345,101,1,100,1,'queued');
        INSERT INTO dialogue VALUES(-99,35,345,101,0,100,0,'queued');
        """)

    def test_receipt_once_typing_refresh_and_stop(self):
        for now in [100,101,104]:
            self.indicator.poll(self.db,now)
        self.api.seen.assert_called_once_with(-99,23)
        self.assertEqual(self.api.typing.call_count,2)
        self.db.execute("UPDATE dialogue SET state='done'")
        self.indicator.poll(self.db,110)
        self.assertEqual(self.api.typing.call_count,2)

    def test_disabled_reactions_do_not_break_typing(self):
        self.api.seen.side_effect=TransportError(400)
        self.indicator.poll(self.db,100)
        self.api.typing.assert_called_once_with(-99)
        self.db.execute("DELETE FROM meta WHERE k='public_talk'")
        self.indicator.poll(self.db,105)
        self.api.typing.assert_called_once()

    def test_private_and_transport(self):
        self.db.execute("UPDATE dialogue SET state='done'")
        self.db.execute("INSERT INTO dialogue VALUES(101,44,101,101,0,100,1,'queued')")
        self.indicator.poll(self.db,100)
        self.api.seen.assert_called_once_with(101,44)
        api=object.__new__(Telegram)
        with patch.object(api,'_call') as call:
            api.seen(-99,23)
            call.assert_called_once_with('setMessageReaction',dict(chat_id=-99,message_id=23,
                reaction=[dict(type='emoji',emoji='👀')],is_big=False))
            api.typing(101)
            call.assert_called_with('sendChatAction',dict(chat_id=101,action='typing'))
