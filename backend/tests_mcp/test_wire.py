"""Real SDK client across a real loopback socket. No provider dependencies installed."""

import asyncio
import json
import os
import socket
import sys
import threading
import time
import unittest
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

import uvicorn
from mcp import Client

from app.evidence.local_preview import preview_app, sample_releases


class WireTests(unittest.TestCase):
    def test_public_tool_contract_from_sdk_client(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            app = preview_app(port)
            server = uvicorn.Server(
                uvicorn.Config(app, log_level="error", access_log=False, proxy_headers=False)
            )
            thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            thread.start()
            try:
                for _ in range(200):
                    if server.started:
                        break
                    time.sleep(0.025)
                self.assertTrue(server.started, "Local preview did not start")
                asyncio.run(self.check_protocol(port))
            finally:
                server.should_exit = True
                thread.join(timeout=8)
                self.assertFalse(thread.is_alive())

    async def check_protocol(self, port):
        url = f"http://127.0.0.1:{port}/mcp"
        calls = 0
        trace = []
        sampling_calls = []

        async def never_sample(*args, **kwargs):
            sampling_calls.append(1)
            raise AssertionError("Unexpected sampling")

        async with Client(url, sampling_callback=never_sample, read_timeout_seconds=10) as client:
            listing = await client.list_tools()
            self.assertEqual({t.name for t in listing.tools}, {"search", "fetch"})
            for t in listing.tools:
                self.assertTrue(t.annotations.read_only_hint)
                self.assertIsNotNone(t.output_schema)

            async def call(name, args, error=False):
                nonlocal calls
                calls += 1
                res = await client.call_tool(name, args)
                self.assertEqual(res.is_error, error, res.content)
                trace.append(
                    {
                        "tool": name,
                        "error": res.is_error,
                        "output_fields": sorted(res.structured_content or {}),
                        "result_count": (
                            len(res.structured_content["results"])
                            if not error and name == "search"
                            else None
                        ),
                    }
                )
                if error:
                    return res.content[0].text
                self.assertEqual(len(res.content), 1)
                self.assertEqual(json.loads(res.content[0].text), res.structured_content)
                return res.structured_content

            alpha = await call("search", {"query": "amber"})
            self.assertEqual(len(alpha["results"]), 1)
            item = alpha["results"][0]
            self.assertEqual(set(item), {"id", "title", "url"})
            document = await call("fetch", {"id": item["id"]})
            self.assertEqual(document["url"], item["url"])
            self.assertEqual(document["metadata"]["edition"], "sample-v1")
            self.assertIn("amber", document["text"])
            opener = build_opener(ProxyHandler({}))
            with opener.open(item["url"], timeout=5) as cited:
                self.assertEqual(cited.status, 200)
                self.assertIn(document["text"], cited.read().decode("utf-8"))

            unknown = "ev1_" + "0" * 64
            denied = sample_releases(port)[2].evidence.id
            self.assertEqual(
                await call("fetch", {"id": denied}, True),
                await call("fetch", {"id": unknown}, True),
            )
            for query in ("no-such-word", "teal", "10.5555/forbidden"):
                self.assertEqual(await call("search", {"query": query}), {"results": []})
            await call("search", {"query": " "}, True)
            await call("search", {"query": "x" * 513}, True)
            for _ in range(2):
                found = (await call("search", {"query": "dividers"}))["results"][0]
                self.assertIn("green", (await call("fetch", {"id": found["id"]}))["text"])
            results = await asyncio.gather(*(call("search", {"query": "amber"}) for _ in range(3)))
            self.assertTrue(all(r == alpha for r in results))
        self.assertEqual(calls, 16)
        self.assertEqual(sampling_calls, [])
        if path := os.environ.get("ECARGO_MCP_SYNTHETIC_TRACE"):
            Path(path).write_text(
                json.dumps(
                    {
                        "corpus": "invented fixtures only",
                        "transport": "loopback Streamable HTTP",
                        "sdk": "mcp==2.4.1",
                        "tools": sorted(t.name for t in listing.tools),
                        "sdk_tool_calls": calls,
                        "sdk_sampling_callbacks": len(sampling_calls),
                        "citation_http_status": cited.status,
                        "events": trace,
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
        for mod in ("app.rag.providers", "app.rag.orchestrator", "app.embeddings.local"):
            self.assertNotIn(mod, sys.modules)
