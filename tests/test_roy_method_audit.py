"""Локальный журнал сверенных приёмов поиска на вымышленных источниках."""
import sqlite3
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import room_history, techniques
from tests import test_roy_techniques as fx


class MethodAudit(TestCase):
    def setUp(self):
        self.case = fx.Techniques()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.db = self.case.db
        self.prove = self.case.prove

    def summary(self):
        return techniques.audit_summary(self.db,fx._OWNER)

    def test_only_the_first_independent_pair_on_one_topic_records_a_time(self):
        self.prove(1)
        self.prove(2,query="серия1 ТЕЛЕСКОП")
        self.prove(3,url=f"https://{fx._HOST}/article-1?new")
        self.prove(4,page=fx.digest(1))
        self.prove(5,quote="Наблюдения приведены в таблице исследования номер 1.")
        self.prove(6,query="мореплавание шторм")
        self.assertEqual(self.summary(),[])
        with patch.object(techniques.time,"time",return_value=1700000000.9):
            self.prove(7)
        expected = dict(id=1,stamp=1700000000,uses=0,rev=techniques._REV,kind="Веб")
        self.assertEqual(self.summary(),[expected])
        self.prove(8)
        turn = self.case.turn()
        turn.rank("search","телескоп",fx._ROWS)
        turn.commit()
        self.assertEqual(self.summary(),[dict(expected,uses=1)])
        self.assertEqual([r[1] for r in self.db.execute("PRAGMA table_info(roy_method_audit)")],
                         ["method","stamp"])

    def test_only_current_owner_and_revision_can_read_even_after_restart(self):
        self.prove(1)
        self.prove(2)
        techniques.install(self.db)
        self.assertEqual(len(self.summary()),1)
        self.assertEqual(techniques.audit_summary(self.db,202),[])
        with patch.object(techniques,"_REV",99):
            self.assertEqual(self.summary(),[])
        self.db.execute("UPDATE meta SET v='202' WHERE k='owner'")
        self.assertEqual(self.summary(),[])
        self.assertEqual(techniques.audit_summary(self.db,202),[])

    def test_private_and_group_methods_are_cleared_independently(self):
        self.assertTrue(room_history.enable(self.db,fx._CHAT))
        for n in (1,2):
            self.prove(n)
            self.prove(n,turn=self.case.turn(fx._CHAT),action="literature")
        self.assertEqual({row["kind"] for row in self.summary()},{"Публикации","Веб"})
        self.assertTrue(room_history.clear(self.db,fx._CHAT))
        self.assertEqual([row["kind"] for row in self.summary()],["Веб"])
        pending = self.prove(3,commit=False)
        techniques.menu(self.db,fx._OWNER,"off 1")
        pending.commit()
        self.assertEqual(self.summary(),[])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM roy_method_audit").fetchone()[0],0)

    def test_rolled_back_answer_and_previously_confirmed_method_cannot_claim_new_activity(self):
        self.prove(1)
        with self.assertRaises(RuntimeError):
            with self.db:
                self.prove(2,commit=False).commit()
                self.assertEqual(len(self.summary()),1)
                raise RuntimeError("Ответ отменён")
        self.assertEqual(self.summary(),[])
        self.prove(2)
        self.db.execute("DROP TABLE roy_method_audit")
        self.assertEqual(self.summary(),[])
        techniques.install(self.db)
        self.prove(3)
        self.assertEqual(self.summary(),[])

    def test_summary_is_read_only_on_a_fresh_database_and_limited_to_eight(self):
        empty = sqlite3.connect(":memory:")
        self.addCleanup(empty.close)
        self.assertEqual(techniques.audit_summary(empty,fx._OWNER),[])
        self.assertEqual(empty.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0],0)
        for i in range(10):
            with patch.object(techniques.time,"time",return_value=1700000000+i):
                turn = self.case.turn(topic=i)
                for n in (1,2):
                    self.prove(n,turn=turn,commit=False)
                turn.commit()
        self.assertEqual([row["stamp"] for row in self.summary()],
                         [1700000000+i for i in range(9,1,-1)])
