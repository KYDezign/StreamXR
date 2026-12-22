"""Проверка запросов и ответов Telegram без выхода в сеть."""

import io
import json
import ssl
import traceback
import unittest
from unittest.mock import patch

from streamxr.roy import transport


_TEST_KEY = "42:fixture_only-X"
_BOT = {"id": 42, "is_bot": True, "username": "fixture_bot"}


class Reply(io.BytesIO):
    def __init__(self, value, status=200, retry=""):
        super().__init__(value if isinstance(value, bytes) else json.dumps(value).encode())
        self.status = status
        self.retry = retry

    def getheader(self, name, default=""):
        return self.retry if name == "Retry-After" else default


class TelegramTransport(unittest.TestCase):
    def setUp(self):
        factory = patch.object(transport, "HTTPSConnection")
        self.connect = factory.start()
        self.addCleanup(factory.stop)
        self.conn = self.connect.return_value
        self.bot = transport.Telegram(_TEST_KEY)

    def reply(self, result):
        self.conn.getresponse.return_value = Reply({"ok": True, "result": result})

    def payload(self, method):
        verb, path, body, headers = self.conn.request.call_args.args
        self.assertEqual((verb, path), ("POST", f"/bot{_TEST_KEY}/{method}"))
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertNotIn(_TEST_KEY.encode(), body)
        return json.loads(body)

    def test_tls_and_identity(self):
        self.reply(_BOT)
        self.assertEqual(self.bot.me(), _BOT)
        self.assertEqual(self.payload("getMe"), {})
        self.assertEqual(self.connect.call_args.args, ("api.telegram.org",))
        ctx = self.connect.call_args.kwargs["context"]
        self.assertTrue(ctx.check_hostname)
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.conn.set_debuglevel.assert_called_once_with(0)
        self.conn.close.assert_called_once()
        self.assertNotIn(_TEST_KEY, repr(self.bot))

    def test_webhook_exposes_presence_and_queue_only(self):
        for url in ("", "https://example.invalid/" + _TEST_KEY):
            self.reply({"url": url, "pending_update_count": 8, "last_error_message": _TEST_KEY})
            result = self.bot.webhook()
            self.assertEqual(self.payload("getWebhookInfo"), {})
            self.assertEqual(bool(result["url"]), bool(url))
            self.assertEqual(result["pending_update_count"], 8)
            self.assertNotIn(_TEST_KEY, str(result))
        self.assertEqual(self.conn.request.call_count, 2)

    def test_private_commands(self):
        self.reply(True)
        self.assertIsNone(self.bot.commands())
        payload = self.payload("setMyCommands")
        self.assertEqual(payload["scope"], {"type": "all_private_chats"})
        self.assertEqual([x["command"] for x in payload["commands"]],
                         "start help goal goals team models lessons pause resume stop status projects backlog tasks ask task result cancel".split())
        self.assertTrue(all(x["description"] for x in payload["commands"]))

    def test_chat_management_is_only_advertised_in_owner_private_chat(self):
        self.reply(True)
        self.bot.commands(owner_id=1234567890123)
        payload = self.payload("setMyCommands")
        self.assertEqual(payload["scope"], {"type": "chat", "chat_id": 1234567890123})
        self.assertEqual([x["command"] for x in payload["commands"]], [*transport._COMMANDS, "reviews", "skills", "brain", "chats"])
        self.assertNotIn("roy_connect", [x["command"] for x in payload["commands"]])
        self.reply(True)
        self.bot.commands()
        self.assertNotIn("chats", [x["command"] for x in self.payload("setMyCommands")["commands"]])

    def test_group_or_invalid_owner_cannot_receive_private_menu(self):
        for bad in (-1001234567890, 0, False, True, 2**52, "123", 123.0):
            with self.assertRaises(transport.TransportError):
                self.bot.commands(owner_id=bad)
        self.connect.assert_not_called()

    def test_long_poll_only_needed_events_and_cursor_for_older_events(self):
        events = [{"update_id": 41, "message": {"text": "проверка"}},
                  {"update_id": 42, "callback_query": {"id": "button"}}]
        self.reply(events + [{"update_id": 43, "edited_message": {"text": "skip"}}])
        self.assertEqual(self.bot.updates(41), events + [{"update_id": 43, "edited_message": {"text": "skip"}}])
        self.assertEqual(self.payload("getUpdates"), {
            "offset": 41, "timeout": 20, "allowed_updates": ["message", "callback_query", "my_chat_member", "edited_message"],
        })
        self.assertGreater(self.connect.call_args.kwargs["timeout"], 20)
        self.reply([])
        self.assertEqual(self.bot.updates(44, 0), [])
        self.assertEqual(self.payload("getUpdates")["timeout"], 0)

    def test_protected_plain_text_and_inline_keyboard(self):
        self.reply({"message_id": 91})
        text = "<b>без форматирования</b> <&>"
        keys = [[("Да", "yes"), ("Нет", "no")], [("Назад", "я" * 32)]]
        self.assertEqual(self.bot.send(42, text, keys), 91)
        self.assertEqual(self.payload("sendMessage"), {
            "chat_id": 42, "text": text, "protect_content": True,
            "link_preview_options": {"is_disabled": True},
            "reply_markup": {"inline_keyboard": [
                [{"text": "Да", "callback_data": "yes"}, {"text": "Нет", "callback_data": "no"}],
                [{"text": "Назад", "callback_data": "я" * 32}],
            ]},
        })
        self.reply({"message_id": 92})
        self.bot.send(42, "Ответ")
        self.assertNotIn("reply_markup", self.payload("sendMessage"))

    def test_forum_reply_and_typing_keep_destination(self):
        chat = -1001234567890
        self.reply(True)
        self.assertTrue(self.bot.typing(chat, thread_id=28))
        self.assertEqual(self.payload("sendChatAction"), {
            "chat_id": chat, "message_thread_id": 28, "action": "typing",
        })
        self.reply({"message_id": 94})
        self.assertEqual(self.bot.send(chat, "Ответ", [[("Да", "yes")]], thread_id=28, reply_to=91), 94)
        self.assertEqual(self.payload("sendMessage"), {
            "chat_id": chat, "message_thread_id": 28, "text": "Ответ", "protect_content": True,
            "link_preview_options": {"is_disabled": True},
            "reply_parameters": {"message_id": 91, "allow_sending_without_reply": False},
            "reply_markup": {"inline_keyboard": [[{"text": "Да", "callback_data": "yes"}]]},
        })

    def test_thread_and_reply_are_independent(self):
        self.reply(True)
        self.bot.typing(123)
        self.assertEqual(self.payload("sendChatAction"), {"chat_id": 123, "action": "typing"})
        self.reply({"message_id": 16})
        self.bot.send(-42, "В тему", thread_id=14)
        self.assertNotIn("reply_parameters", self.payload("sendMessage"))
        self.reply({"message_id": 17})
        self.bot.send(-42, "В ответ", reply_to=16)
        payload = self.payload("sendMessage")
        self.assertNotIn("message_thread_id", payload)
        self.assertEqual(payload["reply_parameters"], {"message_id": 16, "allow_sending_without_reply": False})

    def test_missing_source_or_topic_must_not_fall_back_to_public_post(self):
        self.conn.getresponse.return_value = Reply({"ok": False, "error_code": 400}, 400)
        with self.assertRaises(transport.TransportError) as error:
            self.bot.send(-42, "Ответ", thread_id=23, reply_to=90)
        self.assertEqual(error.exception.code, 400)
        self.conn.request.assert_called_once()
        self.assertFalse(self.payload("sendMessage")["reply_parameters"]["allow_sending_without_reply"])

    def test_bad_thread_or_parent_never_reaches_network(self):
        for bad in (False, True, 0, -1, 2**31, 1.5, "12", {}, {"message_id": 12, "chat_id": -10}):
            with self.subTest(value=bad):
                with self.assertRaises(transport.TransportError):
                    self.bot.typing(-42, thread_id=bad)
                with self.assertRaises(transport.TransportError):
                    self.bot.send(-42, "Ответ", thread_id=bad)
                with self.assertRaises(transport.TransportError):
                    self.bot.send(-42, "Ответ", reply_to=bad)
        self.connect.assert_not_called()

    def test_callback_acknowledgement(self):
        self.reply(True)
        self.assertIsNone(self.bot.answer("a1"))
        self.assertEqual(self.payload("answerCallbackQuery"), {"callback_query_id": "a1"})
        self.reply(True)
        self.bot.answer("a2", "Принято")
        self.assertEqual(self.payload("answerCallbackQuery"), {"callback_query_id": "a2", "text": "Принято"})

    def test_invalid_args_never_reach_network(self):
        for call in [lambda: transport.Telegram(_TEST_KEY + "/other"),
                     lambda: self.bot.updates(-1), lambda: self.bot.updates(0, -3),
                     lambda: self.bot.send(4, "x" * 4097), lambda: self.bot.answer("a", "x" * 201),
                     lambda: self.bot.send(4, "x", [[("a", "я" * 33)]]),
                     lambda: self.bot.send(4, "x", [[("a", "")]])]:
            with self.assertRaises(transport.TransportError):
                call()
        self.connect.assert_not_called()

    def test_http_and_api_errors_redact_message_and_keep_backoff(self):
        for status, code, retry, header in [(429, 429, 15, "1"), (200, 409, 0, ""),
                                             (401, 401, 0, ""), (200, 429, 7, "")]:
            body = {"ok": False, "description": _TEST_KEY, "error_code": code, "parameters": {"retry_after": retry}}
            self.conn.getresponse.return_value = Reply(body, status, header)
            with self.assertRaises(transport.TransportError) as err:
                self.bot.me()
            self.assertEqual((err.exception.code, err.exception.retry_after), (code, retry))
            self.assertNotIn(_TEST_KEY, repr(err.exception))
        self.conn.getresponse.return_value = Reply(_TEST_KEY.encode(), 429, "17")
        with self.assertRaises(transport.TransportError) as err:
            self.bot.me()
        self.assertEqual((err.exception.code, err.exception.retry_after), (429, 17))

    def test_redirect_is_never_followed(self):
        self.conn.getresponse.return_value = Reply({"ok": True, "result": _BOT}, 307)
        with self.assertRaises(transport.TransportError) as err:
            self.bot.me()
        self.assertEqual(err.exception.code, 307)
        self.conn.request.assert_called_once()
        self.conn.close.assert_called_once()

    def test_network_errors_have_no_context_or_secret_and_no_retry(self):
        for typ, code in [(TimeoutError, 408), (ssl.SSLError, 0), (transport.HTTPException, 0)]:
            self.conn.request.side_effect = typ(_TEST_KEY)
            try:
                self.bot.send(1, "Тест")
            except transport.TransportError as err:
                self.assertEqual((err.code, err.retry_after), (code, 0))
                self.assertIsNone(err.__context__)
                self.assertNotIn(_TEST_KEY, traceback.format_exc())
            else:
                self.fail("Ожидалась ошибка транспорта")
        self.assertEqual(self.conn.request.call_count, 3)
        self.assertEqual(self.conn.close.call_count, 3)

    def test_invalid_responses_are_rejected(self):
        for body in (b"", b"\xff", b"[]", {"ok": 1, "result": _BOT}, {"ok": True}, {"ok": True, "result": {}}):
            self.conn.getresponse.return_value = Reply(body)
            with self.assertRaises(transport.TransportError) as err:
                self.bot.me()
            self.assertEqual(err.exception.code, 502)
        with patch.object(transport, "_MAX_RESPONSE", 30):
            self.reply(_BOT)
            with self.assertRaises(transport.TransportError):
                self.bot.me()
        for call in (lambda: self.bot.updates(0), lambda: self.bot.send(5, "ok"), self.bot.webhook, self.bot.commands):
            self.reply(False)
            with self.assertRaises(transport.TransportError):
                call()


if __name__ == "__main__":
    unittest.main()
