"""Deterministic worker-limit check using the real SDK's in-process client."""

import asyncio
import threading
import unittest

from mcp import Client

from app.evidence.local_preview import READER, sample_releases
from app.evidence.mcp_adapter import make_server
from app.evidence.service import EvidenceService, MemoryRepository


class CapacityTest(unittest.IsolatedAsyncioTestCase):
    async def test_fifth_busy_does_not_enter_ranker_and_later_calls_recover(self):
        lock = threading.Lock()
        all_entered = threading.Event()
        release = threading.Event()
        hits = 0

        def wait_in_ranker(query, rows):
            nonlocal hits
            with lock:
                hits += 1
                if hits == 4:
                    all_entered.set()
            if not release.wait(8):
                raise RuntimeError("Timed out")
            return []

        svc = EvidenceService(MemoryRepository(sample_releases(8765)), wait_in_ranker)
        server = make_server(svc, lambda: READER)
        async with Client(server, read_timeout_seconds=10) as client:

            async def search():
                return await client.call_tool("search", {"query": "amber"})

            tasks = [asyncio.create_task(search()) for _ in range(4)]
            try:
                self.assertTrue(await asyncio.to_thread(all_entered.wait, 5))
                fifth = await search()
                self.assertTrue(fifth.is_error)
                self.assertIn("busy", fifth.content[0].text)
                self.assertEqual(hits, 4)
            finally:
                release.set()
                results = await asyncio.gather(*tasks)
            self.assertTrue(all(not r.is_error for r in results))
            self.assertFalse((await search()).is_error)
            self.assertEqual(hits, 5)
