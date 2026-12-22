"""Проверки общего профиля и обращения рецензента. Сеть и получение ключей исключены."""
from contextlib import contextmanager
import io
import json
import sqlite3
import time
import unittest
from unittest.mock import patch,Mock
try:
    from . import test_roy_dialogue as fixture
except ImportError:
    import test_roy_dialogue as fixture
from streamxr.roy import brain, brain_service, brain_mcp, dialogue, planning, models

ENTRY=dict(available=True,models=["demo"],efforts=["low"],efforts_by_model={"demo":["low"]})
SHAPE=planning._object({"answer":planning._string(100)})
ARGS=dict(provider="codex",model="demo",effort="low",budget=320,system="test",data={"n":1},schema=SHAPE)


class BrainIntegration(unittest.TestCase):
    def setUp(self):
        f=fixture.DialogueTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.f=f
        self.db=f.db
        ctx=patch.dict(brain._cache,{"codex":ENTRY,"qwen":ENTRY})
        ctx.start()
        self.addCleanup(ctx.stop)

    def choose(self,provider="codex",revision=0):
        return brain_service.request(self.db,dict(action="select",provider=provider,model="demo",
                                     effort="low",confirm=True,revision=revision))["state"]

    def test_owner_selection_and_stale_buttons(self):
        self.assertEqual(brain.snapshot(self.db)["provider"],"local")
        self.choose()
        self.assertRaises(ValueError,self.choose)
        self.assertRaises(ValueError,brain.select,self.db,"qwen","demo","bad",1)
        self.assertEqual(brain.snapshot(self.db)["revision"],1)

    def test_no_remote_without_matched_owner_or_after_revocation(self):
        self.choose()
        with brain.turn(self.db,fixture.OWNER,"только локально"):
            self.assertFalse(brain.remote())
        with brain.turn(self.db,fixture.OTHER):
            self.assertFalse(brain.remote())
        with brain.turn(self.db,fixture.OWNER):
            self.assertEqual(brain.remote()["model"],"demo")
            self.choose("qwen",1)
            with patch.object(brain_mcp,"call") as spy:
                self.assertRaises(brain.Unavailable,brain.infer,"test",{},SHAPE,100)
                spy.assert_not_called()
        self.assertFalse(brain.remote())

    def test_desktop_contract_and_no_local_fallback(self):
        self.choose()
        request=dict(action="infer",messages=[dict(role="system",content="s"),dict(role="user",content="q")],
                     format=SHAPE,budget=128,revision=1)
        with patch.object(brain_mcp,"call",return_value={"answer":"yes"}) as spy:
            self.assertEqual(json.loads(brain_service.request(self.db,request)["text"]),{"answer":"yes"})
            self.assertEqual(spy.call_args.args[0]["provider"],"codex")
            self.assertRaises(brain.Unavailable,brain_service.request,self.db,{**request,"revision":0})
            self.assertEqual(spy.call_count,1)
        with brain.turn(self.db,fixture.OWNER),patch.object(brain_mcp,"call",side_effect=ValueError),patch.object(planning,"_generate") as local:
            self.assertRaises(brain.Unavailable,planning._dialog,"demo","q",{},SHAPE,100)
            local.assert_not_called()

    def test_dialogue_continues_without_open_chat(self):
        f=self.f
        f.core.chat_model.side_effect=AssertionError("desktop dependency")
        self.choose()
        with patch("time.time",return_value=f.now),patch.object(brain_mcp,"call",return_value={"subject":"general","answer":"Понял"}) as spy:
            f.send("Рой, первый вопрос",chat=fixture.OWNER)
            dialogue.respond(self.db,f.core)
            self.choose("qwen",1)
            f.send("Продолжи",chat=fixture.OWNER)
            dialogue.respond(self.db,f.core)
            self.assertEqual([x.args[0]["provider"] for x in spy.call_args_list],["codex","qwen"])
            self.assertEqual(spy.call_args.args[0]["data"]["context"],[["первый вопрос","Понял"]])
        f.assert_no_tasks()

    def test_mention_in_middle_after_peer_window(self):
        f=self.f
        f.trust_peer()
        self.choose()
        with self.db:
            f.bot.put("public_talk",fixture.CHAT)
            f.bot.put("peer_until",f.now-1)
        mid=f.send("Проверил. @ExampleRoyBot, замечания по /stop и квитанциям",actor=fixture.PEER,bot=True)
        ack=self.db.execute("SELECT reply_mid,body FROM outbox WHERE owner=?",(fixture.CHAT,)).fetchone()
        self.assertEqual(ack[0],mid)
        self.assertIn("остановка",ack[1])
        self.assertNotIn("/stop",ack[1])
        f.send("Ещё часть @ExampleRoyBot",actor=fixture.PEER,bot=True)
        with patch("time.time",return_value=f.now),patch.object(brain_mcp,"call") as remote,patch.object(planning,"_generate",return_value={"quote":"Проверил."}):
            dialogue.respond(self.db,f.core)
            remote.assert_not_called()
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM outbox WHERE owner<0").fetchone()[0],1)
        f.assert_no_tasks()

    def test_direct_bot_review_is_not_owner_command(self):
        f=self.f
        f.trust_peer()
        f.send("/goal something",chat=fixture.PEER,actor=fixture.PEER,bot=True)
        f.send("Ревью",chat=fixture.PEER,actor=fixture.PEER,bot=True)
        self.assertEqual(len(f.dialogue()),1)
        with patch("time.time",return_value=f.now),patch.object(planning,"_dialog",return_value={"quote":"Ревью"}):
            dialogue.respond(self.db,f.core)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0],0)
        f.send("/reviews",chat=fixture.OWNER)
        results=self.db.execute("SELECT owner,body FROM outbox").fetchall()
        self.assertEqual([r[0] for r in results],[fixture.OWNER])
        self.assertIn("Ревью",results[0][1])
        f.assert_no_tasks()

    def test_mcp_no_second_call_or_secrets(self):
        rows=[("initialize",{}),("notifications/initialized",{}),("tools/list",{}),
              ("tools/call",{"name":"roy_infer","arguments":ARGS})]
        rows.append(rows[-1])
        src=io.BytesIO(b"\n".join(json.dumps(dict(jsonrpc="2.0",method=m,params=p,**({} if i==1 else {"id":i}))).encode()
                                  for i,(m,p) in enumerate(rows)))
        dest=io.BytesIO()
        with patch.object(brain_mcp,"_complete",return_value={}) as run:
            brain_mcp.serve(src,dest)
            run.assert_called_once_with(ARGS)
        self.assertRaises(ValueError,brain_mcp._validate,{**ARGS,"data":{"text":"token=sample"}})
        self.assertRaises(ValueError,brain_mcp._check,{"answer":"ok","actions":[]},SHAPE)
        self.assertRaises(ValueError,brain_mcp._check,{"answer":5},SHAPE)
