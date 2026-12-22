"""Исполнитель учится на принятых результатах своего проекта."""
import sqlite3
import unittest

from streamxr.roy import goals, governance, practice


class PracticeTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
            INSERT INTO meta VALUES('owner','101'),('rights','{"p":"submit"}');
            CREATE TABLE outbox(id INTEGER PRIMARY KEY,owner INTEGER,body TEXT,buttons TEXT);
        """)
        goals.install(self.db)

    def complete(self,n,answer,project="p",state="done"):
        self.db.execute("""INSERT INTO goals(id,owner,project,title,body,created,state)
            VALUES(?,101,?,'Тест',?,1,?)""",(n,project,f"Отчёт за неделю {n}",state))
        row=self.db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
        task=f"Подготовь документ {n}"
        step=dict(role="office",work_type="document",seq=1,kind="answer",task=task,
                  criterion="Есть заголовок",depends_on=[])
        governance.save(self.db,row,[step])
        self.db.execute("""INSERT INTO steps(goal,seq,role,task,criterion,kind,state,attempts,job,answer)
            VALUES(?,1,'office',?,'Есть заголовок','answer','pass',1,?,?)""",
            (n,task,f"job-{n}",answer))
        resolved=governance.schedule(self.db,row)[0]
        governance.observe(self.db,row,resolved,"pass")
        goals.log(self.db,n,"final.pass")

    def test_requires_distinct_verified_work_same_project_owner_and_revision(self):
        self.complete(1,"Отчёт 1")
        self.complete(2,"Отчёт 1")
        self.complete(3,"Отчёт 3","another")
        self.complete(4,"Отчёт 4",state="active")
        self.assertEqual(practice.preferences(self.db,"p"),{})
        self.complete(5,"Отчёт 5")
        self.assertEqual(practice.preferences(self.db,"p"),{"document":"office"})
        self.db.execute("UPDATE meta SET v='202' WHERE k='owner'")
        self.assertEqual(practice.preferences(self.db,"p"),{})
        self.db.execute("UPDATE meta SET v='101' WHERE k='owner'")
        self.db.execute("UPDATE steps SET answer='Подмена' WHERE goal=5")
        self.assertEqual(practice.preferences(self.db,"p"),{})

    def test_rejects_broken_graph_or_revoked_verdict(self):
        self.complete(1,"Первый документ")
        self.complete(2,"Второй документ")
        self.db.execute("UPDATE roy_plans SET graph='{}' WHERE goal=1")
        self.assertEqual(practice.preferences(self.db,"p"),{})
        self.complete(3,"Третий документ")
        self.db.execute("DELETE FROM goal_log WHERE goal=3")
        self.assertEqual(practice.preferences(self.db,"p"),{})
