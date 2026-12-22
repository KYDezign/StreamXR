"""Only transport metadata can cross MCP, never a body or account details."""
from pathlib import Path
import tempfile
import unittest

from streamxr.roy import brain_mcp, qwen_mcp as q
from streamxr.roy.codex_mcp import CliFailure


class Transport(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.error=CliFailure(b'{"error":"connection error"}')

    def infer(self,*marks):
        (self.root/"net.status").write_text("\n".join(marks),encoding="ascii")
        phase,hint=q._transport(self.root,self.error)
        self.assertIn(phase,brain_mcp._ISSUES)
        if hint:
            self.assertIn(hint,brain_mcp._HINTS)
        return phase,hint

    def test_completed_error_is_not_inference(self):
        for status,phase,hint in [
                (401,"auth",""),(403,"provider","forbidden"),(429,"rate",""),
                (502,"provider","availability"),(504,"provider","availability")]:
            with self.subTest(status=status):
                self.assertEqual(self.infer("started","http_200","inference",f"inference_{status}","complete","http_200"),
                                 (phase,hint))

    def test_renewal_and_stream_are_distinct(self):
        self.assertEqual(self.infer("started","http_200"),("provider","session_only"))
        for code in ("dns","tls_chain","reset","connect_timeout","socket","post_connect"):
            marks=["tcp_ok"] if code=="post_connect" else [code]
            self.assertEqual(self.infer("started","http_200","inference",*marks),("provider",code))
        self.assertEqual(self.infer("inference","inference_200","interrupted"),("provider","stream_interrupted"))
        self.assertEqual(self.infer("inference","inference_200","complete","http_401"),("provider","stream_complete"))

    def test_unknown_metadata_is_not_forwarded(self):
        self.assertEqual(self.infer("sensitive content"),("provider","connection"))
        self.assertEqual(self.infer("x"*2048),("provider","connection"))
        self.error=CliFailure(b'{"error":"quota exceeded"}')
        self.assertEqual(self.infer("http_429"),("quota",""))
