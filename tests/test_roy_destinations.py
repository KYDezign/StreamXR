"""Адресация повторно проверяется до транспорта. Только SQLite в памяти."""
import sqlite3
from types import SimpleNamespace
import unittest

from streamxr.roy import dialogue, escalation, rooms


class DestinationsTest(unittest.TestCase):
    def setUp(self):
        self.db = db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
            CREATE TABLE outbox(id INTEGER PRIMARY KEY,owner INTEGER,body TEXT,buttons TEXT);
            INSERT INTO meta VALUES('owner','101'),('bot','202'),('group','-41'),
                ('peer_group','-41'),('peer','303');
        """)
        db.execute("INSERT INTO meta VALUES('peer_name',?)",(escalation._PEER,))
        dialogue.install(db)
        rooms.install(db)
        db.execute("INSERT INTO roy_rooms VALUES(-42,101,'','talk',1,'other')")
        self.clock = 10000
        def get(key):
            item = db.execute("SELECT v FROM meta WHERE k=?", (key,)).fetchone()
            return item[0] if item else ""
        self.roy = SimpleNamespace(db=db,owner=101,get=get,now=lambda:self.clock)
        db.execute("""INSERT INTO dialogue(chat,mid,actor,owner,body,peer,state,stamp,answer,publish,quote_kind)
                      VALUES(303,55,303,101,'Вопрос',1,'done',10000,'Ответ',0,'peer_dm')""")

    def queue(self, target=303, mid=55, topic=0, token=""):
        return self.db.execute("""INSERT INTO outbox(owner,body,buttons,reply_mid,topic,auto_token)
                               VALUES(?,'Ответ','null',?,?,?)""",(target,mid,topic,token)).lastrowid

    def snapshot(self,key):
        return self.db.execute("SELECT * FROM outbox WHERE id=?", (key,)).fetchone()

    def test_only_tracked_real_reply_and_fresh_question(self):
        key = self.queue()
        row = self.snapshot(key)
        self.assertFalse(rooms.deliverable(self.roy,row))
        self.assertTrue(rooms.track_peer(self.db,key,303,55))
        self.assertFalse(rooms.track_peer(self.db,self.queue(),303,55))
        rooms.install(self.db)
        for clock,expected in ((9999,False),(10000,True),(10900,True),(10901,False)):
            self.clock = clock
            self.assertEqual(rooms.deliverable(self.roy,row),expected)

    def test_recheck_source_and_destination_after_queueing(self):
        key = self.queue()
        self.assertTrue(rooms.track_peer(self.db,key,303,55))
        for table, field, value in (
                ("dialogue","chat",404),("dialogue","mid",56),("dialogue","actor",101),
                ("dialogue","peer",0),("dialogue","owner",404),("dialogue","publish",1),
                ("dialogue","quote_kind",""),("dialogue","state","queued"),
                ("dialogue","answer","Другое"),("dialogue","stamp",10001),
                ("outbox","owner",101),("outbox","owner",-41),("outbox","buttons","[]"),
                ("outbox","reply_mid",56),("outbox","body","Другое"),
                ("outbox","topic",7),("outbox","auto_token","auto"),
                ("roy_rooms","nonce","changed"),("roy_rooms","mode","denied")):
            with self.subTest(table=table,field=field):
                self.db.execute("SAVEPOINT change")
                clause = " WHERE chat=-41" if table=="roy_rooms" else ""
                self.db.execute(f"UPDATE {table} SET {field}=?"+clause,(value,))
                self.assertFalse(rooms.deliverable(self.roy,self.snapshot(key)))
                self.db.execute("ROLLBACK TO change")
                self.db.execute("RELEASE change")

    def test_owner_group_and_pinned_name_remain_current(self):
        key = self.queue()
        self.assertTrue(rooms.track_peer(self.db,key,303,55))
        for field,value in (("peer_group","-42"),("group","-42"),("peer_name","other_bot"),
                            ("peer","404"),("owner","404"),("bot","303")):
            with self.subTest(field=field):
                old = self.roy.get(field)
                self.db.execute("UPDATE meta SET v=? WHERE k=?", (value,field))
                self.assertFalse(rooms.deliverable(self.roy,self.snapshot(key)))
                self.db.execute("UPDATE meta SET v=? WHERE k=?", (old,field))

    def test_deleted_id_cannot_be_reused_as_permission(self):
        key = self.queue()
        self.assertTrue(rooms.track_peer(self.db,key,303,55))
        self.db.execute("DELETE FROM outbox WHERE id=?", (key,))
        self.assertEqual(self.queue(),key)
        self.assertFalse(rooms.deliverable(self.roy,self.snapshot(key)))
        self.assertFalse(rooms.track_peer(self.db,key,303,99))
        self.db.execute("DELETE FROM dialogue")
        self.assertFalse(rooms.track_peer(self.db,key,303,55))

    def test_same_text_other_room_topic_reply_or_auto_session_is_not_same_message(self):
        key = self.queue(-41,55,7,"old")
        row = self.snapshot(key)
        rooms.track(self.db,-41,key)
        self.assertTrue(rooms.deliverable(self.roy,row))
        for field,new in (("topic",8),("reply_mid",56),("owner",-42),("owner",101),("auto_token","new")):
            with self.subTest(field=field):
                self.assertFalse(rooms.deliverable(self.roy,{**row,field:new}))
                self.db.execute(f"UPDATE outbox SET {field}=? WHERE id=?", (new,key))
                self.assertFalse(rooms.deliverable(self.roy,row))
                self.assertFalse(rooms.deliverable(self.roy,self.snapshot(key)))
                self.db.execute(f"UPDATE outbox SET {field}=? WHERE id=?", (row[field],key))
        private=self.queue(101,None)
        self.assertTrue(rooms.deliverable(self.roy,self.snapshot(private)))

    def test_legacy_group_binding_survives_install(self):
        key = self.queue(-41,55,7,"old")
        self.db.execute("DROP TABLE roy_room_outbox")
        self.db.execute("CREATE TABLE roy_room_outbox(id INTEGER PRIMARY KEY,chat INTEGER,nonce TEXT)")
        self.db.execute("INSERT INTO roy_room_outbox SELECT ?,chat,nonce FROM roy_rooms WHERE chat=-41",(key,))
        rooms.install(self.db)
        self.assertTrue(rooms.deliverable(self.roy,self.snapshot(key)))
