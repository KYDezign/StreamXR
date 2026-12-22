import unittest
from unittest.mock import patch
from tests import test_roy_peer_work as fixture
from streamxr.roy import brain_service, brain, core, direct_review, escalation


class Direct(unittest.TestCase):
    def setUp(self):
        fx=fixture.Orders()
        fx.setUp()
        self.addCleanup(fx.doCleanups)
        self.bot,self.db=fx.fx.bot,fx.db
        self.enterContext(patch.object(core,'_heartbeat',return_value=dict(projectId='hidden',session='hidden:dev:test',view='workspace')))
        self.req=dict(action='project_advice',project='hidden',session='hidden:dev:test',
                      ticket='a'*36,address='Нолик, проверь результат')
        with self.db:
            self.db.execute("DELETE FROM outbox")  # fixture greeting
        self.bot.api.send.return_value=210

    def test_explicit(self):
        self.assertTrue(brain_service.request(self.db,self.req)['queued'])
        self.assertTrue(brain_service.request(self.db,self.req)['duplicate'])
        self.bot.flush()
        self.bot.api.send.assert_called_once_with(-111,'@R2D2_V20_bot проверь результат',buttons=None)
        msg={'chat':{'id':-111,'type':'group'},'from':{'id':22,'is_bot':True},'message_id':213,
             'reply_to_message':{'message_id':210,'from':{'id':55}},'text':'Нужна проверка'}
        self.assertFalse(direct_review.capture(self.bot,{**msg,'from':{'id':23,'is_bot':True}}))
        self.assertTrue(direct_review.capture(self.bot,msg))
        self.assertFalse(direct_review.feed(self.db,'hidden','hidden:dev:other'))
        self.assertEqual(direct_review.feed(self.db,'hidden','hidden:dev:test')[-1]['text'],msg['text'])
        self.assertFalse(self.db.execute("SELECT * FROM outbox").fetchall())

    def test_no_implicit_or_history(self):
        for req in [dict(address='Что ответил Нолик?'),dict(address='Нолик ответил?'),
                    dict(address='Нолик, password=abc'),dict(history='private'),dict(session='elsewhere')]:
            with self.assertRaises((ValueError,brain.Unavailable)):
                brain_service.request(self.db,{**self.req,**req})
        self.assertFalse(self.db.execute('SELECT * FROM outbox').fetchall())

    def test_revocation(self):
        brain_service.request(self.db,self.req)
        self.bot.set_permissions({'hidden':'read'})
        self.bot.flush()
        self.bot.api.send.assert_not_called()

    def test_owner_asks_and_continues_privately(self):
        req=dict(self.req,address="спроси у нолика что дальше тебе делать и продолжай")
        self.assertTrue(brain_service.request(self.db,req)["queued"])
        self.bot.flush()
        self.bot.api.send.assert_called_once_with(-111,"@R2D2_V20_bot что дальше тебе делать",buttons=None)
        with self.assertRaises(brain.Unavailable):
            brain_service.request(self.db,dict(req,address="не спроси у нолика что делать"))
