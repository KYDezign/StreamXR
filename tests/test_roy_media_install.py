"""Полностью автономная проверка в новой временной папке с искусственными файлами."""
import contextlib
from hashlib import sha256
from io import BytesIO, StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from scripts import roy_media_install as media


def archive(items):
    buf = BytesIO()
    with ZipFile(buf, "w") as z:
        for path, data in items:
            z.writestr(path, data)
    return buf.getvalue()


def digest(raw):
    return sha256(raw).hexdigest()


class Response(BytesIO):
    status = 200


class Installer(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.dest = self.root / "work" / "roy-media"
        self.data = {
            "pypdf.whl": archive([("package/a.py", b"raise AssertionError()")]),
            "ggml-base.bin": b"model",
            "whisper.zip": archive([("Release/a.exe", b"program"),
                                    ("Release/b.dll", b"library"), ("Release/extra.exe", b"skip")]),
        }
        self.downloads = {name: ("https://github.com/" + name, digest(data)) for name,data in self.data.items()}
        self.members = {"whisper.zip": {"Release/a.exe":digest(b"program"), "Release/b.dll":digest(b"library")}}
        for name, value in (("_ROOT",self.root), ("_DOWNLOADS",self.downloads), ("_MEMBERS",self.members)):
            self.enterContext(patch.object(media, name, value))
        self.fetch = self.enterContext(patch.object(media, "_download",
            side_effect=lambda url: Response(self.data[url.rsplit("/",1)[1]])))
        for name in ("socket.getaddrinfo","socket.create_connection","subprocess.Popen"):
            block = self.enterContext(patch(name,side_effect=AssertionError("Внешний вызов")))
            self.addCleanup(block.assert_not_called)
        self.enterContext(contextlib.redirect_stdout(StringIO()))
        self.enterContext(contextlib.redirect_stderr(StringIO()))

    def test_default_and_check_are_strictly_read_only(self):
        self.assertEqual(media.main([]),1)
        self.assertEqual(media.main(["--check"]),1)
        for args in (["--ins"],["--check","--install"]):
            with self.assertRaises(SystemExit):
                media.main(args)
        self.assertFalse(self.dest.parent.exists())
        self.fetch.assert_not_called()

    def test_explicit_install_only_stages_pinned_files_once(self):
        self.dest.mkdir(parents=True)
        other = self.dest/"note.txt"
        other.write_bytes(b"untouched")
        self.assertEqual(media.main(["--install"]),0)
        self.assertEqual(self.fetch.call_count,3)
        self.assertEqual({f.name for f in self.dest.iterdir()},
                         {"note.txt","a.exe","b.dll","whisper.zip","ggml-base.bin","pypdf.whl"})
        self.assertEqual((self.dest/"a.exe").read_bytes(),b"program")
        self.assertEqual((self.dest/"b.dll").read_bytes(),b"library")
        self.assertEqual(other.read_bytes(),b"untouched")
        self.fetch.reset_mock()
        self.assertEqual(media.main(["--check"]),0)
        self.assertEqual(media.main([]),0)
        self.assertEqual(media.main(["--install"]),0)
        self.fetch.assert_not_called()

    def test_cached_archive_repair_never_overwrites_or_fetches(self):
        self.assertEqual(media.main(["--install"]),0)
        self.fetch.reset_mock()
        (self.dest/"a.exe").unlink()
        self.assertEqual(media.main(["--check"]),1)
        self.assertEqual(media.main(["--install"]),0)
        self.assertEqual((self.dest/"a.exe").read_bytes(),b"program")
        (self.dest/"whisper.zip").unlink()
        self.assertEqual(media.main([]),0)
        (self.dest/"b.dll").write_bytes(b"other version")
        self.assertEqual(media.main(["--check"]),2)
        self.assertEqual(media.main(["--install"]),2)
        self.assertEqual((self.dest/"b.dll").read_bytes(),b"other version")
        self.fetch.assert_not_called()

    def test_wrong_archive_or_member_digest_never_publishes_partial_files(self):
        original = self.data["whisper.zip"]
        self.data["whisper.zip"] = b"bad"
        self.assertEqual(media.main(["--install"]),2)
        self.assertEqual(list(self.dest.iterdir()),[])
        self.data["whisper.zip"] = original
        self.members["whisper.zip"]["Release/b.dll"] = digest(b"wrong")
        self.assertEqual(media.main(["--install"]),2)
        self.assertEqual(list(self.dest.iterdir()),[])

    def test_archive_rejects_bad_names_duplicates_and_links_even_with_matching_hash(self):
        link = ZipInfo("safe")
        link.external_attr = 0o120777 << 16
        for bad in ("../escape", "/absolute", "C:/file", "a/../file", "A.EXE", link, "back_slash"):
            raw = archive([("a.exe",b"a"), (bad,b"b")]).replace(b"back_slash", b"back\\slash")
            self.data["pypdf.whl"] = raw
            self.downloads["pypdf.whl"] = (self.downloads["pypdf.whl"][0],digest(raw))
            with self.subTest(path=bad):
                self.assertEqual(media.main(["--install"]),2)
                self.assertFalse(any(self.dest.iterdir()))
                self.assertFalse((self.dest.parent/"escape").exists())

    def test_system_root_and_wrong_folder_type_never_written(self):
        with patch.dict(os.environ, {"SystemRoot":str(self.root)}):
            self.assertEqual(media.main(["--install"]),2)
        self.assertFalse(self.dest.parent.exists())
        self.dest.parent.write_bytes(b"other")
        self.assertEqual(media.main(["--install"]),2)
        self.assertEqual(self.dest.parent.read_bytes(),b"other")
        self.fetch.assert_not_called()

    def test_redirect_host_and_protocol(self):
        for url in ("http://github.com/a","https://127.0.0.1/a","https://github.com.evil.org/",
                    "https://evil.org@github.com/a","https://github.com:444/"):
            with self.assertRaises(media._Problem):
                media._Redirect().redirect_request(None,None,302,"",None,url)
        for host in ("github.com","files.pythonhosted.org","release-assets.githubusercontent.com",
                     "huggingface.co","cas-bridge.xethub.hf.co"):
            self.assertTrue(media._allowed("https://"+host+"/asset"))


class Manifest(TestCase):
    def test_pins_cover_all_required_files(self):
        self.assertEqual(set(media._DOWNLOADS),{"pypdf.whl","ggml-base.bin","ffmpeg.zip","whisper.zip"})
        self.assertEqual(set(media._MEMBERS),{"ffmpeg.zip","whisper.zip"})
        leaves = [Path(name).name for mapping in media._MEMBERS.values() for name in mapping]
        self.assertEqual(len(set(leaves)),19)
        self.assertTrue({"ffmpeg.exe","ffprobe.exe","LICENSE","whisper-cli.exe","whisper.dll"} <= set(leaves))
        for url, pin in media._DOWNLOADS.values():
            self.assertTrue(media._allowed(url))
            self.assertRegex(pin,r"^[a-f0-9]{64}$")
        for mapping in media._MEMBERS.values():
            for pin in mapping.values():
                self.assertRegex(pin,r"^[a-f0-9]{64}$")
