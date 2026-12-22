"""Offline version sync fixtures. No release tooling, registry or build is invoked."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import version_sync as sync


class VersionSyncTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.original = {
            "VERSION": "1.2.3\n",
            sync.PACKAGE: '{"tool":{"version":"1.0.0"}, "version": "1.0.0"}',
            sync.LOCK: '{"packages":{"node_modules/a":{"version":"1.0.0"},"":{"version":"1.0.0"}},"version":"1.0.0"}',
            sync.TAURI: '{"version":"1.0.0", "bundle":{"targets":["nsis"]}}',
            sync.CARGO: '[package]\nname = "streamxr"\nversion = "1.0.0" # keep\n[dependencies.a]\nversion = "1.0.0"\n',
            sync.CARGO_LOCK: 'version = 4\n[[package]]\nname = "streamxr"\nversion = "1.0.0"\nsource = "registry+x"\n'
                             '[[package]]\nname = "streamxr"\nversion = "1.0.0"\n',
            "CHANGELOG.md": "# Changelog\n\n## [Unreleased]\n\n## [1.0.0] — 2025-01-01\n\n- History\n",
        }
        for name, body in self.original.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body.replace("\n", "\r\n").encode("utf-8"))

    def invoke(self, mode):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return sync.main([mode], self.root)

    def snapshot(self):
        return {key: (self.root / key).read_bytes() for key in sync.FILES}

    def test_check_is_read_only_and_write_idempotent(self):
        before = self.snapshot()
        self.assertEqual(1, self.invoke("--check"))
        self.assertEqual(before, self.snapshot())
        self.assertEqual(0, self.invoke("--write"))
        self.assertEqual(0, self.invoke("--check"))
        self.assertEqual({"1.2.3"}, set(sync.check(self.root).values()))
        after = self.snapshot()
        for name in (sync.PACKAGE, sync.LOCK, sync.CARGO, sync.CARGO_LOCK):
            self.assertEqual(1, after[name].count(b"1.0.0"))
            self.assertEqual(before[name], after[name].replace(b"1.2.3", b"1.0.0"))
        self.assertEqual(before["CHANGELOG.md"].replace(b"## [1.0.0]", b"## [1.2.3]\r\n\r\n## [1.0.0]"),
                         after["CHANGELOG.md"])
        self.assertEqual(0, self.invoke("--write"))
        self.assertEqual(after, self.snapshot())

    def test_invalid_source_or_ambiguous_data_does_not_partially_rewrite(self):
        for name, body in (("VERSION", "1.02.3"), ("VERSION", "1.2.3\n1.3.4"),
                           (sync.PACKAGE, '{"version":"1","version":"2"}'),
                           (sync.CARGO_LOCK, self.original[sync.CARGO_LOCK] + '[[package]]\nname="streamxr"\nversion="2"'),
                           ("CHANGELOG.md", self.original["CHANGELOG.md"] + "\n## [1.2.3]\n")):
            with self.subTest(name=name):
                path = self.root / name
                original = path.read_bytes()
                path.write_text(body, encoding="utf-8")
                before = self.snapshot()
                self.assertEqual(1, self.invoke("--write"))
                self.assertEqual(before, self.snapshot())
                path.write_bytes(original)

    def test_changelog_alone_is_checked(self):
        self.assertEqual(0, self.invoke("--write"))
        (self.root / "CHANGELOG.md").write_text(self.original["CHANGELOG.md"], encoding="utf-8")
        self.assertEqual(1, self.invoke("--check"))
