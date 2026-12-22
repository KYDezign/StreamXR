"""No live credentials, editor, production listener, queue or model is touched."""
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from streamxr.runtime import figma_mcp_auth as auth


FIXTURE = r"""
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const {createBridge} = require('./tools/streamxr_mcp_http.cjs');
assert.throws(() => createBridge('', 0));
assert.throws(() => createBridge('x'.repeat(64), 0));
let calls = 0;
const server = createBridge(crypto.createHash('sha256').update(process.env.FAKE).digest('hex'),
  0, async msg => [{id: msg.id, jsonrpc:'2.0', result: {content:[{text:'stub'}], calls: ++calls}}]);
server.listen(0, '127.0.0.1', () => console.log(server.address().port));
process.stdin.on('end', () => process.exit(0));
process.stdin.resume();
"""


@unittest.skipUnless(shutil.which("node"), "Node required for the isolated HTTP fixture")
class McpAccessTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.logs = Path(folder.name)
        self.fake = secrets.token_hex(32)
        self.headers = {"Authorization": "Bearer " + self.fake}
        env = dict(os.environ, STREAMXR_DATA_DIR=folder.name, FAKE=self.fake)
        env.pop("STREAMXR_MCP_BEARER", None)
        child = subprocess.Popen([shutil.which("node"), "-e", FIXTURE],
                                 cwd=Path(__file__).resolve().parents[1], env=env,
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.addCleanup(self.close_fixture, child)
        self.port = int(child.stdout.readline())
        self.assertNotEqual(8766, self.port)

    @staticmethod
    def close_fixture(child):
        child.stdin.close()
        child.stdout.close()
        try:
            child.wait(timeout=4)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=4)

    def request(self, method, route, headers=None):
        client = HTTPConnection("127.0.0.1", self.port, timeout=4)
        self.addCleanup(client.close)
        body = json.dumps({"id": 1, "method": "tools/list"}) if method == "POST" else None
        client.request(method, route, body=body, headers=headers or {})
        reply = client.getresponse()
        self.addCleanup(reply.close)
        return reply

    def test_reject_before_dispatch_including_sse(self):
        for method, route in [("GET", "/health"), ("GET", "/log"), ("GET", "/sse"),
                              ("POST", "/messages"), ("POST", "/mcp"), ("POST", "/"), ("DELETE", "/mcp")]:
            with self.subTest(method=method, route=route):
                response = self.request(method, route)
                self.assertEqual(401, response.status)
                self.assertIsNone(response.getheader("Mcp-Session-Id"))
                self.assertIn("Bearer", response.getheader("WWW-Authenticate"))
        wrong = {"Authorization": "Bearer " + secrets.token_hex(32)}
        self.assertEqual(401, self.request("POST", "/mcp", wrong).status)
        self.assertEqual(401, self.request("POST", "/mcp?access_token=" + self.fake).status)
        self.assertEqual(403, self.request("POST", "/mcp", dict(self.headers, Origin="https://example.invalid")).status)
        self.assertEqual(403, self.request("POST", "/mcp", dict(self.headers, Host="example.invalid")).status)
        preflight = self.request("OPTIONS", "/mcp")
        self.assertEqual(204, preflight.status)
        self.assertIsNone(preflight.getheader("Mcp-Session-Id"))
        self.assertEqual(1, json.load(self.request("POST", "/mcp", self.headers))["result"]["calls"])

    def test_course_client_and_watchdog(self):
        def dial(host, port, timeout):
            self.assertEqual(("127.0.0.1", 8766), (host, port))
            return HTTPConnection(host, self.port, timeout=timeout)

        with patch.object(auth, "HTTPConnection", side_effect=dial), patch.object(auth, "local_key", return_value=self.fake):
            self.assertIn("ok", auth.local_request(timeout=3))
            self.assertEqual(1, auth.local_request({"id": 3, "method": "tools/list"})["result"]["calls"])
            with patch.object(auth, "local_key", return_value=secrets.token_hex(32)):
                with self.assertRaisesRegex(OSError, "401"):
                    auth.local_request()

    def test_sse_follows_authenticated_messages_and_redacts_query(self):
        stream = self.request("GET", "/sse", self.headers)
        self.assertEqual(200, stream.status)
        for _ in range(3):
            stream.readline()
        url = urlsplit(stream.readline().decode("ascii").removeprefix("data: ").strip())
        self.assertEqual(self.port, url.port)
        route = url.path + "?" + url.query
        self.assertEqual(401, self.request("POST", route).status)
        self.assertEqual(202, self.request("POST", route, self.headers).status)
        self.assertEqual(b"\n", stream.readline())
        self.assertEqual(b"event: message\n", stream.readline())
        self.assertEqual(1, json.loads(stream.readline().removeprefix(b"data: "))["result"]["calls"])
        log = self.request("GET", "/log?noise=" + self.fake, self.headers).read()
        self.assertNotIn(self.fake.encode(), log)
        self.assertNotIn(url.query.encode(), log)
        for path in self.logs.rglob("*.log"):
            self.assertNotIn(self.fake.encode(), path.read_bytes())


if __name__ == "__main__":
    unittest.main()
