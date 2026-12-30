"""Exercise actual stdio subprocesses and reviewed host grants; fictional only."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from mcp import Client, StdioServerParameters

import reviewed_host_stdio as host
from reviewed_starter import create_kit

SCRIPT = Path(host.__file__).resolve()


class HostTests(unittest.IsolatedAsyncioTestCase):
    calls = 0
    commands = 0

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ecargo-host-stdio-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "host"
        self.cmd("create")
        self.meta = self.cmd("inspect")
        self.confirm = self.meta["manifest_confirmation"]
        self.ids = {r["source"]: r["id"] for r in self.meta["candidates"]}
        self.active = [self.ids[k] for k in ("maple", "willow", "spruce")]

    @classmethod
    def tearDownClass(cls):
        print(f"actual subprocess SDK calls={cls.calls}; actual CLI commands={cls.commands}")

    def cmd(self, command, *args, ok=True, root=None):
        HostTests.commands += 1
        proc = subprocess.run([sys.executable, "-B", str(SCRIPT), command,
                               "--kit", str(root or self.root), *args],
                              capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        return json.loads(proc.stdout) if ok else proc.stderr

    def opts(self):
        return ["--manifest-confirmation", self.confirm, "--fictional-host-transfer"]

    def selection(self, action, ids):
        return [*self.opts(), "--action", action,
                *(flag for key in ids for flag in ("--id", key))]

    def grant(self, action="set", ids=None):
        args = self.selection(action, self.active if ids is None else ids)
        plan = self.cmd("plan", *args)
        self.cmd("apply", *args, "--confirm-plan", plan["plan_confirmation"])
        return plan

    def client(self):
        env = {k: os.environ[k] for k in ("SYSTEMROOT", "PATH", "TEMP", "TMP", "ECARGO_LOCAL_EXTRACTION_PROFILE")
               if k in os.environ}
        return Client(StdioServerParameters(
            command=sys.executable,
            args=["-B", str(SCRIPT), "serve", "--kit", str(self.root), *self.opts()],
            cwd=self.root, env=env,
        ), cache=None, read_timeout_seconds=10)

    async def call(self, c, name, args, error=False):
        res = await c.call_tool(name, args)
        HostTests.calls += 1
        self.assertEqual(res.is_error, error)
        return res.structured_content

    async def search(self, c, term):
        return (await self.call(c, "search", {"query": term}))["results"]

    async def test_same_process_three_sources_review_and_revocation(self):
        self.assertEqual(self.meta["grant_count"], 0)
        self.assertEqual(sum(r["eligible"] for r in self.meta["candidates"]), 3)
        async with self.client() as c:
            tools = (await c.list_tools()).tools
            self.assertEqual({t.name for t in tools}, {"search", "fetch"})
            self.assertTrue(all(t.annotations.read_only_hint for t in tools))
            self.assertEqual(await self.search(c, "copper"), [])
            self.grant()
            for source, term in (("maple", "copper"), ("willow", "silver"), ("spruce", "cobalt")):
                results = await self.search(c, "10.5555/fictional-host-" + source)
                self.assertEqual([x["id"] for x in results], [self.ids[source]])
                doc = await self.call(c, "fetch", {"id": self.ids[source]})
                self.assertIn(term, doc["text"])
                self.assertEqual(doc["metadata"]["pdf_page"], 1)
                self.assertEqual(doc["metadata"]["doi"], "10.5555/fictional-host-" + source)
                self.assertEqual(doc["metadata"]["edition"],
                                 next(x["edition"] for x in self.meta["candidates"]
                                      if x["source"] == source))
            for source in ("larch", "pine"):
                self.assertEqual(await self.search(c, "10.5555/fictional-host-" + source), [])
                await self.call(c, "fetch", {"id": self.ids[source]}, error=True)
            self.assertEqual(await self.search(c, "10.5555/fictional-host-absent"), [])
            self.grant("withdraw", [self.ids["willow"]])
            self.assertEqual(await self.search(c, "10.5555/fictional-host-willow"), [])
            await self.call(c, "fetch", {"id": self.ids["willow"]}, error=True)
            self.assertTrue(await self.search(c, "10.5555/fictional-host-maple"))
            self.assertTrue(await self.search(c, "10.5555/fictional-host-spruce"))

    async def test_stale_plan_denied_and_source_changed(self):
        self.grant()
        args = self.selection("withdraw", [self.ids["willow"]])
        stale = self.cmd("plan", *args)
        self.grant("withdraw", [self.ids["maple"]])
        grants = self.root / "host-grants.json"
        before = grants.read_bytes()
        self.cmd("apply", *args, "--confirm-plan", stale["plan_confirmation"], ok=False)
        self.assertEqual(grants.read_bytes(), before)
        async with self.client() as c:
            self.assertTrue(await self.search(c, "10.5555/fictional-host-spruce"))
            (self.root / "documents" / "spruce.pdf").write_bytes(b"changed")
            self.assertEqual(await self.search(c, "10.5555/fictional-host-spruce"), [])
            await self.call(c, "fetch", {"id": self.ids["spruce"]}, error=True)
        # Damaged source can be withdrawn without being read, retaining others.
        self.grant("withdraw", [self.ids["spruce"]])
        async with self.client() as c:
            self.assertTrue(await self.search(c, "10.5555/fictional-host-willow"))

    async def test_invalid_grants_fails_closed_and_local_kit_refused(self):
        self.grant()
        local = Path(self.temp.name) / "local-only"
        create_kit(local)
        self.cmd("inspect", root=local, ok=False)
        for source in ("larch", "pine"):
            self.cmd("plan", *self.selection("set", [self.ids[source]]), ok=False)
        async with self.client() as c:
            self.assertTrue(await self.search(c, "10.5555/fictional-host-maple"))
            path = self.root / "host-grants.json"
            path.write_bytes(host.grant_bytes(host.sha(host.fixture()[1]), [self.ids["larch"]]))
            self.assertEqual(await self.search(c, "10.5555/fictional-host-maple"), [])
            await self.call(c, "fetch", {"id": self.ids["larch"]}, error=True)
            await self.call(c, "fetch", {"id": self.ids["maple"]}, error=True)


if __name__ == "__main__":
    unittest.main()
