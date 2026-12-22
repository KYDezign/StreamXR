"""Изолированная проверка маршрутизации групп без обращений в Telegram и ядро."""
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from streamxr.roy import group
from streamxr.roy.bot import Roy
from streamxr.roy.core import CoreError


OWNER = 305
BOT = 879
CHAT = -100555
NAME = "ExampleRoyBot"
TITLE = "Рабочая группа"


class GroupTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.now = 1_800_000_000
        self.bot = Roy(Path(tmp.name) / "roy.sqlite", Mock(), Mock(), BOT, clock=lambda: self.now)
        self.addCleanup(self.bot.db.close)
        self.bot.route = Mock()
        self.bot.group_notice = Mock()
        with self.bot.db:
            self.bot.put("owner", OWNER)
            self.bot.put("username", NAME)

    def send(self, text="", *, user=OWNER, chat=CHAT, kind="supergroup", bot=False,
             date=None, **extra):
        data = {"text": text, "from": {"id": user, "is_bot": bot},
                "date": self.now if date is None else date,
                "chat": {"id": chat, "type": kind, "title": TITLE}, **extra}
        with self.bot.db:
            return group.route(self.bot, {"message": data})

    def personal(self, text, **fields):
        return self.send(text, kind="private", chat=OWNER, **fields)

    def member(self, *, new="member", old="left", user=OWNER, title=TITLE, chat=CHAT,
               bot_id=BOT, date=None, **extra):
        target = {"id": bot_id, "is_bot": True}
        data = {"date": self.now if date is None else date,
                "chat": {"id": chat, "type": "group", "title": title},
                "from": {"id": user, "is_bot": False},
                "old_chat_member": {"user": target, "status": old},
                "new_chat_member": {"user": target, "status": new}, **extra}
        with self.bot.db:
            return group.route(self.bot, {"my_chat_member": data})

    def expect(self, title=TITLE):
        with self.bot.db:
            return group.expect(self.bot, title)

    def invite(self):
        self.assertTrue(self.personal("/bind"))
        row = self.bot.db.execute("SELECT owner,body FROM outbox ORDER BY id DESC LIMIT 1").fetchone()
        self.assertEqual(row["owner"], OWNER)
        command = re.search(r"/bind@" + NAME + r" [A-Za-z0-9_-]{24}", row["body"])
        self.assertIsNotNone(command)
        self.assertFalse(command[0].split()[1] in self.bot.get("group_code"))
        return command[0]

    def linked(self):
        command = self.invite()
        self.assertTrue(self.send(command))
        self.assertEqual(self.bot.get("group"), str(CHAT))
        self.bot.group_notice.reset_mock()
        return command

    def test_private_messages_continue_to_the_existing_router(self):
        for command in ("/start", "/status", "/goals", "/pause 1", "Проверить проект"):
            self.assertFalse(self.personal(command))
        self.assertFalse(group.route(self.bot, {"callback_query": {"data": "projects"}}))
        for fields in ({"user": 888}, {"bot": True}, {"via_bot": {}}, {"date": self.now - 999},
                       {"forward_from": {}}, {"sender_chat": {}}, {"business_connection_id": "test"}):
            self.personal("/bind", **fields)
        self.personal("/bind@OtherBot")
        self.assertFalse(self.bot.get("group_code"))
        self.assertFalse(self.bot.db.execute("SELECT 1 FROM outbox").fetchone())

    def test_invite_requires_registered_owner_and_known_username(self):
        with self.bot.db:
            self.bot.put("owner", 0)
        self.personal("/bind")
        self.assertFalse(self.bot.get("group_code"))
        self.expect()
        self.member()
        self.assertFalse(self.bot.get("group"))
        with self.bot.db:
            self.bot.put("owner", OWNER)
            self.bot.put("username", "")
        self.personal("/bind")
        self.assertFalse(self.bot.get("group_code"))

    def test_invite_is_single_use_cannot_replace_or_reopen_a_group(self):
        command = self.linked()
        self.assertFalse(self.bot.get("group_code"))
        self.send(command)
        self.send(command, chat=CHAT - 1)
        self.personal("/bind")
        self.assertFalse(self.expect("Другая группа"))
        self.assertFalse(self.bot.get("group_code"))
        self.assertEqual(self.bot.get("group"), str(CHAT))
        self.bot.group_notice.assert_not_called()
        self.personal("/unbind", user=888)
        self.send("/unbind@" + NAME)
        self.assertEqual(self.bot.get("group"), str(CHAT))
        self.personal("/unbind")
        self.send(command)
        self.assertFalse(self.bot.get("group"))

    def test_invite_rotation_expiry_and_revocation(self):
        old = self.invite()
        code = self.invite()
        self.send(old)
        self.assertFalse(self.bot.get("group"))
        self.now += 600
        self.send(code)
        self.assertFalse(self.bot.get("group"))
        code = self.invite()
        self.personal("/unbind")
        self.send(code)
        self.assertFalse(self.bot.get("group"))
        self.bot.group_notice.assert_not_called()

    def test_invite_must_be_a_new_direct_message_addressed_to_this_bot(self):
        code = self.invite()
        for fields in ({"user": 808}, {"bot": True}, {"date": self.now - 1}, {"date": self.now + 1},
                       {"via_bot": {}}, {"chat": 17}, {"kind": "channel"}, {"forward_origin": {}},
                       {"sender_chat": {}}, {"edit_date": self.now}):
            self.send(code, **fields)
        for text in (code.replace(NAME, "ElseBot"), code.replace("@" + NAME, ""), code + " text"):
            self.send(text)
        self.assertFalse(self.bot.get("group"))
        self.bot.group_notice.assert_not_called()
        self.assertTrue(self.send(code, kind="group"))
        self.assertEqual(self.bot.get("group"), str(CHAT))

    def test_exact_name_requires_an_owner_addition_of_the_right_bot(self):
        self.member()
        self.assertFalse(self.bot.get("group"))
        self.assertTrue(self.expect())
        self.assertFalse(TITLE in self.bot.get("group_title"))
        for fields in ({"user": 501}, {"title": TITLE.lower()}, {"title": TITLE + " "}, {"bot_id": 990},
                       {"old": "member", "new": "administrator"}, {"date": self.now - 1},
                       {"forward_origin": {}}, {"new": "left"}):
            self.member(**fields)
        self.assertFalse(self.bot.get("group"))
        self.member(new="administrator")
        self.assertEqual(self.bot.get("group"), str(CHAT))
        self.assertFalse(self.bot.get("group_title"))
        self.member(chat=CHAT - 1)
        self.assertEqual(self.bot.get("group"), str(CHAT))

    def test_title_and_code_authorizations_replace_each_other_and_expire(self):
        command = self.invite()
        self.expect()
        self.send(command)
        self.assertFalse(self.bot.get("group"))
        self.now += 600
        self.member()
        self.assertFalse(self.bot.get("group"))
        self.expect()
        self.invite()
        self.member()
        self.assertFalse(self.bot.get("group"))
        self.expect()
        self.personal("/unbind")
        self.member()
        self.assertFalse(self.bot.get("group"))

    def test_commands_require_owner_linked_chat_and_explicit_bot_address(self):
        self.linked()
        command = "/goal@" + NAME + " Проверь список"
        for fields in ({"user": 888}, {"bot": True}, {"chat": CHAT - 1}, {"date": self.now - 1},
                       {"forward_origin": {}}, {"forward_from_chat": {}}, {"sender_chat": {}},
                       {"via_bot": {}}, {"is_automatic_forward": True}, {"business_connection_id": "x"}):
            self.send(command, **fields)
        for text in ("Привет", "/goal Задача", "@OtherBot Задача", "/task@" + NAME + " Задача",
                     "/goals@OtherBot", "текст @" + NAME + " Задача", "/result@" + NAME + " 1"):
            self.send(text)
        self.now += 901
        self.send(command, date=self.now - 900)
        self.bot.route.assert_not_called()
        self.bot.group_notice.assert_not_called()

    def test_only_the_owner_gets_details_and_group_receipts_are_constant(self):
        self.linked()
        private = "Закрытая сводка"
        self.bot.route.side_effect = lambda text: self.bot.queue(private)
        for text, expected in [
            ("/goals@" + NAME, "/goals"), ("/goal@" + NAME + " Сверь сроки", "/goal Сверь сроки"),
            ("/pause@" + NAME + " 5", "/pause 5"), ("/resume@" + NAME + " 5", "/resume 5"),
            ("/stop@" + NAME + " 5", "/stop 5"), ("/status@" + NAME, "/status"),
            ("@" + NAME.upper() + " Проверь план\nи сроки", "/goal Проверь план\nи сроки"),
        ]:
            self.send(text)
            self.bot.route.assert_called_with(expected)
        self.assertEqual(self.bot.group_notice.call_count, 7)
        notices = {call.args for call in self.bot.group_notice.call_args_list}
        self.assertEqual(len(notices), 1)
        chat, message = notices.pop()
        self.assertEqual(chat, CHAT)
        self.assertNotIn(private, message)
        self.assertNotIn("Сверь сроки", message)
        rows = self.bot.db.execute("SELECT owner FROM outbox WHERE body=?", (private,)).fetchall()
        self.assertEqual([row["owner"] for row in rows], [OWNER] * 7)
        self.assertFalse(self.bot.api.mock_calls)

    def test_private_errors_and_leave_revocation(self):
        self.linked()
        self.bot.route.side_effect = CoreError("Внутреннее сообщение проекта")
        self.send("/status@" + NAME)
        self.assertNotIn("Внутреннее", self.bot.group_notice.call_args.args[1])
        for fields in ({"chat": CHAT - 1}, {"bot_id": BOT + 1}, {"date": self.now - 1}):
            self.member(old="member", new="left", **fields)
        self.assertEqual(self.bot.get("group"), str(CHAT))
        self.member(old="member", new="kicked", user=999)
        self.assertFalse(self.bot.get("group"))
        self.bot.route.reset_mock()
        self.send("/status@" + NAME)
        self.bot.route.assert_not_called()
        self.linked()
        self.send(user=999, left_chat_member={"id": BOT, "is_bot": True})
        self.assertFalse(self.bot.get("group"))

    def test_binding_follows_the_callers_transaction(self):
        code = self.invite()
        with self.assertRaises(RuntimeError):
            with self.bot.db:
                self.bot.put("offset", 9001)
                group.route(self.bot, {"message": {
                    "text": code, "from": {"id": OWNER, "is_bot": False}, "date": self.now,
                    "chat": {"id": CHAT, "type": "supergroup"},
                }})
                raise RuntimeError("Откат")
        self.assertFalse(self.bot.get("offset"))
        self.assertFalse(self.bot.get("group"))
        self.assertTrue(self.bot.get("group_code"))


if __name__ == "__main__":
    unittest.main()
