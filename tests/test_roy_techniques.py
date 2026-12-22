"""Локальное обучение на вымышленных источниках, без сетевых запросов."""
from hashlib import sha256
import re
import sqlite3
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import room_history, rooms, techniques


_OWNER = 101
_CHAT = -501
_HOST = "journal.example.org"
_ROWS = [{"url": "https://other.example.org/start"},
         {"url": "https://journal.example.org/third"},
         {"url": "https://www.journal.example.org/fourth"}]


def digest(n):
    return sha256(f"Текст страницы номер {n}".encode()).hexdigest()


class Techniques(TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
            INSERT INTO meta VALUES('owner','101');
            CREATE TABLE dialogue(chat, owner, topic, mid, actor, body, answer, stamp, state, publish, peer);
            CREATE TABLE outbox(owner, topic, reply_mid, body);
        """)
        rooms.install(self.db)
        techniques.install(self.db)
        self.db.execute("INSERT INTO roy_rooms VALUES(?,?,'Группа','talk',0,'nonce')", (_CHAT,_OWNER))
        self.db.commit()

    def turn(self, chat=_OWNER, topic=0, owner=_OWNER):
        return techniques.Learning(self.db, dict(owner=owner, chat=chat, topic=topic))

    def prove(self, n, *, turn=None, query=None, url=None, action="search", quote=None,
              page=None, commit=True):
        learner = self.turn() if turn is None else turn
        learner.proof(action, query or f"телескоп серия{n}",
                      url or f"https://{_HOST}/article-{n}", digest(n) if page is None else page,
                      quote or f"Наблюдения приведены в таблице исследования номер {n}.")
        if commit:
            with self.db:
                learner.commit()
        return learner

    def trials(self):
        return self.db.execute("SELECT COUNT(*) FROM roy_trials").fetchone()[0]

    def test_candidate_two_tasks_same_topic_and_stable_order_without_new_urls(self):
        first = self.prove(1,commit=False)
        self.assertEqual(self.trials(),0)
        first.commit()
        self.assertIn("кандидат",techniques.menu(self.db,_OWNER,""))
        self.assertEqual(self.turn().rank("search","телескоп",_ROWS),_ROWS)
        self.prove(2)
        techniques.install(self.db)
        turn = self.turn()
        for _ in range(2):
            self.assertEqual(turn.rank("search","телескоп объектив",_ROWS),_ROWS[1:]+_ROWS[:1])
        turn.commit()
        turn.commit()
        menu = techniques.menu(self.db,_OWNER,"")
        self.assertIn("действует для общей темы",menu)
        self.assertIn("применений 1",menu)
        self.assertEqual(self.turn().rank("search","объектив",_ROWS),_ROWS)

    def test_duplicate_query_path_body_or_quote_cannot_confirm_method(self):
        self.prove(1)
        self.prove(2,query="серия1 ТЕЛЕСКОП")
        self.prove(3,url=f"https://www.{_HOST}/article-1/?ref=3#page")
        self.prove(4,page=digest(1))
        self.prove(5,quote="Наблюдения приведены в таблице исследования номер 1.")
        self.prove(6,quote="НАБЛЮДЕНИЯ   приведены в таблице исследования номер 1!")
        self.assertEqual(self.trials(),1)
        self.assertEqual(self.turn().rank("search","телескоп",_ROWS),_ROWS)
        self.prove(7)
        self.assertEqual(self.trials(),2)

    def test_two_unrelated_trials_never_combine_for_a_mixed_query(self):
        self.prove(1,query="звезда расстояние")
        self.prove(2,query="мореплавание шторм")
        self.assertIn("кандидат",techniques.menu(self.db,_OWNER,""))
        self.assertEqual(self.turn().rank("search","звезда шторм",_ROWS),_ROWS)

    def test_learning_is_scoped_by_chat_topic_action_revision_and_current_owner(self):
        self.assertTrue(room_history.enable(self.db,_CHAT))
        for n in (1,2):
            self.prove(n,turn=self.turn(_CHAT,8),action="literature")
        turn = self.turn(_CHAT,8)
        self.assertEqual(turn.rank("literature","телескоп",_ROWS),_ROWS[1:]+_ROWS[:1])
        self.assertEqual(turn.rank("search","телескоп",_ROWS),_ROWS)
        for other in (self.turn(_CHAT,9),self.turn(),self.turn(-999),self.turn(_CHAT,8,owner=202)):
            self.assertEqual(other.rank("literature","телескоп",_ROWS),_ROWS)
        with patch.object(techniques,"_REV",99):
            self.assertEqual(turn.rank("literature","телескоп",_ROWS),_ROWS)
        self.db.execute("UPDATE meta SET v='202' WHERE k='owner'")
        self.assertEqual(turn.rank("literature","телескоп",_ROWS),_ROWS)
        self.assertNotIn(_HOST,techniques.menu(self.db,_OWNER,""))
        self.assertNotIn(_HOST,techniques.menu(self.db,202,""))
        self.prove(3,turn=turn,action="literature")
        self.assertEqual(self.trials(),2)

    def test_clearing_history_drops_proofs_and_invalidates_inflight_turn_even_after_reenable(self):
        self.prove(1,turn=self.turn(_CHAT))
        self.assertEqual(self.trials(),0)
        self.prove(1)  # Личный чат остаётся изолированным.
        self.assertTrue(room_history.enable(self.db,_CHAT))
        self.prove(2,turn=self.turn(_CHAT))
        stale = self.prove(3,turn=self.turn(_CHAT),commit=False)
        self.assertEqual(self.trials(),2)
        self.assertTrue(room_history.clear(self.db,_CHAT))
        self.assertEqual(self.trials(),1)
        self.assertTrue(room_history.enable(self.db,_CHAT))
        self.assertFalse(stale.enabled())
        stale.commit()
        self.prove(4,turn=stale)
        self.assertEqual(self.trials(),1)
        self.prove(5,turn=self.turn(_CHAT))
        self.assertEqual(self.trials(),2)
        self.assertEqual(self.turn(_CHAT).rank("search","телескоп",_ROWS),_ROWS)

    def test_invalid_evidence_and_unapproved_actions_are_ignored(self):
        for bad in (dict(action="weather"),dict(action="read"),dict(action="shell"),dict(quote="коротко"),
                    dict(page="invalid"),dict(url="http://example.org/a"),dict(url="https://x@y.org/file"),
                    dict(url="https://host.example.org:123/page"),dict(query="цена сколько стоит")):
            self.prove(1,**bad)
        self.assertEqual(self.trials(),0)

    def test_no_query_path_or_quote_in_trials_and_no_shared_fingerprints_across_chats(self):
        room_history.enable(self.db,_CHAT)
        for turn in (self.turn(),self.turn(_CHAT),self.turn(_CHAT,3)):
            self.prove(1, turn=turn)
        rows = [tuple(row) for row in self.db.execute("SELECT request,location,digest,proof,tags FROM roy_trials")]
        self.assertEqual(len(rows),3)
        for field in zip(*rows):
            self.assertEqual(len(set(field)),3)
        visible = str(rows)+techniques.menu(self.db,_OWNER,"")
        for marker in ("телескоп","серия1","article-1","Наблюдения",digest(1)):
            self.assertNotIn(marker,visible)

    def test_skills_off_is_owner_only_removes_proofs_and_blocks_pending_and_future_learning(self):
        self.prove(1)
        self.prove(2)
        stale = self.prove(3,commit=False)
        mid = self.db.execute("SELECT id FROM roy_methods").fetchone()[0]
        self.assertIn("не найден",techniques.menu(self.db,202,f"off {mid}"))
        self.assertEqual(self.trials(),2)
        self.assertIn("отключён",techniques.menu(self.db,_OWNER,f"off {mid}"))
        stale.commit()
        self.prove(4)
        self.assertEqual(self.trials(),0)
        self.assertNotIn(_HOST,techniques.menu(self.db,_OWNER,""))
        self.assertEqual(self.turn().rank("search","телескоп",_ROWS),_ROWS)

    def test_menu_paginates_all_active_methods_and_off_from_second_page(self):
        for n in range(1,15):
            self.prove(n,url=f"https://s{n}.example.org/article")
        first = techniques.menu(self.db,_OWNER,"")
        second = techniques.menu(self.db,_OWNER,"2")
        self.assertIn("/skills 2",first)
        self.assertIn("/skills 1",second)
        ids = re.findall(r"№(\d+)",first+second)
        self.assertEqual(len(ids),14)
        self.assertEqual(len(set(ids)),14)
        self.assertIn("s1.example.org",second)
        techniques.menu(self.db,_OWNER,"off 1")
        self.assertNotIn("s1.example.org",techniques.menu(self.db,_OWNER,"2"))

    def test_rollback_of_reply_cannot_persist_proofs(self):
        with self.assertRaises(RuntimeError):
            with self.db:
                self.prove(1,commit=False).commit()
                raise RuntimeError("Ответ отменён")
        self.assertEqual(self.trials(),0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM roy_methods").fetchone()[0],0)
