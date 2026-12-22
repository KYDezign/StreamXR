"""Owner-only semantic evidence, invalidation of decisions and eligible planning."""
import json
import sqlite3
import unittest

from streamxr.roy import brain, brain_service, goals, operations, roster, scene_order, semantic_core


class SemanticEvidence(unittest.TestCase):
    def setUp(self):
        db = self.db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT)")
        db.executemany("INSERT INTO meta VALUES(?,?)",
                       [("owner","42"),("rights",'{"a":"submit","b":"read"}')])
        db.execute("CREATE TABLE outbox(id INTEGER PRIMARY KEY,body TEXT,owner INTEGER)")
        goals.install(db)
        scene_order.install(db)
        cfg = json.dumps(dict(project="a", root="private_path"))
        row = dict(id=9,owner=42,project="a",body="private_body",title="private_title")
        db.execute("""INSERT INTO goals(id,owner,project,title,body,created)
                    VALUES(:id,:owner,:project,:title,:body,500)""",row)
        self.data = dict(catalog=[dict(id="o",label="Тестовый объект")],
                         finished=[dict(id="o",decision="return",sha256="b"*64,
                                        receipt_sha256="c"*64,issues=["angles"])])
        db.execute("""INSERT INTO roy_scene_jobs VALUES(9,?,?,'private_id',1700,'fabricate',?)""",
                   (cfg,scene_order.binding(row,cfg),json.dumps(self.data)))
        db.commit()

    def call(self, **kw):
        req = dict(project="a",goal=9,action="semantic",query="связь")
        return brain_service.request(self.db, {**req, **kw})

    def card(self, **kw):
        return next(c for c in self.call(**kw)["cards"] if c["id"]=="link:versions.object_id")

    def vote(self):
        card = self.card()
        return dict(action="semantic_review",id=card["id"],revision=card["revision"],
                    confirm=True,decision="confirmed")

    def test_owner_scope_and_binding(self):
        for bad in [dict(goal=8),dict(project="b"),dict(project="c")]:
            with self.assertRaises(brain.Unavailable):
                self.call(**bad)
        self.db.execute("UPDATE goals SET title='changed'")
        with self.assertRaises(brain.Unavailable):
            self.call()
        self.assertTrue(self.db.in_transaction)
        self.db.rollback()
        self.assertIsNone(self.db.row_factory)
        self.db.execute("UPDATE meta SET v='7' WHERE k='owner'")
        with self.assertRaises(brain.Unavailable):
            self.call()

    def test_distinct_counts_and_sources(self):
        view = self.call(query="Сколько установок готово?")
        self.assertEqual(["final","metric:review","metric:returned"],[c["id"] for c in view["cards"][:3]])
        self.assertEqual("unresolved",view["cards"][0]["state"])
        self.assertEqual("К проверке · 0",view["cards"][1]["title"])
        self.assertEqual("На доработку · 1",view["cards"][2]["title"])
        self.assertTrue(all(c["source"] for c in view["cards"]))
        self.assertNotIn("private_",json.dumps(self.call(query="")))
        self.assertFalse(self.db.in_transaction)
        self.assertEqual(self.call(query="Тестовый объект")["cards"][0]["state"],"checked")

    def test_review_once_per_revision(self):
        vote = self.vote()
        for _ in range(2):
            self.assertEqual("confirmed",self.card(**vote)["state"])
        self.assertEqual(1,self.db.execute("SELECT COUNT(*) FROM roy_field_reviews").fetchone()[0])
        self.assertEqual("draft",self.card(**{**vote,"decision":"draft"})["state"])
        self.card(**vote)
        self.data["finished"][0]["sha256"]="d"*64
        self.db.execute("UPDATE roy_scene_jobs SET state_json=?",(json.dumps(self.data),))
        self.db.commit()
        self.assertEqual("draft",self.card()["state"])
        with self.assertRaises(brain.Unavailable):
            self.call(**vote)
        self.assertFalse(self.db.in_transaction)
        self.assertEqual('{"a":"submit","b":"read"}',self.db.execute("SELECT v FROM meta WHERE k='rights'").fetchone()[0])

    def test_unavailable_or_unconfirmed_never_writes(self):
        vote=self.vote()
        for bad in [dict(confirm=1),dict(query="x"*161),dict(decision="accept"),dict(extra="write")]:
            with self.assertRaises(ValueError):
                self.call(**{**vote,**bad})
        with self.assertRaises(brain.Unavailable):
            self.call(**{**vote,"id":"final"})
        self.db.execute("""UPDATE meta SET v='{"a":"read"}' WHERE k='rights'""")
        self.db.commit()
        self.assertFalse(self.call()["canReview"])
        with self.assertRaises(brain.Unavailable):
            self.call(**vote)
        self.assertFalse(self.db.execute("SELECT 1 FROM sqlite_master WHERE name='roy_field_reviews'").fetchone())

    def test_owner_analysis_is_aggregated_and_private(self):
        from streamxr.roy.semantic_service import owner_facts
        query = dict(owner=42,chat=42,project="a")
        evidence = owner_facts(self.db, query)
        self.assertIn("На доработку · 1",evidence)
        self.assertIn("Принято владельцем · нет данных",evidence)
        self.assertNotIn("Тестовый объект",evidence)
        self.assertNotIn("private_",evidence)
        for override in [dict(chat=-123),dict(owner=82,chat=82),dict(project="b")]:
            self.assertEqual("",owner_facts(self.db,{**query,**override}))
        self.db.execute("UPDATE goals SET state='paused'")
        self.assertEqual("",owner_facts(self.db,query))

    def test_planner_cannot_expand_absent_method(self):
        methods = operations.options(list(roster.ROSTER))
        self.assertIn("blender_model",operations._focus(methods,"Создай модель в Blender",""))
        del methods["blender_model"]
        self.assertNotIn("blender_model",semantic_core.rank_methods(methods,"Создай модель в Blender",""))
