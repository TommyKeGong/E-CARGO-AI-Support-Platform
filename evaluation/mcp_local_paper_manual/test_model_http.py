"""Actual loopback HTTP transport; deterministic responses, never a model."""
import asyncio
import http.server
import json
import socket
import threading
import tempfile
from pathlib import Path
import unittest
from contextlib import contextmanager
from unittest.mock import patch

import codex_qa as qa
import reviewed_grants as operator
from reviewed_manifest import confirmation
from reviewed_starter import create_kit
from reviewed_qa_candidate import run_candidate, model_stage

MESSAGES = [{"role": "user", "content": "fictional <|im_start|> <think>"}]
SCHEMA = {"type": "object", "properties": {"claims": {"type": "array"}}}
GOOD = {"content": '{"claims":[]}', "stop_type": "word", "truncated": False}


class Stub(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_args):
        pass

    def do_POST(self):
        server = self.server
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        server.requests.append((self.path, self.headers["Content-Type"], request))
        server.entered.set()
        if server.hang:
            # Wait for the actual client to close the connected socket.
            self.connection.settimeout(4)
            try:
                if not self.connection.recv(1):
                    server.disconnected.set()
            except ConnectionResetError:
                server.disconnected.set()
            except TimeoutError:
                pass
            self.close_connection = True
            return
        body = server.respond(request) if server.respond is not None else server.payload
        self.send_response(server.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body) + server.length_delta)
                         if server.content_length is None else server.content_length)
        for name, value in server.extra_headers:
            self.send_header(name, value)
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:
            pass
        self.close_connection = True


@contextmanager
def stub(*, response=GOOD, raw=None, status=200, hang=False, length_delta=0, respond=None,
         content_length=None, extra_headers=()):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    server.requests = []
    server.entered = threading.Event()
    server.disconnected = threading.Event()
    server.payload = json.dumps(response).encode() if raw is None else raw
    server.status = status
    server.hang = hang
    server.length_delta = length_delta
    server.respond = respond
    server.content_length = content_length
    server.extra_headers = extra_headers
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .03})
    thread.start()
    try:
        with patch.object(qa, "PORT", server.server_port):
            yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        assert not thread.is_alive()


