"""Local-only release evidence. No network, active profiles or persistent Git changes."""
from hashlib import sha256
import json
import stat
from types import SimpleNamespace
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
from zipfile import BadZipFile, ZipFile

from scripts import roy_evidence as ev


class EvidenceArchive(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.directory = self.root/"reports"
        self.directory.mkdir()
        self.target = self.root/"evidence.zip"
        self.report = self.directory/"test-01.json"
        self.report.write_text('{"passed": 8, "coverage": "тест"}',encoding="utf-8")
        self.git = self.enterContext(patch.object(ev, "_git", side_effect=lambda *args: {
            "ls-files":b"", "rev-parse":b"7"*40, "status":b"M private-name.py"}[args[0]]))

    def test_exact_manifest_stable_and_offline(self):
        (self.directory/"limits.json").write_bytes(b'["synthetic"]')
        result = ev.pack(self.directory,self.target)
        other = self.root/"again.zip"
        self.assertEqual(ev.pack(self.directory,other),result)
        raw = self.target.read_bytes()
        self.assertEqual(raw,other.read_bytes())
        self.assertNotIn(str(self.root).encode(),raw)
        self.assertNotIn(b"private-name",raw)
        self.assertEqual(result["sha256"],sha256(raw).hexdigest())
        self.assertTrue(result["metadata"]["dirty"])
        self.assertEqual(result["reports"],2)
        with ZipFile(self.target) as z:
            self.assertEqual(z.namelist(),["limits.json","metadata.json","test-01.json","SHA256SUMS"])
            self.assertEqual(z.read("test-01.json"),self.report.read_bytes())
            self.assertEqual(z.read(ev.MANIFEST).decode(),"".join(
                f"{sha256(z.read(name)).hexdigest()}  {name}\n" for name in z.namelist()[:-1]))
        self.git.reset_mock()
        self.assertEqual(ev.verify(self.target,result["sha256"].upper()),result)
        self.git.assert_not_called()
        with self.assertRaises(ValueError):
            ev.verify(self.target,"f"*64)

    def test_corruption_and_trailing_data(self):
        ev.pack(self.directory,self.target)
        raw = self.target.read_bytes()
        for changed in (raw.replace(b'"passed": 8', b'"passed": 4'),raw+b"extra",raw[:-8]):
            self.target.write_bytes(changed)
            with self.assertRaises((ValueError,BadZipFile)):
                ev.verify(self.target)

    def test_no_overwrite_or_output_in_reports(self):
        with self.assertRaises(ValueError):
            ev.pack(self.directory,self.directory/"bad.zip")
        self.target.write_bytes(b"keep")
        with self.assertRaises(ValueError):
            ev.pack(self.directory,self.target)
        self.assertEqual(self.target.read_bytes(),b"keep")

    def test_denies_links_extra_files_and_nested_directories(self):
        for name in ("extra.txt","metadata.json",".env.json","x..y.json","nested"):
            path = self.directory/name
            if name=="nested":
                path.mkdir()
            else:
                path.write_bytes(b'{"value":1}')
            with self.assertRaises(ValueError):
                ev.pack(self.directory,self.target)
            if path.is_dir():
                path.rmdir()
            else:
                path.unlink()
        # Sandboxed Windows profiles can forbid creating hard links. Exercise the
        # exact same lstat guard without requiring that filesystem privilege.
        details = SimpleNamespace(st_mode=stat.S_IFREG, st_nlink=2, st_size=16)
        with patch.object(Path,"lstat",return_value=details), self.assertRaises(ValueError):
            ev._read(self.report,ev.MAX_ITEM)

    def test_only_manually_cleaned_structured_reports(self):
        for raw in ('["C:\\\\Users\\\\Test"]','["/home/private/results"]','{"nested":{"chat_id":3}}',
                    '{"access_token":"x"}','["123456789:abcdefghijklmnopqrstuvwxyz"]',
                    '["mail@example.org"]','["https://example.org"]','{"prompt":"example"}',
                    '{"a":1,"a":2}','{"n":NaN}','"free text"', '{}'):
            self.report.write_text(raw,encoding="utf-8")
            with self.assertRaises(ValueError):
                ev.pack(self.directory,self.target)
            self.assertFalse(self.target.exists())

    def test_recomputed_hashes_cannot_hide_unsafe_report_or_extra_metadata(self):
        meta = ev.metadata()
        for name, body, tags in (("../sample.json",b"[1]",meta),("x.json",b'{"password":1}',meta),
                                 ("x.json",b"[1]",dict(meta,extra="not allowed"))):
            self.target.write_bytes(ev._archive({name:body, ev.META:json.dumps(tags).encode()}))
            with self.assertRaises(ValueError):
                ev.verify(self.target)

    def test_edited_manifest_with_valid_zip_crc_fails(self):
        ev.pack(self.directory,self.target)
        with ZipFile(self.target) as src:
            entries = [(e,src.read(e)) for e in src.infolist()]
        with ZipFile(self.target,"w") as out:
            for entry, content in entries:
                if entry.filename==ev.MANIFEST:
                    content = b"0"*64+content[64:]
                out.writestr(entry,content)
        with self.assertRaises(ValueError):
            ev.verify(self.target)

    def test_git_tracked_directory_rejected(self):
        with patch.object(ev,"ROOT",self.root):
            self.git.side_effect = lambda *args: b"reports/report.json"
            with self.assertRaises(ValueError):
                ev.pack(self.directory,self.target)
        self.assertFalse(self.target.exists())
