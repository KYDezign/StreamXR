"""Проверка нескольких групп в памяти. Без соединения с Telegram или СТРИМом."""
import json
import sqlite3
import unittest
from unittest.mock import Mock, patch

import streamxr.roy
from streamxr.roy import rooms
from streamxr.roy.bot import Roy

OWNER = 305
CHAT = -100555
OTHER = -100777


class RoomTests(unittest.TestCase):
    def setUp(self):
        self.now = 1800000000
        self.bot = Roy(":memory:", Mock(), Mock(), 879, clock=lambda:self.now)
        self.db = self.bot.db
        self.addCleanup(self.db.close)
        self.listening = self.enterContext(patch.object(streamxr.roy,"listening",Mock(),create=True))
        with self.db:
            self.bot.put("owner",OWNER)
            self.bot.put("username","ExampleRoyBot")
            rooms.install(self.db)

    def tearDown(self):
        self.bot.api.send.assert_not_called()
        self.bot.core.submit.assert_not_called()

    def connect(self, chat=CHAT, text="/roy_connect@ExampleRoyBot", **fields):
        msg = {"text":text, "from":{"id":OWNER,"is_bot":False},"date":self.now,
               "chat":{"id":chat,"type":"supergroup","title":"Общий чат"},**fields}
        with self.db, self.bot._sender(msg["from"]["id"],chat):
            return rooms.connect(self.bot,msg)

    def menu(self):
        return self.db.execute("SELECT * FROM outbox ORDER BY id DESC LIMIT 1").fetchone()

    def button(self, mode, row=None):
        data = json.loads((row or self.menu())["buttons"])
        return next(key for line in data for label,key in line if key.startswith("room:"+mode+":"))

    def click(self, data, actor=OWNER, chat=OWNER):
        with self.db, self.bot._sender(actor,chat):
            return rooms.callback(self.bot,data)

    def test_owner_confirmation_is_private_and_never_grants_project_rights(self):
        self.bot.set_permissions({"demo":"submit"})
        self.assertTrue(self.connect())
        self.assertFalse(rooms.allowed(self.db,CHAT))
        self.assertEqual(self.menu()["owner"],OWNER)
        self.assertIn("Ожидает",self.menu()["body"])
        self.assertIn(str(CHAT),self.menu()["body"])
        first = self.button("name")
        self.click(first,123,123)
        self.click(first,OWNER,CHAT)
        self.assertFalse(rooms.allowed(self.db,CHAT))
        self.click(first)
        self.assertTrue(rooms.allowed(self.db,CHAT))
        self.assertTrue(rooms.public(self.db,CHAT))
        self.assertFalse(rooms.conversation(self.db,CHAT))
        for right in ("read","submit","owner"):
            self.assertFalse(self.bot.permits(123,CHAT,"demo",right))
        self.assertEqual(self.bot.rights(), {"demo":"submit"})
        self.assertEqual(self.bot.get("group"),"")

    def test_no_candidates_from_impersonation_forward_or_wrong_bot(self):
        for sender in ({"id":OWNER,"is_bot":True},{"id":1,"is_bot":False},{"id":OWNER}):
            self.connect(**{"from":sender})
        for extra in ({"forward_date":self.now},{"via_bot":{}},{"date":self.now-120},{"sender_chat":{}}):
            self.connect(**extra)
        self.assertFalse(self.connect(text="/roy_connect@OtherRoyBot"))
        self.assertFalse(self.db.execute("SELECT * FROM roy_rooms").fetchone())
        self.assertIsNone(self.menu())

    def test_mode_change_cuts_off_old_context_and_stale_buttons(self):
        self.assertTrue(self.connect(text="Рой, подключи этот чат"))
        self.click(self.button("talk"))
        self.assertTrue(rooms.conversation(self.db,CHAT))
        prior = self.menu()
        self.now += 30
        self.click(self.button("name"))
        self.assertFalse(rooms.conversation(self.db,CHAT))
        self.assertTrue(rooms.public(self.db,CHAT))
        self.listening.forget.assert_called_once_with(self.db,CHAT)
        self.assertEqual(rooms.since(self.db,CHAT),self.now)
        self.click(self.button("denied",prior))
        self.assertTrue(rooms.allowed(self.db,CHAT))
        self.assertIn("устарела",self.menu()["body"])

    def test_revoke_cleans_only_target_including_links_into_private_chat(self):
        for chat in (CHAT,OTHER):
            self.connect(chat)
            self.click(self.button("talk"))
            self.bot.put(f"wake:{chat}:42",self.now+120)
            self.db.execute("INSERT INTO dialogue(chat,mid,body) VALUES(?,1,'пример')",(chat,))
            self.db.execute("INSERT INTO outbox(owner,body,buttons) VALUES(?,'Реплика','null')",(chat,))
        self.bot.queue("Ответ в личный чат")
        private = self.menu()
        rooms.track(self.db,CHAT,private["id"])
        outgoing = self.db.execute("SELECT * FROM outbox WHERE owner=?",(CHAT,)).fetchone()
        self.assertTrue(rooms.deliverable(self.bot,private))
        self.assertTrue(rooms.deliverable(self.bot,outgoing))
        rooms.revoke(self.bot,CHAT)
        self.assertFalse(rooms.deliverable(self.bot,private))
        self.assertFalse(rooms.deliverable(self.bot,outgoing))
        self.assertFalse(rooms.allowed(self.db,CHAT))
        self.assertTrue(rooms.conversation(self.db,OTHER))
        self.assertFalse(self.bot.get(f"wake:{CHAT}:42"))
        self.assertTrue(self.bot.get(f"wake:{OTHER}:42"))
        self.assertEqual([r[0] for r in self.db.execute("SELECT chat FROM dialogue")],[OTHER])
        self.assertFalse(rooms.legacy(self.bot,CHAT))
        self.bot.put("group",CHAT)
        self.bot.put("public_talk",CHAT)
        rooms.install(self.db)
        self.assertFalse(rooms.allowed(self.db,CHAT))
        self.bot.queue("Несвязанное сообщение")
        self.assertTrue(rooms.deliverable(self.bot,self.menu()))

    def test_legacy_migration_respects_closed_group_and_owner(self):
        self.bot.put("group",CHAT)
        self.bot.put("group_since",123)
        self.assertTrue(rooms.allowed(self.db,CHAT))
        self.assertFalse(rooms.public(self.db,CHAT))
        rooms.install(self.db)
        self.assertEqual(rooms.since(self.db,CHAT),123)
        self.assertFalse(rooms.public(self.db,CHAT))
        self.bot.put("owner",123)
        self.assertFalse(rooms.allowed(self.db,CHAT))
        self.bot.put("owner",OWNER)
        self.bot.put("peer_group",CHAT)
        self.assertTrue(rooms.migrate(self.bot,CHAT,OTHER))
        self.assertFalse(rooms.allowed(self.db,CHAT))
        self.assertTrue(rooms.allowed(self.db,OTHER))
        self.assertEqual(self.bot.get("peer_group"),str(OTHER))
        self.assertTrue(rooms.set_public(self.bot,OTHER,True))
        self.assertTrue(rooms.conversation(self.db,OTHER))
        rooms.revoke(self.bot,OTHER)
        self.assertFalse(self.bot.get("peer_group"))
        self.assertFalse(self.bot.get("group"))

    def test_old_profile_without_room_table_and_fresh_start_of_conversation(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
            INSERT INTO meta VALUES('owner','305'),('group','-100555'),('public_talk','-100555');""")
        self.assertTrue(rooms.public(db,CHAT))
        self.assertFalse(rooms.allowed(db,OTHER))
        with patch.object(rooms.time,"time",return_value=self.now):
            rooms.install(db)
        self.assertEqual(rooms.since(db,CHAT),self.now)
        self.assertTrue(rooms.conversation(db,CHAT))
        self.assertFalse(rooms.allowed(db,OTHER))

    def test_title_refresh_is_display_only_and_never_creates_permissions(self):
        self.bot.put("group",CHAT)
        rooms.install(self.db)
        rooms.command(self.bot,"/chats")
        self.assertIn("Основная группа",self.menu()["body"])
        event = {"chat":{"id":CHAT,"type":"group","title":"Пример"},"text":"Другое имя"}
        rooms.remember_title(self.bot,event)
        rooms.command(self.bot,"/chats")
        self.assertIn("Пример",self.menu()["body"])
        self.assertFalse(rooms.public(self.db,CHAT))
        rooms.remember_title(self.bot,dict(event,new_chat_title="Новое имя"))
        rooms.command(self.bot,"/chats")
        self.assertIn("Новое имя",self.menu()["body"])
        event["chat"]["id"] = OTHER
        rooms.remember_title(self.bot,event)
        self.assertFalse(rooms.allowed(self.db,OTHER))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM roy_rooms").fetchone()[0],1)

    def test_all_candidates_are_reachable_in_the_private_list(self):
        for i in range(7):
            self.connect(CHAT-i)
        self.assertTrue(rooms.command(self.bot,"/chats"))
        self.assertIn("1/2",self.menu()["body"])
        self.click(self.button("page"))
        self.assertIn("2/2",self.menu()["body"])
        self.assertFalse(rooms.command(self.bot,"/status"))
        self.assertFalse(rooms.callback(self.bot,"goals:1"))
