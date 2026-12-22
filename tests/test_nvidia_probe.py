"""Local checks for the optional, pinned reference probe. No external files required."""
from pathlib import Path
import tempfile
import unittest

from tools import nvidia_probe as probe


class ReferenceProbeTests(unittest.TestCase):
    def test_synthetic_cases_reproduce_ambiguity_and_partial_coverage(self):
        cases = {case[0]: case[1:] for case in probe.examples()}
        self.assertEqual(len(cases), 10)
        self.assertEqual(cases["asset"], cases["other_identity"])
        self.assertEqual(cases["orphan"][1:3], cases["truncated"][1:3])
        self.assertNotEqual(cases["orphan"][3], cases["truncated"][3])
        self.assertEqual(len(set(cases["orphan"][1]) - set(cases["orphan"][2])), 1)

    def test_local_drafts_on_same_foreign_key_examples(self):
        from streamxr.roy.semantic_catalog import compile_catalog
        for name, column, refs, keys, _, _, contains, _ in probe.examples():
            if column != "asset_code" or not refs:
                continue
            with self.subTest(case=name):
                snapshot = {"asset": [{"code": value} for value in keys],
                            "revision": [{"asset_code": value} for value in refs]}
                catalog = compile_catalog("demo", snapshot)
                if name in ("asset", "other_identity"):
                    self.assertEqual([x["status"] for x in catalog["relationships"]], ["draft"])
                else:
                    self.assertFalse(catalog["relationships"])
                    self.assertEqual(catalog["unresolved"][0]["evidence"]["reason"], "unmatched")
                if name == "orphan":
                    self.assertTrue(contains)
                    self.assertEqual(catalog["unresolved"][0]["evidence"]["matched"], 9)

    def test_same_keys_in_two_distinct_targets_stay_unresolved(self):
        from streamxr.roy.semantic_catalog import compile_catalog
        refs, keys = probe.examples()[0][2:4]
        catalog = compile_catalog("demo", {
            "asset": [{"code": value} for value in keys],
            "assets": [{"code": value} for value in keys],
            "revision": [{"asset_code": value} for value in refs],
        })
        self.assertFalse(catalog["relationships"])
        self.assertEqual(catalog["unresolved"][0]["evidence"]["reason"], "ambiguous_target")

    def test_missing_and_modified_files_fail_before_import(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)
            with self.assertRaisesRegex(ValueError, "Missing"):
                probe.verified_files(path)
            (path / "LICENSE").write_text("different", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                probe.verified_files(path)

    def test_mismatch_fails_even_with_optimizations_enabled(self):
        class Wrong:
            @staticmethod
            def containment(*args, **kwargs):
                return 0.0

            @staticmethod
            def contains(*args, **kwargs):
                return False

            @staticmethod
            def is_value_search_ambiguous(*args):
                return False

        with self.assertRaisesRegex(ValueError, "Unexpected result for asset"):
            probe.assess(Wrong)
