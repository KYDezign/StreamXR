import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from streamxr import config
from streamxr.providers.base import ProviderError
from streamxr.runtime import OllamaRuntime, get_runtime
from tests.support import IsolatedAppData


class FakeOllama(BaseHTTPRequestHandler):
    log = []

    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/version":
            self._send(200, {"version": "0.0-test"})
        elif self.path == "/api/tags":
            self._send(200, {"models": [{"name": "qwen3.5:9b", "model": "qwen3.5:9b"},
                                        {"name": "bge-m3:latest"}]})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        req = json.loads(self.rfile.read(n) or b"{}")
        FakeOllama.log.append((self.path, req))
        if req.get("model") == "missing":
            return self._send(404, {"error": "model 'missing' not found"})
        if self.path == "/api/chat":
            self._send(200, {"model": req["model"], "message": {"role": "assistant", "content": "привет"},
                             "done": True, "prompt_eval_count": 12, "eval_count": 5})
        elif self.path == "/api/embed":
            if req["model"] == "broken":
                return self._send(200, {"embeddings": []})
            self._send(200, {"model": req["model"], "embeddings": [[float(len(t))] for t in req["input"]]})
        else:
            self._send(404, {"error": "not found"})


class OllamaRuntimeTests(IsolatedAppData):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
        cls.url = "http://127.0.0.1:%d" % cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        super().setUp()
        FakeOllama.log.clear()
        self.rt = OllamaRuntime(url=self.url)

    def test_available_and_models(self):
        self.assertTrue(self.rt.is_available())
        self.assertEqual(self.rt.list_models(), ["qwen3.5:9b", "bge-m3:latest"])

    def test_chat_maps_tokens(self):
        res = self.rt.chat("qwen3.5:9b", [{"role": "user", "content": "привет"}])
        self.assertEqual((res.text, res.model), ("привет", "qwen3.5:9b"))
        self.assertEqual((res.prompt_tokens, res.completion_tokens, res.total_tokens), (12, 5, 17))
        path, req = FakeOllama.log[-1]
        self.assertEqual(path, "/api/chat")
        self.assertIs(req["stream"], False)

    def test_embed_batches_and_keeps_order(self):
        texts = ["a" * i for i in range(1, 36)]
        vectors = self.rt.embed("bge-m3", texts)
        self.assertEqual(vectors, [[float(i)] for i in range(1, 36)])
        self.assertEqual([p for p, _ in FakeOllama.log], ["/api/embed", "/api/embed"])
        self.assertEqual([len(r["input"]) for _, r in FakeOllama.log], [32, 3])

    def test_embed_empty_list_makes_no_request(self):
        self.assertEqual(self.rt.embed("bge-m3", []), [])
        self.assertEqual(FakeOllama.log, [])

    def test_embed_unexpected_answer(self):
        with self.assertRaises(ProviderError):
            self.rt.embed("broken", ["x"])

    def test_missing_model_gives_pull_hint(self):
        with self.assertRaises(ProviderError) as cm:
            self.rt.chat("missing", [{"role": "user", "content": "x"}])
        self.assertIn("ollama pull missing", cm.exception.hint)

    def test_unreachable_server(self):
        rt = OllamaRuntime(url="http://127.0.0.1:1")
        self.assertFalse(rt.is_available())
        with self.assertRaises(ProviderError) as cm:
            rt.chat("m", [])
        self.assertIn("Ollama", cm.exception.message)

    def test_url_comes_from_config(self):
        config.save({"local": {"ollama": {"url": self.url}}})
        self.assertTrue(OllamaRuntime().is_available())

    def test_get_runtime(self):
        self.assertIsInstance(get_runtime(), OllamaRuntime)
        with self.assertRaises(ProviderError):
            get_runtime("nope")


if __name__ == "__main__":
    unittest.main()
