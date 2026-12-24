"""Direct ASGI lifecycle tests for managed-only admission; no network or database."""

import asyncio
import json
import unittest

from app.evidence.managed_runtime import MAX_MANAGED_IN_FLIGHT, ManagedRequestAdmission


class Admission(unittest.IsolatedAsyncioTestCase):
    async def test_saturation_anonymous_health_and_cancel_release(self):
        assert MAX_MANAGED_IN_FLIGHT == 8
        occupied = asyncio.Queue()
        unblock = asyncio.Event()

        async def downstream(scope, receive, send):
            if scope["path"] == "/fixture-error":
                raise RuntimeError("Synthetic downstream error")
            if scope["path"] == "/mcp":
                await occupied.put(1)
                await unblock.wait()
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok", "more_body": False})

        app = ManagedRequestAdmission(downstream)

        async def request(path, authorized=False):
            items = []
            headers = [(b"authorization", b"Bearer fictional")] if authorized else []

            async def receive():
                return {"type": "http.disconnect"}

            async def send(message):
                items.append(message)

            await app({
                "type": "http", "method": "POST", "path": path,
                "headers": headers, "asgi": {"version": "3.0"},
                "http_version": "1.1",
            }, receive, send)
            code = items[0]["status"]
            response_headers = dict(items[0]["headers"])
            if code == 503:
                self.assertEqual(json.loads(items[1]["body"]), {"status": "temporarily_unavailable"})
                self.assertNotIn(b"www-authenticate", response_headers)
                self.assertEqual(response_headers[b"retry-after"], b"1")
                self.assertIn(b"no-store", response_headers[b"cache-control"])
            return code

        tasks = [asyncio.create_task(request("/mcp", True)) for _ in range(8)]
        try:
            for _ in tasks:
                await asyncio.wait_for(occupied.get(), timeout=2)
            self.assertEqual(await request("/mcp", True), 503)
            self.assertEqual(await request("/mcp/receipts/fictional", True), 503)
            self.assertEqual(await request("/healthz", True), 503)
            self.assertEqual(await request("/healthz"), 200)
            self.assertEqual(await request("/.well-known/oauth-protected-resource/mcp"), 200)
            # Cancelled request must return its slot without advancing any auth
            # state; a replacement enters downstream while the other seven hold.
            tasks[0].cancel()
            with self.assertRaises(asyncio.CancelledError):
                await tasks[0]
            replacement = asyncio.create_task(request("/mcp", True))
            tasks.append(replacement)
            await asyncio.wait_for(occupied.get(), timeout=2)
            self.assertEqual(await request("/mcp", True), 503)
            unblock.set()
            self.assertEqual(await asyncio.gather(*tasks[1:]), [200] * 8)
            with self.assertRaises(RuntimeError):
                await request("/fixture-error", True)
            self.assertEqual(await request("/mcp", True), 200)
        finally:
            unblock.set()
            await asyncio.gather(*tasks, return_exceptions=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
