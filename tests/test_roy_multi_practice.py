from unittest import TestCase

from streamxr.roy import goals, governance, practice
from tests import test_roy_practice as fixture


class MultiPractice(TestCase):
    def setUp(self):
        base=fixture.PracticeTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        self.db=base.db
        for n in (1,2):
            base.complete(n,"Вывод "+str(n))
        self.db.commit()

    def target(self,n,*,failure=False,alien=False):
        db=self.db
        with db:
            db.execute("INSERT INTO goals(id,owner,project,title,body,created) VALUES(?,101,'p','Тест',?,2)",
                       (n,"Задача "+str(n)))
            row=db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
            proposal=[dict(role="office",work_type="document",seq=i,kind="answer",task="Документ "+str(i),
                      criterion="Заголовок",depends_on=[1] if i==2 else []) for i in [1,2]]
            governance.save(db,row,proposal)
            for s in proposal:
                db.execute("INSERT INTO steps(goal,seq,role,task,criterion,kind) VALUES(?,?,?,?,?,?)",
                           (n,s["seq"],s["role"],s["task"],s["criterion"],s["kind"]))
            a,b=governance.schedule(db,row)
            self.assertFalse(practice.guidance(db,row,a))
            self.assertFalse(practice.guidance(db,row,b))
            hint=False
            for i in (1,2):
                if i==2:
                    if alien:
                        db.execute("UPDATE steps SET answer='edited' WHERE goal=? AND seq=1",(n,))
                    hint=bool(practice.guidance(db,row,b))
                db.execute("UPDATE steps SET state='pass',job=?,attempts=1,answer=? WHERE goal=? AND seq=?",
                           (f"proof-{n}-{i}",f"Текст {n}/{i}",n,i))
                step=governance.schedule(db,row)[i-1]
                outcome="retry" if i==2 and failure else "pass"
                governance.observe(db,row,step,outcome)
                goals.log(db,n,"review."+outcome,i,step["job"])
            if not failure:
                goals.log(db,n,"final.pass")
                db.execute("UPDATE goals SET state='done' WHERE id=?",(n,))
            return hint

    def test_only_final_answer_compares_like_plans_and_failure_disables_hint(self):
        self.assertFalse(self.target(3))
        self.assertFalse(self.target(4))
        self.assertFalse(self.db.execute("SELECT * FROM roy_hint_trials").fetchall())
        self.assertFalse(self.target(5))
        self.assertFalse(self.target(6,alien=True))
        self.assertTrue(self.target(7,failure=True))
        self.assertFalse(self.target(8))
        trials=self.db.execute("SELECT goal,seq,arm FROM roy_hint_trials ORDER BY goal").fetchall()
        self.assertEqual(list(map(tuple,trials)),[(5,2,"plain"),(7,2,"hint")])
        self.assertIn("отключена после отказа",practice.report(self.db,{"p":"submit"}))
