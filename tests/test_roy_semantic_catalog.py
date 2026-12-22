"""Synthetic, already scoped projections. No network, editor or project profile."""
from copy import deepcopy
import json
import unittest

from streamxr.roy.semantic_catalog import compile_catalog


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.tables = {
            "objects": [{"id": 14, "title": "UNSHARED", "projectId": "p"},
                        {"id": 21, "description": "HIDDEN", "projectId": "p"}],
            "revisions": [{"id": 8, "objectId": 21, "files": ["THIS_STAYS_PRIVATE"]},
                          {"id": 9, "objectId": 21, "files": []}],
            "reviews": [{"id": 1, "revision_id": 8}, {"id": 2, "revision_id": 9}],
        }

    def test_metadata_drafts_grounded_in_one_snapshot(self):
        copy = deepcopy(self.tables)
        result = compile_catalog("p", self.tables)
        self.assertEqual(copy, self.tables)
        encoded = json.dumps(result)
        for token in ("UNSHARED", "HIDDEN", "THIS_STAYS_PRIVATE", "projectId"):
            self.assertNotIn(token, encoded)
        self.assertEqual(len(result["concepts"]), 3)
        self.assertEqual(len(result["metrics"]), 6)
        self.assertEqual(result["unresolved"], [])
        ids = set()
        for row in result["concepts"]+result["metrics"]+result["relationships"]:
            self.assertEqual(row["status"], "draft")
            self.assertNotIn(row["id"], ids)
            ids.add(row["id"])
        self.assertEqual({(r["source"], r["target"]) for r in result["relationships"]},
                         {("table:revisions", "table:objects"), ("table:reviews", "table:revisions")})
        self.assertIn("object", result["concepts"][0]["aliases"])
        self.assertIn({"name":"description", "types":["text"], "missing":1}, result["concepts"][0]["columns"])
        for rel in result["relationships"]:
            self.assertEqual(rel["evidence"], dict(checked=2, matched=2, missing=0,
                                                   candidates=1, reason="covered"))
            self.assertEqual(rel["targetColumn"], "id")
        self.assertEqual(result["metrics"][1]["source"], "objects.id")

    def test_scope_and_measured_schema_define_revision(self):
        a = compile_catalog("p", self.tables)
        reordered = {k: list(reversed(v)) for k,v in reversed(self.tables.items())}
        self.assertEqual(a, compile_catalog("p", reordered))
        self.assertRegex(a["fingerprint"], "^[a-f0-9]{64}$")
        self.assertNotEqual(compile_catalog("p", {})["fingerprint"], compile_catalog("q", {})["fingerprint"])
        self.tables["objects"][0]["title"] = "another"
        self.assertEqual(a, compile_catalog("p", self.tables))
        self.tables["reviews"][0]["revision_id"] = 42
        b = compile_catalog("p", self.tables)
        self.assertNotEqual(a["fingerprint"], b["fingerprint"])
        self.assertEqual(b["unresolved"][0]["evidence"]["matched"], 1)

    def test_no_accidental_joins_by_value_or_coercion(self):
        for value in (True, "1", 1.0, {}, [], None, " 1"):
            with self.subTest(value=value):
                out = compile_catalog("p", {"boxes": [{"id":1}],
                                            "events": [{"comment":1, "boxesId":value}]})
                self.assertEqual(out["relationships"], [])
                self.assertEqual(len(out["unresolved"]), 1)
                self.assertEqual(out["unresolved"][0]["evidence"]["matched"], 0)

    def test_no_ambiguity_even_when_data_happen_to_match(self):
        out = compile_catalog("p", {"part":[{"id":"x"}],"parts":[{"id":"y"}],
                                    "items":[{"part_id":"x"}]})
        self.assertEqual(out["relationships"], [])
        self.assertEqual(out["unresolved"][0]["evidence"]["reason"], "ambiguous_target")
        self.assertIsNone(out["unresolved"][0]["target"])
        for targets, reason in (([], "no_key"), ([{"id":"x"}, {"id":"x"}], "duplicate_key"),
                                ([{"key":"x"}], "key_mismatch"), ([{"id":"x"}, {}], "invalid_key"),
                                ([{"id":"x","partId":"x"}], "ambiguous_key")):
            out = compile_catalog("p", {"parts":targets,"items":[{"part_id":"x"}]})
            self.assertEqual(out["relationships"], [])
            self.assertEqual(out["unresolved"][0]["evidence"]["reason"], reason)

    def test_ninety_percent_is_not_a_valid_join(self):
        out = compile_catalog("p", {"targets": [{"id":x} for x in range(9)],
                                    "records": [{"target_id":x} for x in range(10)]})
        self.assertEqual(out["relationships"], [])
        self.assertEqual(out["unresolved"][0]["evidence"], dict(checked=10, matched=9,
                         missing=0, candidates=1, reason="unmatched"))

    def test_bare_and_qualified_references_and_missing_values(self):
        out = compile_catalog("p", {"goals":[{"id":29}], "steps":[{"goal":29},{}],
                                    "families":[{"code":"x"}],"things":[{"family_code":"x"}]})
        self.assertEqual(out["relationships"][0]["target"], "table:families")
        self.assertEqual(out["unresolved"][0]["evidence"]["reason"], "incomplete")
        self.assertEqual(out["unresolved"][0]["evidence"]["missing"], 1)
        out = compile_catalog("p", {"Цель":[{"id":"z"}], "Действия":[{"цель":"z"}]})
        self.assertEqual(out["relationships"][0]["target"], "table:Цель")

    def test_deny_conflicting_or_untagged_rows_in_tagged_table(self):
        for field in ("project_id", "ProjectKey", "projectId", "project"):
            for tail in ({field:"foreign"}, {}, {field:None}):
                with self.assertRaisesRegex(ValueError, "проект") as err:
                    compile_catalog("p", {"records":[{field:"p"},tail]})
                self.assertNotIn("foreign", str(err.exception))

    def test_limits_and_malformed_schema(self):
        for bad in ({"units": [{}]*20001}, {"x"+str(i): [] for i in range(65)},
                    {"units":[{"x"+str(i):1 for i in range(129)}]},
                    {"units":[{"x"+str(i):1 for i in range(32)}]*8200},
                    {"units":[{"a":1},{"A":2}]}, {"A":[], "a":[]}, {"x;delete":[]},
                    {"units":[{"x.unsafe":"anything"}]}, {"x":[None]}, {"x":[{"id":object()}]},
                    {"x":"not rows"}, {"../x":[]}, {3:[]}):
            with self.assertRaises(ValueError):
                compile_catalog("p", bad)
        with self.assertRaises(ValueError):
            compile_catalog("../p", {})
