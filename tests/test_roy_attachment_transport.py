"""Telegram.getFile и загрузка вложений только на имитированных ответах."""
from io import BytesIO
import json
import ssl
import traceback
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import transport


_TOKEN = "1209:mock_only"
_ID = "file_4-Ab"
_LIMIT = 18 * 1024 * 1024


class Reply(BytesIO):
    def __init__(self, value, status=200, length=None):
        body = value if isinstance(value, bytes) else json.dumps({"ok": True, "result": value}).encode()
        super().__init__(body)
        self.status, self.length = status, length
        self.requested = []

    def getheader(self, name, default=""):
        return self.length if name == "Content-Length" else default

    def read(self, size=-1):
        self.requested.append(size)
        return super().read(size)


class AttachmentTransport(TestCase):
    def setUp(self):
        self.connect = self.enterContext(patch.object(transport, "HTTPSConnection"))
        self.conn = self.connect.return_value
        self.api = transport.Telegram(_TOKEN)

    def test_allowed_extensions_getfile_then_pinned_https_download(self):
        docs = "pptx docx xlsx odt odp ods rtf txt md json xml csv log srt vtt html pdf tsv yaml yml"
        media = "ogg oga mp3 wav webm mp4 mov m4a aac flac mkv"
        cases = [("documents/file_1." + ext, "." + ext) for ext in (docs+" "+media).split()]
        cases += [("voice/file_9.oga","ogg"), ("voice_notes/file_2.ogg",".oga"), ("audio/test.M4A",".m4a"),
                  ("video/file_7.webm","webm"), ("videos/clip.mkv",".MKV"), ("video_notes/f-9.mp4","mp4")]
        for path, suffix in cases:
            with self.subTest(path=path):
                self.connect.reset_mock()
                raw = Reply(b"data", length="4")
                self.conn.getresponse.side_effect = [Reply({"file_id":_ID,"file_path":path,"file_size":4}),raw]
                self.assertEqual(self.api.attachment(_ID, suffix), b"data")
                self.assertEqual(self.connect.call_count, 2)
                for call in self.connect.call_args_list:
                    self.assertEqual(call.args, ("api.telegram.org",))
                    self.assertTrue(call.kwargs["context"].check_hostname)
                    self.assertEqual(call.kwargs["context"].verify_mode, ssl.CERT_REQUIRED)
                metadata, download = self.conn.request.call_args_list
                self.assertEqual(metadata.args[:2], ("POST", f"/bot{_TOKEN}/getFile"))
                self.assertEqual(json.loads(metadata.args[2]), {"file_id":_ID})
                self.assertEqual(download.args, ("GET", f"/file/bot{_TOKEN}/{path}"))
                self.assertEqual(raw.requested, [_LIMIT+1])
                self.assertEqual(self.conn.close.call_count, 2)

    def test_reject_invalid_arguments_before_request(self):
        for suffix in (None, {}, "", ".exe", "..txt", "foo.mp4", " zip", ".docm", ".png", "pdf\n"):
            with self.assertRaises(transport.TransportError):
                self.api.attachment(_ID, suffix)
        for key in (False, None, "file/x", "../id", "", "a"*513):
            with self.assertRaises(transport.TransportError):
                self.api.attachment(key, ".pdf")
        self.connect.assert_not_called()

    def test_disallow_changed_file_directory_extension_and_oversize(self):
        info = {"file_id":_ID,"file_path":"documents/file_1.pdf"}
        invalid = [dict(info, file_path=p) for p in (None,"voice/a.pdf","audio/a.pdf","documents/a.pptx",
                   "documents/a.pdf.exe","documents/a","documents/../a.pdf","documents/a%2fb.pdf",
                   "documents/a.pdf?token=x","https://example.org/a.pdf","documents/a\\b.pdf","images/a.pdf")]
        invalid.extend(dict(info, file_size=n) for n in (False,0,-1,"3",_LIMIT+1))
        invalid.extend([None,dict(info,file_id="other")])
        for item in invalid:
            self.connect.reset_mock()
            self.conn.getresponse.side_effect = [Reply(item)]
            with self.assertRaises(transport.TransportError):
                self.api.attachment(_ID, "pdf")
            self.conn.request.assert_called_once()

    def test_redirect_header_and_truncated_body(self):
        for raw in (Reply(b"abc",status=302), Reply(b"abc",length="bad"), Reply(b"abc",length=str(_LIMIT+1)),
                    Reply(b"ab",length="3"), Reply(b"abc",length="2"), Reply(b"")):
            self.connect.reset_mock()
            self.conn.getresponse.side_effect = [Reply({"file_path":"documents/a.txt","file_size":3}),raw]
            with self.assertRaises(transport.TransportError):
                self.api.attachment(_ID, "txt")
            self.assertEqual(self.conn.request.call_count, 2)
            if raw.status != 200 or raw.length not in ("3", None):
                self.assertEqual(raw.requested, [])

    def test_bound_even_if_metadata_does_not_declare_length(self):
        for n in (_LIMIT, _LIMIT+1):
            self.conn.getresponse.side_effect = [Reply({"file_path":"videos/sample.mp4"}),Reply(b"x"*n)]
            if n == _LIMIT:
                self.assertEqual(len(self.api.attachment(_ID, ".mp4")), _LIMIT)
            else:
                with self.assertRaises(transport.TransportError):
                    self.api.attachment(_ID, ".mp4")

    def test_failures_hide_token_and_original_exception_at_both_stages(self):
        for error, code in ((TimeoutError,408),(ssl.SSLError,0),(transport.HTTPException,0)):
            for stage in (0,1):
                self.conn.request.side_effect = [None]*stage+[error(_TOKEN)]
                self.conn.getresponse.side_effect = [Reply({"file_path":"audio/sample.mp3"})]
                try:
                    self.api.attachment(_ID,"mp3")
                except transport.TransportError as exc:
                    self.assertEqual(exc.code, code)
                    self.assertIsNone(exc.__context__)
                    self.assertNotIn(_TOKEN,traceback.format_exc())
                else:
                    self.fail("Ожидалась ошибка транспорта")
