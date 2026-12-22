import sqlite3
import unittest

from streamxr import config, db
from streamxr.memory import journal
from streamxr.paths import user_dir
from tests.support import IsolatedAppData

V1_SCHEMA = """
CREATE TABLE usage (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL DEFAULT (datetime('now')),
    provider TEXT NOT NULL, model TEXT NOT NULL, prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0, total_tokens INTEGER NOT NULL DEFAULT 0);
CREATE TABLE experience (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL DEFAULT (datetime('now')),
    mode TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL, request TEXT NOT NULL,
    response TEXT NOT NULL, outcome INTEGER, note TEXT NOT NULL DEFAULT '');
"""


class JournalTests(IsolatedAppData):
    def test_add_redacts_and_records_source(self):
        i = journal.add("dev", "gigachat", "m", "мой пароль: hunter22", "почта a@b.ru", source="cloud")
        row = journal.get(i)
        self.assertNotIn("hunter22", row["request"])
        self.assertNotIn("a@b.ru", row["response"])
        self.assertEqual(row["source"], "cloud")
        self.assertEqual(row["redactions"], 2)
        self.assertIsNone(row["outcome"])

    def test_mark_sets_outcome_and_defaults_verified_by(self):
        i = journal.add("dev", "p", "m", "q", "a")
        journal.mark(i, True, "работает, token=abcdef123")
        row = journal.get(i)
        self.assertEqual(row["outcome"], 1)
        self.assertEqual(row["verified_by"], "user")
        self.assertNotIn("abcdef123", row["note"])
        journal.mark(i, False, "", problem="падает", cause="нет прав", solution="запуск от админа",
                     verified_by="test", correction="sudo")
        row = journal.get(i)
        self.assertEqual(row["outcome"], 0)
        self.assertEqual((row["problem"], row["cause"], row["solution"], row["verified_by"],
                          row["correction"]), ("падает", "нет прав", "запуск от админа", "test", "sudo"))

    def test_unknown_fields_are_ignored(self):
        i = journal.add("dev", "p", "m", "q", "a")
        journal.annotate(i, outcome=5, id=99, **{"note=1, outcome": "x"})
        row = journal.get(i)
        self.assertIsNone(row["outcome"])
        self.assertEqual(row["id"], i)

    def test_annotate_and_stats(self):
        i = journal.add("dev", "p", "m", "q", "a")
        journal.add("dev", "p", "m", "q2", "a2")
        self.assertEqual(journal.stats()["described"], 0)
        journal.annotate(i, solution="так")
        s = journal.stats()
        self.assertEqual((s["total"], s["described"], s["unrated"], s["level"]), (2, 1, 2, 0))

    def test_get_missing(self):
        self.assertIsNone(journal.get(12345))


class MigrationTests(IsolatedAppData):
    def _make_v1(self, key):
        con = sqlite3.connect(str(user_dir() / "streamxr.db"))
        con.executescript(V1_SCHEMA)
        con.execute("INSERT INTO experience(mode, provider, model, request, response, outcome, note)"
                    " VALUES ('dev','gigachat','m',?,?,1,'ok')", ("password=" + key, "ответ"))
        con.execute("INSERT INTO usage(provider, model, total_tokens) VALUES ('gigachat','m',84)")
        con.commit()
        con.close()

    def test_old_database_is_upgraded_and_cleaned(self):
        self._make_v1("supersecret99")
        con = db.connect()
        try:
            cols = {r["name"] for r in con.execute("PRAGMA table_info(experience)")}
            self.assertTrue(set(db.V2_COLUMNS) <= cols)
            self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], db.VERSION)
            row = con.execute("SELECT * FROM experience").fetchone()
            self.assertNotIn("supersecret99", row["request"])
            self.assertEqual(row["source"], "cloud")
            self.assertEqual(row["redactions"], 1)
            self.assertEqual(row["outcome"], 1)
            self.assertEqual(con.execute("SELECT total_tokens FROM usage").fetchone()[0], 84)
        finally:
            con.close()

    def test_second_connect_changes_nothing(self):
        self._make_v1("supersecret99")
        db.connect().close()
        con = db.connect()
        try:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM experience").fetchone()[0], 1)
            self.assertEqual(con.execute("SELECT redactions FROM experience").fetchone()[0], 1)
        finally:
            con.close()

    def test_fresh_database(self):
        con = db.connect()
        try:
            self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], db.VERSION)
        finally:
            con.close()


class ConfigTests(IsolatedAppData):
    def test_local_defaults_present(self):
        c = config.load()
        self.assertEqual(c["local"]["runtime"], "ollama")
        self.assertEqual(c["local"]["ollama"]["embed_model"], "bge-m3")

    def test_file_with_bom_is_read(self):
        p = user_dir() / "config.json"
        p.write_bytes(b"\xef\xbb\xbf" + '{"model": "X"}'.encode("utf-8"))
        self.assertEqual(config.load()["model"], "X")

    def test_broken_file_falls_back_to_defaults(self):
        (user_dir() / "config.json").write_text("{не json", encoding="utf-8")
        self.assertEqual(config.load()["provider"], "gigachat")

    def test_existing_config_keeps_new_sections(self):
        config.save({"provider": "gigachat", "model": "M", "gigachat": {"verify": False}})
        c = config.load()
        self.assertEqual(c["model"], "M")
        self.assertFalse(c["gigachat"]["verify"])
        self.assertIn("local", c)


if __name__ == "__main__":
    unittest.main()
