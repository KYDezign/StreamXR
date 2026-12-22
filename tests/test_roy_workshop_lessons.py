"""Synthetic fixtures only. No workshop, editor or inference service needed."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from streamxr.roy.workshop_lessons import learn


def dump(path, obj):
    path.write_bytes(json.dumps(obj, ensure_ascii=False).encode())
    return sha256(path.read_bytes()).hexdigest()


class WorkshopLessons(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.log = self.root / "Рой"
        self.check = self.root / "Проверка"
        self.code = self.root / "Исходники" / "Код"
        for path in (self.log, self.check, self.code):
            path.mkdir(parents=True)
        self.manifest = {}
        self.rows = []
        self.put("C_base", "C_fix", "raise RuntimeError('PRIVATE')\ndef base():\n    value(",
                 "    value(", "    value(1)")
        self.put("D_next", "D_fix", "def next_one():\n    value(1)\n    value(",
                 "    value(", "    value(2)")
        self.put("O_look", "O_fix", "def shade():\n    for _ in ():\n        pass",
                 "        pass", "        if flag:\n            continue")
        self.put("W_meta", "W_compat", "def method(x):\n    return x.a and x.b",
                 "x.a and x.b", "getattr(x,'a',0) and getattr(x,'b',0)")
        self.put("Zb_check", "Zb_qa", "def local(x):\n    return x.bound_box",
                 None, "prior = base\ndef base():\n    prior()\n    shade()")
        self.attempt("PRIVATE", "unconfirmed")
        self.save_log()
        for i in range(1, 12):
            digest = dump(self.check / f"v{i:02d}-inputs.json", dict(list(self.manifest.items())[:i]))
        self.pins = {"manifest": digest}

    def attempt(self, label, end="received"):
        for state in ("started", end):
            self.rows.append(dict(t=len(self.rows), label=label, state=state,
                                  provider="test", model="PRIVATE", effort="high",
                                  route="streamxr.roy.brain_mcp.roy_infer"))

    def save_log(self):
        (self.log / "операции.jsonl").write_bytes(
            "\n".join(map(json.dumps, self.rows)).encode())

    def put(self, module, label, original, old, new):
        dump(self.log / (module + ".json"), dict(code=original))
        if old is None:
            result = new
            patch = dict(code=new)
        else:
            head, _, tail = original.rpartition(old)
            result = head + new + tail
            patch = dict(old=old, new=new)
        dump(self.log / (label + ".json"), patch)
        raw = result.replace("\n", "\r\n").encode()
        (self.code / (module + ".py")).write_bytes(raw)
        self.manifest[module] = sha256(raw).hexdigest()
        self.attempt(module)
        self.attempt(label)

    def rejected(self):
        with self.assertRaises(ValueError) as exc:
            learn(self.root, self.pins)
        self.assertIsNone(exc.exception.__context__)
        self.assertNotIn(str(self.root), str(exc.exception))

    def test_pinned_history_is_reproducible_without_copying_or_running_code(self):
        first = learn(self.root, self.pins)
        self.assertFalse(first["historyPinned"])
        self.pins.update(history=first["history"], model="PRIVATE", effort="high", provider="test")
        report = learn(self.root, self.pins)
        self.assertTrue(report["historyPinned"])
        self.assertEqual(report, learn(self.root, self.pins))
        self.assertEqual([r["added"] for r in report["revisions"]], [1]*5+[0]*6)
        self.assertEqual(report["modules"], 5)
        self.assertEqual(report["functions"], 5)
        self.assertEqual({e["kind"] for e in report["links"]},
                         {"redefines", "calls_previous", "calls"})
        self.assertEqual([e["kind"] for e in report["evidence"]],
                         ["incomplete", "ambiguous", "selective", "compatibility", "local_bounds"])
        self.assertEqual(len(report["lessons"]), 7)
        self.assertEqual(report["operations"]["received"], 10)
        self.assertEqual(report["operations"]["unconfirmed"], 1)
        text = json.dumps(report, ensure_ascii=False)
        for word in ("PRIVATE", "C_base", "RuntimeError", "next_one", self.root.name, "Рой",
                     "Исходники", "getattr", "bound_box"):
            self.assertNotIn(word, text)

    def test_manifest_must_match_supplied_digest(self):
        self.pins["manifest"] = "0"*64
        self.rejected()

    def test_preceding_revision_must_be_a_prefix(self):
        dump(self.check / "v02-inputs.json", {"D_next": self.manifest["D_next"]})
        self.rejected()

    def test_raw_source_hash_even_for_newline_changes(self):
        path = self.code / "D_next.py"
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n"))
        self.rejected()

    def test_patch_must_reconstruct_entire_pinned_module(self):
        dump(self.log / "D_fix.json", dict(old="    value(", new="    value(1)"))
        self.rejected()

    def test_no_path_traversal_even_with_matching_manifest_pin(self):
        self.manifest["../escape"] = "0"*64
        self.pins["manifest"] = dump(self.check / "v11-inputs.json", self.manifest)
        self.rejected()

    def test_receipt_must_be_matched_to_a_start(self):
        self.rows.pop(0)
        self.save_log()
        self.rejected()

    def test_unconfirmed_is_not_evidence_of_receipt(self):
        self.rows[1]["state"] = "unconfirmed"
        self.save_log()
        self.rejected()

    def test_rejects_mixed_models_or_unpinned_route(self):
        self.rows[-1]["model"] = "other"
        self.save_log()
        self.rejected()
        for row in self.rows:
            row.update(route="other", model="PRIVATE")
        self.save_log()
        self.rejected()

    def test_history_pin_detects_change_in_auxiliary_records(self):
        self.pins["history"] = learn(self.root, self.pins)["history"]
        self.rows[-1]["t"] += 1
        self.save_log()
        self.rejected()

    def test_rejects_duplicate_patch_keys(self):
        (self.log / "O_fix.json").write_bytes(b'{"old":"a","old":"a"}')
        self.rejected()


if __name__ == "__main__":
    unittest.main()
