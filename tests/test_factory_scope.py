"""Regression checks for clean installations. Never read or migrate a real profile."""
from contextlib import redirect_stdout
from io import StringIO
import json
import hashlib
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import core_knowledge as k


class FactoryScopeTests(unittest.TestCase):
    def test_all_channels_are_neutral_and_roles_are_usable(self):
        with patch.object(k, "profile_root", side_effect=AssertionError("profile access")):
            result = k.factory_data()
        files = result["files"]
        self.assertEqual(set(result["aliases"]), set(files))
        self.assertEqual(set(k.reviewed_files()), set(files) & set(k.reviewed_files()))
        self.assertNotIn(k.FACTORY_MANIFEST, files)
        self.assertNotIn("knowledge/figma_ref/figma_nodes.json", files)
        self.assertIn("skills/figma-spektr/tokens.md", files)
        self.assertIn("knowledge/figma_ref/UX_UI_ПРОЦЕСС.md", files)
        snapshot = result["snapshot"]
        agents = {agent["id"]: agent for agent in snapshot["agents"]}
        self.assertIn("digital-twin", agents)
        self.assertEqual(agents["devops"]["prefer"], "local")
        for name, agent in agents.items():
            self.assertEqual(agent["instruction"], files[f"agents/{name}.md"]["content"])
        for skill in snapshot["skills"]:
            name = skill["id"]
            self.assertEqual(snapshot["skillBodies"][name], files[f"skills/{name}/SKILL.md"]["content"])
        self.assertTrue(snapshot["skillBodies"]["ue-qa"])
        for field in ("models", "projects", "documents", "journal", "decisions"):
            self.assertFalse(snapshot[field])

    def test_unreviewed_files_block_generation_even_when_added_to_a_subdirectory(self):
        with TemporaryDirectory() as tmp, patch.object(k, "ROOT", Path(tmp).resolve()):
            manifest = k.ROOT / k.FACTORY_MANIFEST
            manifest.parent.mkdir()
            manifest.write_text('{"reviewed":{},"documents":[]}', encoding="utf-8")
            for folder in k.REVIEW_ROOTS:
                private = k.ROOT / folder / "nested" / "client-data.bin"
                private.parent.mkdir(parents=True)
                private.write_bytes(b"private")
                with self.assertRaisesRegex(ValueError, "client-data.bin"):
                    k.factory_sources()
                private.unlink()

    def test_approved_file_drift_is_rejected_even_without_name_matches(self):
        with TemporaryDirectory() as tmp, patch.object(k, "ROOT", Path(tmp).resolve()):
            path = k.ROOT / "agents/helper.md"
            path.parent.mkdir()
            path.write_bytes(b"clean\r\n")
            self.assertEqual(k.factory_document("agents/helper.md", k.source_digest("clean\n"))["content"], "clean\n")
            path.write_bytes(b"new")
            with self.assertRaisesRegex(ValueError, "helper.md"):
                k.factory_document("agents/helper.md", k.source_digest("clean\n"))
            with self.assertRaises(ValueError):
                k.factory_document("agents/helper.md", None)

    def test_scope_and_verify_cannot_overwrite_bundle(self):
        with TemporaryDirectory() as tmp, patch.object(k, "BUNDLE", Path(tmp) / "seed.json"), \
                patch.object(k, "profile_root", side_effect=AssertionError("profile access")), \
                redirect_stdout(StringIO()):
            k.scope_report()
            self.assertFalse(k.BUNDLE.exists())
            result = k.build()
            k.build(check_only=True)
            before = k.BUNDLE.read_bytes()
            self.assertEqual(json.loads(before), result)
            with self.assertRaises(ValueError):
                k.build(project_names=["DeVoPs"])
            self.assertEqual(k.BUNDLE.read_bytes(), before)
            k.BUNDLE.write_text("{}", encoding="utf-8")
            with self.assertRaises(SystemExit):
                k.build(check_only=True)

    def test_project_names_are_rejected_in_files_and_derived_channels(self):
        data = k.factory_data()
        for field in ("aliases", "references", "unresolved", "snapshot"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                k.check_scope({**data, field: ["ClientProject"]}, ["CLIENTPROJECT"])
        for injected in ("ClientProject", r"C:\Users\Name\file", "https://figma.com/design/private"):
            data["files"]["agents/devops.md"]["content"] = injected
            with self.assertRaises(ValueError):
                k.check_scope(data, ["clientproject"])

    def test_archive_roundtrip_and_corruption_detection(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            name, content = "agents/old.md", "Исходный текст\r\n".encode()
            archive = directory / "sources.zip"
            with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as output:
                output.writestr(name, content)
            (directory / "sources.sha256").write_text(hashlib.sha256(archive.read_bytes()).hexdigest())
            metadata = {
                "candidate_root": "Z:\\Projects\\Demo\\", "project_key": hashlib.sha256(b"z:/projects/demo").hexdigest(),
                "status": "pending_review", "active": False,
                "files": {name: {"size": len(content), "sha256": hashlib.sha256(content).hexdigest()}},
            }
            manifest = directory / "manifest.json"
            manifest.write_text(json.dumps(metadata))
            self.assertEqual(k.verify_scope_archive(directory), 1)
            self.assertFalse((directory / name).exists())
            metadata["files"][name]["size"] += 1
            manifest.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, "оригинала"):
                k.verify_scope_archive(directory)
            archive.write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "сумма"):
                k.verify_scope_archive(directory)

    def test_manifest_cannot_include_files_outside_repository(self):
        for invalid in ("./agents/devops.md", "agents/../agents/devops.md", "agents/../tools/sx_scope_split.ps1"):
            with self.assertRaises(ValueError):
                k.factory_path(invalid)


if __name__ == "__main__":
    unittest.main()
