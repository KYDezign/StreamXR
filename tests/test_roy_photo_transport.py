"""Проверки загрузки изображений Telegram только на подставных ответах."""
from base64 import b64decode
from io import BytesIO
import json
import ssl
import traceback
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import transport


_TOKEN = "123:fixture_only"
_ID = "photo-123_abc"
_LIMIT = 4 * 1024 * 1024
_PNG = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
_WEBP = b64decode("UklGRiIAAABXRUJQVlA4IBYAAAAwAQCdASoBAAEADsD+JaQAA3AAAAAA")
# Маркеры JPEG для проверки транспорта. Пиксели не декодируются.
_JPEG = (b"\xff\xd8\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00"
         b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00\x12\x34\x56\x78\x90\xff\xd9")


class Reply(BytesIO):
    def __init__(self, value, status=200):
        super().__init__(value if isinstance(value, bytes) else json.dumps({"ok": True, "result": value}).encode())
        self.status = status
        self.requested = []

    def read(self, n=-1):
        self.requested.append(n)
        return super().read(n)

    def getheader(self, name, default=""):
        return default


class PhotoTransport(TestCase):
    def setUp(self):
        factory = patch.object(transport, "HTTPSConnection")
        self.connect = factory.start()
        self.addCleanup(factory.stop)
        self.conn = self.connect.return_value
        self.api = transport.Telegram(_TOKEN)

    def test_photo_and_image_documents_use_only_fixed_https_getfile_and_get(self):
        for path, data in [("photos/file_1.jpg", _JPEG), ("documents/name.JPEG", _JPEG),
                           ("documents/photo_1.PNG", _PNG), ("documents/image-1.webp", _WEBP)]:
            with self.subTest(path=path):
                self.connect.reset_mock()
                raw = Reply(data)
                self.conn.getresponse.side_effect = [
                    Reply({"file_id": _ID, "file_path": path, "file_size": len(data)}), raw]
                self.assertEqual(self.api.photo(_ID), data)
                self.assertEqual(self.connect.call_count, 2)
                for call in self.connect.call_args_list:
                    self.assertEqual(call.args, ("api.telegram.org",))
                    self.assertTrue(call.kwargs["context"].check_hostname)
                    self.assertEqual(call.kwargs["context"].verify_mode, ssl.CERT_REQUIRED)
                metadata, download = self.conn.request.call_args_list
                self.assertEqual(metadata.args[:2], ("POST", f"/bot{_TOKEN}/getFile"))
                self.assertEqual(json.loads(metadata.args[2]), {"file_id": _ID})
                self.assertEqual(download.args, ("GET", f"/file/bot{_TOKEN}/{path}"))
                self.assertEqual(raw.requested, [_LIMIT + 1])
                self.assertEqual(self.conn.close.call_count, 2)

    def test_invalid_file_id_never_reaches_network(self):
        for value in (None, True, "", "a" * 513, "file/b", "../x", "q?x", "foo\nbar"):
            with self.assertRaises(transport.TransportError):
                self.api.photo(value)
        self.connect.assert_not_called()

    def test_bad_metadata_never_downloads(self):
        bad = [{"file_path": p} for p in (None, "photos/a.txt", "photos/file", "photos/../a.jpg",
               "documents/a.svg", "documents/b.jpg.exe", "https://example.org/a.png", "photos/1.jpg?x",
               "photos/1.jpg%0a", "other/a.jpg", "photos/a/b.png", "photos/a\\b.png")]
        bad.extend({"file_path": "photos/a.jpg", "file_size": n} for n in (False, 0, -1, "100", _LIMIT + 1))
        bad.extend([{"file_path": "photos/a.jpg", "file_id": "different"}, None])
        for info in bad:
            self.conn.request.reset_mock()
            self.conn.getresponse.side_effect = [Reply(info)]
            with self.assertRaises(transport.TransportError):
                self.api.photo(_ID)
            self.conn.request.assert_called_once()

    def test_bad_bytes_truncation_and_size(self):
        for ext, raw, size in (("png", _JPEG, None), ("webp", _WEBP[:-1], None), ("jpg", _JPEG[:-1], None),
                               ("png", _PNG[:-1], None), ("jpeg", b"<html>failure</html>", None),
                               ("png", _PNG, len(_PNG) + 1), ("jpg", b"", None),
                               ("jpg", _JPEG[:-2] + b"0" * _LIMIT + _JPEG[-2:], None)):
            self.conn.getresponse.side_effect = [Reply({"file_path": "photos/a." + ext, "file_size": size}), Reply(raw)]
            with self.assertRaises(transport.TransportError):
                self.api.photo(_ID)
        exact = _JPEG[:-2] + b"0" * (_LIMIT - len(_JPEG)) + _JPEG[-2:]
        self.conn.getresponse.side_effect = [Reply({"file_path": "photos/a.jpg"}), Reply(exact)]
        self.assertEqual(len(self.api.photo(_ID)), _LIMIT)

    def test_redirect_is_never_followed_or_read(self):
        for first in (True, False):
            self.conn.request.reset_mock()
            redirect = Reply(_TOKEN.encode(), status=307)
            self.conn.getresponse.side_effect = ([redirect] if first else [Reply({"file_path": "photos/a.jpg"}), redirect])
            with self.assertRaises(transport.TransportError):
                self.api.photo(_ID)
            self.assertEqual(self.conn.request.call_count, 1 if first else 2)
            self.assertEqual(redirect.requested, [])

    def test_transport_error_never_includes_token_or_path(self):
        for error, code in ((TimeoutError, 408), (ssl.SSLError, 0), (transport.HTTPException, 0)):
            self.conn.getresponse.side_effect = [Reply({"file_path": "photos/a.jpg"})]
            self.conn.request.side_effect = [None, error(f"/file/bot{_TOKEN}/photos/a.jpg")]
            try:
                self.api.photo(_ID)
            except transport.TransportError as exc:
                self.assertEqual(exc.code, code)
                self.assertIsNone(exc.__context__)
                self.assertNotIn(_TOKEN, traceback.format_exc())
            else:
                self.fail("Ожидалась ошибка транспорта")
