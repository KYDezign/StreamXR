"""Проверки на искусственных журналах без рабочих проектов и личных данных."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from streamxr.roy import lessons
from scripts import roy_learn


class LessonTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(folder).resolve()
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(self.root)))
        self.index = lessons.location()
        self.index.parent.mkdir(parents=True)
        self.rows = [{"key": "widget", "scope": lessons.scope("p"), "proof": ["a" * 64]},
                     {"key": "repeat", "scope": "*", "proof": ["b" * 64]}]

    def save(self):
        self.index.write_text(json.dumps({"version": 1, "counts": {}, "entries": self.rows}), encoding="utf-8")

    def test_exact_project_and_role(self):
        self.save()
        self.assertIn("виджетов", lessons.brief("roy-unreal", "виджет", "p"))
        self.assertEqual("", lessons.brief("unreal", "виджет", "q"))
        self.assertEqual("", lessons.brief("backlog", "виджет", "p"))
        self.assertEqual("", lessons.brief("unreal", "материал", "p"))
        self.assertIn("независимая", lessons.brief("reviewer", "проверка", "q"))
        self.assertEqual("", lessons.brief("reviewer", "проверка", "../p"))

    def test_local_index_never_supplies_prompt(self):
        self.rows[0]["text"] = "FOREIGN RAW DATA"
        self.save()
        self.assertNotIn("FOREIGN", lessons.brief("unreal", "виджет", "p"))
        self.rows[0]["scope"] = "*"
        self.save()
        self.assertEqual("", lessons.brief("unreal", "виджет", "p"))

    def test_missing_broken_and_untraceable(self):
        self.assertEqual("", lessons.brief("unreal", "виджет", "p"))
        self.index.write_text("{", encoding="utf-8")
        self.assertLessEqual(len(lessons.summary()), 700)
        self.rows[0]["proof"] = []
        self.save()
        self.assertEqual("", lessons.brief("unreal", "виджет", "p"))

    def test_evidence_and_chain(self):
        folder = self.root / "evidence"
        folder.mkdir()
        sha = roy_learn.digest(b"proof")
        proof = folder / (sha + ".md")
        proof.write_bytes(b"proof")
        record = {"project": "test", "number": 1, "state": "verified", "previous": "0"*64,
                  "evidence": [{"sha256": sha, "file": "evidence/" + proof.name}]}
        record["digest"] = roy_learn.digest(json.dumps(record, sort_keys=True, separators=(",", ":")).encode())
        file = self.root / "lessons.json"
        file.write_text(json.dumps([record]), encoding="utf-8")
        self.assertIn(1, roy_learn.project_rows(self.root, "test")[1])
        with self.assertRaises(ValueError):
            roy_learn.project_rows(self.root, "foreign")
        proof.write_bytes(b"changed")
        self.assertEqual({}, roy_learn.project_rows(self.root, "test")[1])
        record["number"] = 2
        file.write_text(json.dumps([record]), encoding="utf-8")
        with self.assertRaises(ValueError):
            roy_learn.project_rows(self.root, "test")

    def test_independent_events_only(self):
        path = self.root / "events.jsonl"
        events = []
        for i in range(5):
            events.append({"taskId": str(i), "type": "request", "projectId": "p" if i < 4 else "other",
                           "text": "PRIVATE"})
            events.append({"taskId": str(i), "type": "exec", "connector": "files",
                           "tool": "fs_read", "status": "ok" if i < 2 else "error",
                           "result": {"status": "ok", "projectId": "p"}})
        path.write_text("\n".join(json.dumps(r, separators=(",", ":")) for r in events), encoding="utf-8")
        results = []
        counts = roy_learn.journal(path, {"p"}, lambda *args: results.append(args))
        self.assertEqual(counts, {"events": 4, "errors": 2, "unbound": 1})
        self.assertEqual(results[0][:2], ("read", "p"))
        self.assertEqual(len(results[0][2]), 4)
        self.assertNotIn("PRIVATE", str(results))

    def test_bounds(self):
        self.rows = [{"key": k, "scope": "*" if rule[3] else lessons.scope("p"), "proof": ["d"*64]}
                     for k, rule in lessons.METHODS.items()]
        self.save()
        result = lessons.brief("unreal", "виджет камера переход сборка клик фон редактор мост", "p")
        self.assertGreater(len(result), 120)
        self.assertLessEqual(len(result), 600)


if __name__ == "__main__":
    unittest.main()