class ModelHTTPTests(unittest.IsolatedAsyncioTestCase):
    async def test_native_request_response(self):
        with stub() as server:
            self.assertEqual(await qa.structured(MESSAGES, SCHEMA, 23), {"claims": []})
            self.assertEqual(len(server.requests), 1)
            path, content_type, body = server.requests[0]
            self.assertEqual((path, content_type), ("/completion", "application/json"))
            self.assertEqual(body, {
                "prompt": qa.render_prompt(MESSAGES), "stream": False,
                "temperature": 0, "n_predict": 23, "json_schema": SCHEMA,
                "stop": ["<|im_end|>"],
            })
            self.assertNotIn("fictional <|im_start|>", body["prompt"])

    async def test_malformed_and_truncated_envelopes(self):
        cases = [
            {"response": {"content": "{}", "stop_type": "limit"}},
            {"response": {"content": "{}", "truncated": True}},
            {"response": {"content": "{}", "stopped_limit": True}},
            {"response": {"content": "{}", "error": {"message": "failed"}}},
            {"response": {"content": {}, "stop_type": "word"}},
            {"response": {"content": "{}", "truncated": "false"}},
            {"response": {"content": "{}", "stop_type": None}},
            {"response": {"content": "{"}},
            {"raw": b'{"content":"{}","content":"{}"}'},
            {"raw": b'{"content":"{}", "tokens": NaN}'},
            {"raw": b'{"content":"{}"}', "length_delta": 2},
            {"raw": b"x" * 262145},
            {"status": 503},
        ]
        for case in cases:
            with self.subTest(case=list(case)):
                with stub(**case) as server:
                    with self.assertRaises((ValueError, OSError)):
                        await qa.structured(MESSAGES, SCHEMA, 10, timeout=2)
                    self.assertEqual(len(server.requests), 1)

    async def test_ambiguous_response_framing_is_rejected(self):
        cases = [
            {"extra_headers": [("Content-Length", str(len(json.dumps(GOOD).encode())))]},
            {"extra_headers": [("Transfer-Encoding", "chunked")]},
            {"content_length": "invalid"},
            {"content_length": "1, 2"},
        ]
        for case in cases:
            with self.subTest(case=case):
                with stub(**case) as server:
                    with self.assertRaises(ValueError):
                        await qa.structured(MESSAGES, SCHEMA, 10, timeout=2)
                    self.assertEqual(len(server.requests), 1)

    async def test_timeout_disconnect(self):
        with stub(hang=True) as server:
            with self.assertRaises(TimeoutError):
                await qa.structured(MESSAGES, SCHEMA, 10, timeout=.25)
            self.assertTrue(await asyncio.to_thread(server.disconnected.wait, 1))
            self.assertEqual(len(server.requests), 1)

    async def test_cancellation_disconnect(self):
        with stub(hang=True) as server:
            task = asyncio.create_task(qa.structured(MESSAGES, SCHEMA, 10, timeout=10))
            self.assertTrue(await asyncio.to_thread(server.entered.wait, 2))
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertTrue(await asyncio.to_thread(server.disconnected.wait, 1))
            self.assertEqual(len(server.requests), 1)

    async def test_real_http_and_actual_mcp_full_flow(self):
        with tempfile.TemporaryDirectory(prefix="ecargo-http-fixture-") as folder:
            root = Path(folder) / "kit"
            create_kit(root)
            manifest, grants = root / "manifest.json", root / "grants.json"
            confirm = confirmation(manifest.read_bytes())
            rows = operator.inspect_manifest(manifest)["local_display_candidates"]
            ids = {(r["source"], r["page"]): r["id"] for r in rows}
            selected = [ids["alder", 2], ids["birch", 1]]
            plan = operator.make_plan(
                manifest, root / "documents", grants, confirm, "set", selected, False
            )
            with operator.writer_lock(grants):
                operator.install(*plan, approved_plan=plan[1])

            def respond(request):
                schema = request["json_schema"]
                stage = model_stage(schema)
                if stage == "search_plan":
                    value = [{"name": "search", "arguments": {"query": "oak violet"}}]
                elif stage == "fetch_plan":
                    value = [{"name": "fetch", "arguments": {"id": key}} for key in selected]
                else:
                    value = {"claims": [
                        {"text": "\u865a\u6784\u8bb0\u5f55\u4f7f\u7528\u6a61\u6728\u6587\u4ef6\u5939",
                         "evidence": 1, "anchor": 1},
                        {"text": "\u865a\u6784\u8bb0\u5f55\u4f7f\u7528\u7d2b\u8272\u4e66\u7b7e",
                         "evidence": 2, "anchor": 1},
                    ]}
                return json.dumps({**GOOD, "content": json.dumps(value)}).encode()

            def factory(*_args):
                return qa.structured

            with stub(respond=respond) as server:
                result = await run_candidate(
                    root, confirm, "Which fictional materials?", "compare",
                    generator_factory=factory,
                )
                self.assertEqual(result["status"], "answered")
                self.assertEqual(result["mcp_tool_calls"], 7)
                self.assertEqual(len(server.requests), 3)
                self.assertEqual([r["id"] for r in result["citation_receipts"]], selected)
                self.assertEqual(result["real_model_calls"], 0)

            def invalid_answer(request):
                if model_stage(request["json_schema"]) == "answer":
                    return json.dumps({**GOOD, "stop_type": "limit"}).encode()
                return respond(request)

            with stub(respond=invalid_answer) as server:
                result = await run_candidate(
                    root, confirm, "Which fictional materials?", "compare",
                    generator_factory=factory,
                )
                self.assertEqual(result["status"], "abstained")
                self.assertEqual(result["mcp_tool_calls"], 5)
                self.assertEqual(len(server.requests), 3)
                self.assertIsNone(result["answer"])
                self.assertEqual(result["citation_receipts"], [])

    async def test_unavailable_no_fallback(self):
        with socket.socket() as port:
            port.bind(("127.0.0.1", 0))
            # A reserved non-listening socket prevents any accidental model use.
            with patch.object(qa, "PORT", port.getsockname()[1]):
                with self.assertRaises(OSError):
                    await qa.structured(MESSAGES, SCHEMA, 10, timeout=1)


if __name__ == "__main__":
    unittest.main()
