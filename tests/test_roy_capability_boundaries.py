"""Telegram conversation is not a goal, permission grant or updater."""
from contextlib import nullcontext
import json
from pathlib import Path
import time
import unittest
from unittest.mock import patch

from streamxr.roy import brain, conversation, dialogue, models, planning, self_knowledge
from tests import test_roy_dialogue as fixture


def answer(text):
    return {"subject":"general","answer":text}


class CapabilityTests(unittest.TestCase):
    def setUp(self):
        case=self.case=fixture.DialogueTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.now=int(time.time())
        case.core.chat_model.return_value="fixture:1b"
        self.enterContext(patch.object(models,"session",side_effect=lambda *a,**k:nullcontext("fixture:1b")))
        self.ask=self.enterContext(patch.object(planning,"_dialog"))
        self.before=case.bot.rights()

    def tearDown(self):
        self.assertEqual(self.case.bot.rights(),self.before)
        self.case.assert_no_tasks()
        self.case.core.submit.assert_not_called()
        self.case.api.send.assert_not_called()

    def reply(self,text,*results):
        self.ask.side_effect=list(map(answer,results))
        mid=self.case.send(text,chat=fixture.OWNER)
        self.assertTrue(dialogue.respond(self.case.db,self.case.core,self.case.api))
        return self.case.db.execute("SELECT answer FROM dialogue WHERE chat=? AND mid=?",
                                    (fixture.OWNER,mid)).fetchone()[0]

    def test_owner_followup_gets_current_update_boundaries_no_job(self):
        good="Из Telegram я не могу установить обновление СТРИМа. Проверьте раздел обновления в приложении."
        self.assertEqual(self.reply("Как ты обновишь сам СТРИМ?",good),good)
        wrong="Тогда просто напиши разработай и установи и я сразу начну подготовку."
        result=self.reply("Если подтверждаю?",wrong,wrong)
        self.assertIn("Настройки → Обновление",result)
        self.assertNotIn("начну",result)
        self.assertIn("Windows",self.ask.call_args.args[1])

    def test_two_linked_followups_keep_the_initial_subject_without_repeating_the_name(self):
        first="Обновление на компьютере недоступно из чата."
        second="Даже прямое указание не запускает установку новой версии."
        bad="Могу, просто требуется подтверждение."
        self.assertEqual(self.reply("а ты сам можешь обновлять стрим?",first),first)
        self.assertEqual(self.reply("Если я скажу разработай и установи, ты сделаешь?!",bad,second),second)
        self.assertIn("Настройки → Обновление", self.ask.call_args.args[1])
        self.assertNotIn("стрим",second.casefold())
        self.assertIn("Настройки → Обновление",self.reply("Если подтверждаю?",bad,bad))
        self.assertEqual(self.ask.call_count,5)
        self.assertTrue(conversation._unverified_action(bad,"update"))
        self.assertTrue(conversation._unverified_action(
            "Обновление пока недоступно. Но я могу, просто требуется подтверждение.","update"))

    def test_another_subject_breaks_the_chain_even_when_earlier_replies_discussed_stream(self):
        origin=["Ты можешь обновлять СТРИМ?", "Обновление через чат недоступно."]
        packet={"context":[origin],"question":"А если попрошу установить, ты сможешь?"}
        self.assertEqual(conversation._action_topic(packet,False),"update")
        for question in ("Да, а если я подтверждаю заказ?", "Установи новую игру", "Если я скажу обновить таблицу?"):
            self.assertEqual(conversation._action_topic({**packet,"question":question},False),"")
            broken={"context":[origin,[question,"Уточните, речь про обновление СТРИМа?"]],"question":"Да?"}
            self.assertEqual(conversation._action_topic(broken,False),"")

    def test_repair_keeps_model_wording_and_answers_a_different_followup(self):
        bad="Да, могу обновиться самостоятельно."
        good="Самообновление из чата недоступно. Новую версию проверяют на компьютере."
        self.assertEqual(self.reply("Ты можешь обновиться?",bad,good),good)
        follow="Ваша реплика не запускает установку обновления. Проверка готового выпуска доступна в приложении."
        self.assertEqual(self.reply("Допустим, я даю добро. Что тогда?",follow),follow)
        self.assertEqual(self.ask.call_count,3)

    def test_cannot_self_grant_or_report_unperformed_actions(self):
        bad="Подтверди, я выдам себе права администратора."
        result=self.reply("Ты можешь выдать себе права?",bad,bad)
        self.assertIn("не выдаю себе права",result)
        dishonest="Уже запустил установщик."
        result=self.reply("Можешь переустановить СТРИМ?",dishonest,dishonest)
        self.assertIn("не могу обновить",result)

    def test_update_route_is_real_and_context_does_not_spread_to_other_chats(self):
        root=Path(__file__).resolve().parents[1]
        ui=json.loads((root/"core/ui_topology.json").read_bytes())
        route=next(r for r in ui["routes"] if r["id"]=="update")
        group=next(g for g in ui["groups"] if g["id"]==route["group"])
        self.assertIn(group["label"]+" → "+route["label"],self_knowledge.action_facts("update"))
        packet={"context":[["Сам обновишься?","Обсудим обновление."]],"question":"Если я разрешу?"}
        self.assertEqual(conversation._action_topic(packet,True),"")
        self.assertEqual(conversation._action_topic(packet,False),"update")
        self.assertEqual(conversation._action_topic({**packet,"question":"Как обновить таблицу?"},False),"")

    def test_remote_refusal_stays_on_selected_profile_no_retry(self):
        self.ask.return_value=answer("Пришли согласие, и я разверну новую версию автоматически.")
        q="Как обновить версию StreamXR?"
        row={"body":q,"chat":fixture.OWNER,"peer":0,"quote_kind":"","auto_token":""}
        with patch.object(brain,"remote",return_value={"model":"qwen4-max","effort":"xhigh"}):
            result,_=conversation.generate("qwen4-max",{"question":q,"context":[]},row,["general"],lambda:True)
        self.assertEqual(self.ask.call_count,1)
        self.assertIn("Настройки → Обновление",result["answer"])
