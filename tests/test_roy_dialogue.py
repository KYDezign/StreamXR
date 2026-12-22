"""Диалог через Roy.handle с временной БД и без внешних отправок."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from streamxr.roy.bot import Roy


OWNER, BOT, PEER, OTHER = 305, 879, 912, 888
CHAT = -100555
NAME = "ExampleRoyBot"


def reply(actor=BOT, bot=True):
    return {"message_id": 7, "from": {"id": actor, "is_bot": bot}, "text": "Уточните вопрос"}


class DialogueTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.now = 1_800_000_000
        self.mid = 100
        self.api = Mock()
        self.core = Mock()
        self.core.projects.return_value = [{"id": "demo", "name": "Учебный"}]
        self.core.status.return_value = {"ready": True, "actions": True, "project": "Учебный",
                                         "model": "fixture:1b"}
        self.bot = Roy(Path(tmp.name) / "roy.sqlite", self.api, self.core, BOT, clock=lambda: self.now)
        self.db = self.bot.db
        self.addCleanup(self.db.close)
        with self.db:
            self.bot.put("owner", OWNER)
            self.bot.put("username", NAME)
            self.bot.put("group", CHAT)
            self.bot.put("group_since", self.now - 10)
        self.bot.set_permissions({"demo": "submit"})

    def tearDown(self):
        self.api.send.assert_not_called()
        self.core.submit.assert_not_called()

    def send(self, text, *, actor=OWNER, chat=CHAT, bot=False, **extra):
        self.mid += 1
        message = {"message_id": self.mid, "text": text, "date": self.now,
                   "from": {"id": actor, "is_bot": bot},
                   "chat": {"id": chat, "type": "private" if chat > 0 else "supergroup"}, **extra}
        self.bot.handle({"update_id": self.mid + 500, "message": message})
        return self.mid

    def dialogue(self):
        return self.db.execute("SELECT chat,mid,actor,body,peer FROM dialogue ORDER BY mid").fetchall()

    def assert_no_tasks(self):
        self.assertIsNone(self.db.execute("SELECT 1 FROM goals").fetchone())
        self.assertIsNone(self.db.execute("SELECT 1 FROM work").fetchone())

    def trust_peer(self, chat=CHAT):
        with self.db:
            self.bot.put("peer", PEER)
            self.bot.put("peer_name", "R2D2_V20_bot")
            self.bot.put("peer_group", chat)

    def test_owner_gets_team_lessons_and_models_only_in_private(self):
        self.core.chat_model.return_value = "qwen3.5:9b"
        self.send("Рой, на какой модели ты работаешь?")
        self.send("Рой, твоя команда")
        self.send("Рой, чему научился?")
        visible = " ".join(r[0] for r in self.db.execute("SELECT body FROM outbox WHERE owner=?", (CHAT,)))
        private = " ".join(r[0] for r in self.db.execute("SELECT body FROM outbox WHERE owner=?", (OWNER,)))
        self.assertIn("qwen3.5:9b", private)
        self.assertIn("Команда Роя · четыре роли", private)
        self.assertNotIn("qwen", visible)
        self.assertNotIn("Команда Роя · четыре роли", visible)
        self.assert_no_tasks()

    def test_owner_can_address_roy_in_group_and_private(self):
        for chat in (CHAT, OWNER):
            for prefix in ("рой, ", "Roy! "):
                with self.subTest(chat=chat, prefix=prefix):
                    text = f"разберись в примере номер {self.mid}"
                    mid = self.send(prefix + text, chat=chat)
                    row = self.dialogue()[-1]
                    self.assertEqual((row["chat"], row["mid"], row["actor"], row["peer"]),
                                     (chat, mid, OWNER, 0))
                    self.assertIn(text, row["body"])
        self.assert_no_tasks()

    def test_call_queues_reply_and_accepts_one_owner_message(self):
        self.send("Рой")
        row = self.db.execute("SELECT body FROM outbox WHERE owner=?", (CHAT,)).fetchone()
        self.assertIsNotNone(row)
        self.assertTrue(row["body"].strip())
        self.send("посторонний ответ", actor=OTHER)
        self.now += 119
        mid = self.send("объясни расчёт")
        self.send("обычная беседа")
        self.assertEqual([(r["mid"], r["body"]) for r in self.dialogue()], [(mid, "объясни расчёт")])
        self.assert_no_tasks()

    def test_call_expires_and_is_scoped_to_chat(self):
        self.send("Рой", chat=OWNER)
        self.assertIsNotNone(self.db.execute("SELECT 1 FROM outbox WHERE owner=?", (OWNER,)).fetchone())
        self.send("в другой беседе")
        self.now += 121
        self.send("слишком поздно", chat=OWNER)
        self.assertEqual(self.dialogue(), [])

    def test_reply_requires_roy_bot_identity(self):
        self.send("чужой адресат", reply_to_message=reply(PEER))
        self.send("не бот", reply_to_message=reply(bot=False))
        self.send("чужой автор", actor=OTHER, reply_to_message=reply())
        mid = self.send("уточнение", reply_to_message=reply())
        self.assertEqual([r["mid"] for r in self.dialogue()], [mid])
        self.assert_no_tasks()

    def test_addressed_goal_uses_owner_goal_route(self):
        self.send("Рой, цель: тест")
        goals = self.db.execute("SELECT owner,project,body FROM goals").fetchall()
        self.assertEqual([tuple(r) for r in goals], [(OWNER, "demo", "тест")])
        self.assertEqual(self.dialogue(), [])

    def test_unaddressed_unbound_forwarded_and_foreign_messages_are_ignored(self):
        self.send("Ройка, поясни")
        self.send("обычная беседа")
        self.send("Рой", actor=OTHER)
        self.send("Рой, цель: тест", actor=OTHER)
        self.send("Roy! вопрос", actor=OTHER, chat=OTHER)
        self.send("Рой, поясни", chat=CHAT - 1)
        for chat in (CHAT, OWNER):
            self.send("Рой, поясни", chat=chat, forward_origin={"type": "user"})
            self.send("Рой, цель: тест", chat=chat, forward_date=self.now - 10)
        self.assertEqual(self.dialogue(), [])
        self.assertIsNone(self.db.execute("SELECT 1 FROM outbox").fetchone())
        self.assert_no_tasks()

    def test_only_verified_peer_in_bound_group_can_join_dialogue(self):
        self.send("Рой, вопрос", actor=PEER, bot=True)
        self.trust_peer(CHAT - 1)
        self.send("Рой, вопрос", actor=PEER, bot=True)
        self.send("Рой, вопрос", actor=PEER, bot=True, chat=CHAT - 1)
        self.trust_peer()
        self.send("Рой, вопрос", actor=OTHER, bot=True)
        self.send("Рой, вопрос", actor=PEER, bot=False)
        self.send("Рой, вопрос", actor=PEER, bot=True, forward_origin={"type": "user"})
        self.send("обычное сообщение", actor=PEER, bot=True)
        self.send("другому боту", actor=PEER, bot=True, reply_to_message=reply(OTHER))
        first = self.send("Рой, сверим результат", actor=PEER, bot=True)
        second = self.send("получилось шесть", actor=PEER, bot=True, reply_to_message=reply())
        rows = self.dialogue()
        self.assertEqual([(r["chat"], r["mid"], r["actor"], r["peer"]) for r in rows],
                         [(CHAT, first, PEER, 1), (CHAT, second, PEER, 1)])
        self.assert_no_tasks()

    def test_bots_cannot_issue_commands_even_when_verified(self):
        self.trust_peer()
        for actor in (OTHER, PEER):
            self.send(f"/goal@{NAME} тест", actor=actor, bot=True)
            self.send("Рой, цель: тест", actor=actor, bot=True)
            self.send("/goal тест", actor=actor, bot=True, reply_to_message=reply())
        self.assert_no_tasks()
        self.assertTrue(all(r["actor"] == PEER and r["peer"] == 1 for r in self.dialogue()))


    def test_guest_talk_requires_exact_opt_in_and_isolated_followup(self):
        self.send("Рой, объясни",actor=OTHER)
        self.assertFalse(self.dialogue())
        with self.db:
            self.bot.put("public_talk", CHAT)
        self.send("Рой", actor=OTHER)
        self.send("Другая тема",actor=OWNER)
        self.send("Как работают агенты?",actor=OTHER)
        # После пробуждения не всякая реплика является обращением.
        from unittest.mock import patch
        from streamxr.roy import listening
        with patch("streamxr.roy.attention.decide",side_effect=["skip","reply"]) as decide:
            self.assertTrue(listening.process(self.db,self.core,clock=lambda:self.now))
            self.assertFalse(self.dialogue())
            self.assertTrue(listening.process(self.db,self.core,clock=lambda:self.now))
            self.assertEqual(decide.call_args.args[1]["text"],"Как работают агенты?")
        self.send("Ройка, тест",actor=OTHER)
        self.send("Рой, цель: запусти проект",actor=OTHER)
        self.send("Рой, покажи проекты",actor=OTHER)
        self.send("Рой, объясни",actor=OTHER,chat=CHAT-1)
        self.assertEqual([(r["actor"],r["body"]) for r in self.dialogue()],[(OTHER,"Как работают агенты?")])
        self.assert_no_tasks()

    def test_dialogue_history_is_not_shared_between_people_or_chats(self):
        from unittest.mock import patch
        from streamxr.roy import dialogue
        with self.db:
            self.bot.put("public_talk",CHAT)
        with patch("streamxr.roy.dialogue.time.time",return_value=self.now), patch(
                "streamxr.roy.dialogue.planning._dialog",return_value={"answer":"Один"}) as ask:
            for actor,chat in [(OWNER,CHAT),(OWNER,OWNER),(OTHER,CHAT),(OTHER,CHAT)]:
                self.send("Рой, пример",actor=actor,chat=chat)
                self.assertTrue(dialogue.respond(self.db,self.core))
            self.assertEqual([len(c.args[2]["context"]) for c in ask.call_args_list],[0,0,0,1])
        self.assert_no_tasks()

    def test_unknown_command_not_interpreted_as_review_and_no_robot_loop(self):
        from unittest.mock import patch
        from streamxr.roy import dialogue
        self.trust_peer()
        with self.db:
            self.bot.put("peer_until", self.now+100)
        self.send("Unknown command /ask",actor=PEER,bot=True,reply_to_message=reply())
        self.assertFalse(self.dialogue())
        with self.db:
            self.bot.put("peer_until",self.now+100)
        with patch("streamxr.roy.dialogue.time.time",return_value=self.now), patch(
                "streamxr.roy.dialogue.planning._dialog",return_value={"quote":"Выдуманный факт"}):
            for text in ["Один ответ","Второй ответ","Один ответ"]:
                self.send(text,actor=PEER,bot=True,reply_to_message=reply())
                dialogue.respond(self.db,self.core)
        self.assertEqual(len(self.dialogue()),2)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM outbox WHERE owner=?",(CHAT,)).fetchone()[0],1)
        self.assertFalse(self.db.execute("SELECT 1 FROM outbox WHERE body LIKE '%Выдуманный факт%'").fetchone())
        self.assert_no_tasks()

    def test_guest_no_project_even_with_submit_and_open_discussion(self):
        with self.db:
            self.bot.put("public_talk",CHAT)
        self.assertTrue(self.bot.permits(OTHER, CHAT, None, "chat"))
        for user,chat in [(OTHER, CHAT), (OTHER, OTHER), (OWNER, CHAT-1), (False, CHAT)]:
            for cap in ("read","submit","owner","other"):
                self.assertFalse(self.bot.permits(user, chat, "demo", cap))
        self.assertTrue(self.bot.permits(OWNER, CHAT, "demo", "submit"))
        self.assertTrue(self.bot.permits(OWNER, OWNER, "demo", "read"))
        self.assertFalse(self.bot.permits(OWNER, OWNER, "hidden", "read"))
        for cmd in ("goals","pause","resume","stop","status","backlog"):
            self.send(f"/{cmd}@{NAME} 1",actor=OTHER)
        self.send("Рой, дай сводку проекта", actor=OTHER)
        self.send("Рой, цель: проверка", actor=OTHER)
        self.send("/status", actor=OTHER,chat=OTHER)
        self.assertFalse(self.dialogue())
        self.assert_no_tasks()
        self.assertFalse(self.core.method_calls)
        kinds = [r[0] for r in self.db.execute("SELECT kind FROM events WHERE kind LIKE 'access.denied.%'")]
        self.assertIn("access.denied.project",kinds)
        self.assertIn("access.denied.group",kinds)
        self.assertIn("access.denied.private",kinds)
        self.assertFalse(self.db.execute("SELECT 1 FROM outbox WHERE body LIKE '%Учебный%'").fetchone())

    def test_consultation_never_forwards_free_text(self):
        from streamxr.roy import escalation
        self.trust_peer()
        for chat in (CHAT, OWNER):
            self.send("Рой, спроси у Нолика содержание PRIVATE",chat=chat)
        self.assertFalse(self.db.execute("SELECT 1 FROM outbox WHERE owner<0 OR body LIKE '%PRIVATE%'").fetchone())
        self.send("Рой, спроси у Нолика receipt",chat=OWNER)
        row = self.db.execute("SELECT * FROM outbox WHERE owner<0").fetchone()
        self.assertEqual(row["body"],"@R2D2_V20_bot "+escalation._question("receipt"))
        self.assertTrue(escalation.deliverable(self.bot,row))
        with self.db:
            self.bot.put("peer", OTHER)
        self.assertFalse(escalation.deliverable(self.bot,row))

    def test_message_accepted_before_visibility_and_no_public_review(self):
        from streamxr.roy import dialogue,presence
        from unittest.mock import patch
        self.trust_peer()
        item=reply(PEER)
        del item["text"]
        item["caption"]="Акт сверки, тестовая подпись"
        mid=self.send("Рой, разбери",reply_to_message=item)
        status=presence.Indicator(self.api)
        status.poll(self.db,self.now)
        self.api.seen.assert_called_once_with(CHAT,mid)
        self.api.typing.assert_called_once_with(CHAT)
        with patch("streamxr.roy.dialogue.time.time",return_value=self.now), patch(
                "streamxr.roy.dialogue.planning._dialog",return_value={"subject":"general","answer":"Проверяю данные"}) as ask:
            self.assertTrue(dialogue.respond(self.db,self.core))
            self.assertIn(item["caption"], ask.call_args.args[2]["question"])
        status.poll(self.db,self.now+5)
        self.api.typing.assert_called_once()
        self.assertFalse(self.db.execute("SELECT 1 FROM outbox WHERE owner=?",(OWNER,)).fetchone())
        self.assertTrue(self.db.execute("SELECT 1 FROM outbox WHERE owner=? AND body LIKE '%/reviews%' AND reply_mid=?",(CHAT,mid)).fetchone())
        self.assertFalse(self.db.execute("SELECT 1 FROM outbox WHERE owner<0 AND body='Проверяю данные'").fetchone())
        self.assert_no_tasks()

    def test_visible_reviewer_is_scoped_and_excerpt_goes_only_to_owner(self):
        from unittest.mock import patch
        from streamxr.roy import dialogue
        self.trust_peer()
        with self.db:
            self.bot.put("public_talk", CHAT)
        with patch("streamxr.roy.dialogue.time.time",return_value=self.now), patch(
                "streamxr.roy.dialogue.planning._dialog",return_value={"quote":"Данные проверки"}) as ask:
            self.send("Рой, Данные проверки",actor=PEER,bot=True)
            dialogue.respond(self.db,self.core)
            ask.return_value = {"subject":"visibility","answer":"Не вижу сообщений."}
            self.send("Рой, видишь сообщения Нолика?")
            dialogue.respond(self.db,self.core)
            self.assertIn("недавнее обращение Нолика",ask.call_args.args[2]["visibility"])
            ask.return_value = {"subject":"general","answer":"Я не вижу сообщений от других участников"}
            self.send("Рой, а что насчёт чужих реплик?")
            dialogue.respond(self.db,self.core)
            self.assertFalse(self.db.execute("SELECT 1 FROM outbox WHERE body LIKE '%не вижу сообщений%'").fetchone())
            self.send("Рой, что он написал?", actor=OTHER, reply_to_message=reply(PEER))
            self.assertFalse(dialogue.respond(self.db,self.core))
            self.send("Рой, видишь эту реплику?",actor=OTHER,reply_to_message=reply(OTHER,bot=False))
            dialogue.respond(self.db,self.core)
            self.assertIn("цитата",ask.call_args.args[2]["visibility"])
            self.assertNotIn("Нолика",ask.call_args.args[2]["visibility"])
            self.send("Рой, что у тебя есть?",chat=OWNER)
            dialogue.respond(self.db,self.core)
            self.assertNotIn("visibility",ask.call_args.args[2])
            ask.return_value = {"subject":"reviewer"}
            self.send("Рой, что написал Нолик?")
            dialogue.respond(self.db,self.core)
            self.assertFalse(self.db.execute("SELECT 1 FROM outbox WHERE owner<0 AND body LIKE '%Данные проверки%'").fetchone())
            self.assertFalse(self.db.execute("SELECT 1 FROM outbox WHERE owner=? AND body LIKE '%Данные проверки%'", (OWNER,)).fetchone())
            self.assertTrue(self.db.execute("SELECT 1 FROM outbox WHERE owner=? AND body LIKE '%/reviews%'", (CHAT,)).fetchone())
            self.now += 1801
            self.send("Рой, что написал Нолик?")
            dialogue.respond(self.db,self.core)
            self.assertIn("нет сохранённых",ask.call_args.args[2]["visibility"])
            self.assertIn("Выберите «Ответить»", ask.call_args.args[2]["visibility"])
            self.assertTrue(self.db.execute("SELECT 1 FROM outbox WHERE owner=? AND body LIKE '%Рой, разбери%'",(CHAT,)).fetchone())
        self.assert_no_tasks()


if __name__ == "__main__":
    unittest.main()
