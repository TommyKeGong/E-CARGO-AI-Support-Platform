"""Actual subprocess end-to-end fictional starter and explicit operator grants."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fictional_pdf import write_pdf
from reviewed_manifest import sha

STARTER = Path(__file__).with_name("reviewed_starter.py")
OPERATOR = Path(__file__).with_name("reviewed_grants.py")


class StarterTests(unittest.TestCase):
    cli_invocations = 0
    mcp_calls = 0

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ecargo-fictional-starter-test-")
        self.addCleanup(self.temp.cleanup)
        self.parent = Path(self.temp.name)
        self.root = self.parent / "fictional-kit"
        self.confirmation = None

    @classmethod
    def tearDownClass(cls):
        print(f"starter workflow CLI subprocesses={cls.cli_invocations}; "
              f"observed actual MCP calls in JSON receipts={cls.mcp_calls}")

    def run_cli(self, argv, *, code=0, json_result=True):
        StarterTests.cli_invocations += 1
        result = subprocess.run(argv, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        if json_result:
            self.assertTrue(result.stdout)
            doc = json.loads(result.stdout)
            StarterTests.mcp_calls += doc.get("mcp_tool_calls", 0)
            return doc
        return result.stdout

    def starter(self, command, *, kit=None, query=None, item_id=None,
                confirmed=None, code=0, json_result=True):
        args = [
            sys.executable, "-B", str(STARTER), command, "--kit", str(kit or self.root),
        ]
        if json_result:
            args += ["--json"]
        if command != "create":
            args += ["--manifest-confirmation", confirmed or self.confirmation]
            if command == "search":
                args += ["--query", query]
            else:
                args += ["--id", item_id]
        return self.run_cli(args, code=code, json_result=json_result)

    def operator(self, command, *, ids=(), action="set", clear=False, token=None, code=0):
        args = [
            sys.executable, "-B", str(OPERATOR), command,
            "--manifest", str(self.root / "manifest.json"),
        ]
        if command != "inspect":
            args += [
                "--source-directory", str(self.root / "documents"),
                "--grants", str(self.root / "grants.json"),
                "--manifest-confirmation", self.confirmation, "--action", action,
            ]
            for evidence_id in ids:
                args += ["--id", evidence_id]
            if clear:
                args.append("--clear")
            if token:
                args += ["--confirm-plan", token]
        return self.run_cli(args, code=code, json_result=code == 0)

    def inspect(self):
        result = self.operator("inspect")
        self.confirmation = result["manifest_confirmation"]
        self.assertEqual(result["status"], "metadata_only_not_approved")
        self.assertEqual(len(result["local_display_candidates"]), 3)
        return {(x["source"], x["page"]): x["id"]
                for x in result["local_display_candidates"]}

    def grant(self, ids):
        plan = self.operator("plan", ids=ids)
        self.operator("apply", ids=ids, token=plan["plan_confirmation"])
        return plan

    def snapshot(self, root=None):
        root = root or self.root
        return {str(p.relative_to(root)): sha(p.read_bytes()) for p in root.rglob("*")
                if p.is_file()}

    def test_create_is_deterministic_empty_and_never_overwrites(self):
        a = self.starter("create")
        self.assertEqual(a["status"], "created")
        self.assertEqual(a["grant_count"], 0)
        self.assertEqual(a["source_count"], 3)
        self.assertEqual(a["candidate_count"], 5)
        before = self.snapshot()
        second = self.parent / "another"
        b = self.starter("create", kit=second)
        self.assertEqual(a, b)
        self.assertEqual(before, self.snapshot(second))
        self.assertEqual(json.loads((self.root / "grants.json").read_bytes())["ids"], [])
        refused = self.starter("create", code=1)
        self.assertEqual(refused["status"], "unavailable")
        self.assertEqual(before, self.snapshot())

    def test_actual_full_operator_to_mcp_workflow(self):
        self.starter("create")
        ids = self.inspect()
        amber, oak, violet = ids["alder", 1], ids["alder", 2], ids["birch", 1]
        before = self.snapshot()
        self.assertEqual(self.starter("search", query="amber")["status"], "no_hit")
        self.assertEqual(self.starter("fetch", item_id=amber, code=1)["status"], "unavailable")
        plan = self.operator("plan", ids=[amber, oak, violet])
        self.assertEqual(before, self.snapshot())
        self.assertEqual(plan["added_ids"], sorted([amber, oak, violet]))
        self.operator("apply", ids=[amber, oak, violet], token=plan["plan_confirmation"])
        hit = self.starter("search", query="amber")
        self.assertEqual(hit["results"][0]["id"], amber)
        doc = self.starter("fetch", item_id=amber)
        self.assertEqual(doc["text"], "Fictional amber index cards.")
        self.assertEqual(doc["source_receipt"]["pdf_page"], 1)
        self.assertEqual(doc["source_receipt"]["excerpt_sha256"], sha(doc["text"].encode()))
        hit = self.starter("search", query="oak")
        self.assertEqual(hit["results"][0]["id"], oak)
        text = self.starter("fetch", item_id=oak, json_result=False)
        self.assertIn("Fictional oak folders.", text)
        self.assertIn("PDF p. 2", text)
        self.assertIn("Excerpt SHA-256:", text)
        self.assertIn("10.5555/fictional-alder", text)
        # Same call through JSON verifies physical page and canonical URL.
        oak_doc = self.starter("fetch", item_id=oak)
        self.assertEqual(oak_doc["source_receipt"]["pdf_page"], 2)
        self.assertTrue(oak_doc["source_receipt"]["url"].endswith("#page=2"))
        self.assertEqual(self.starter("search", query="10.5555/fictional-absent")["status"],
                         "no_hit")
        self.assertEqual(self.starter("search", query="yellow pencils")["status"], "no_hit")
        self.assertEqual(self.starter("search", query="10.5555/fictional-cedar")["status"],
                         "no_hit")
        self.assertEqual(self.starter("fetch", item_id="ev1_" + "f" * 64, code=1)["status"],
                         "unavailable")
        outdated = self.operator("plan", ids=[amber, oak])
        withdraw = self.operator("plan", action="withdraw", ids=[amber])
        self.operator("apply", action="withdraw", ids=[amber], token=withdraw["plan_confirmation"])
        revoked_bytes = (self.root / "grants.json").read_bytes()
        self.assertEqual(self.starter("search", query="amber")["status"], "no_hit")
        self.assertEqual(self.starter("fetch", item_id=amber, code=1)["status"], "unavailable")
        self.assertEqual(self.starter("fetch", item_id=violet)["text"],
                         "Fictional violet bookmarks.")
        self.operator("apply", ids=[amber, oak], token=outdated["plan_confirmation"], code=1)
        self.assertEqual((self.root / "grants.json").read_bytes(), revoked_bytes)
        clear = self.operator("plan", clear=True)
        self.operator("apply", clear=True, token=clear["plan_confirmation"])
        self.assertEqual(self.starter("search", query="oak")["status"], "no_hit")
        self.assertEqual(self.starter("fetch", item_id=violet, code=1)["status"], "unavailable")

    def test_invalid_confirmation_grants_and_manifest_never_return_text(self):
        self.starter("create")
        ids = self.inspect()
        amber = ids["alder", 1]
        self.grant([amber])
        before = self.snapshot()
        bad = self.starter("fetch", item_id=amber, confirmed="wrong", code=1)
        self.assertNotIn("text", bad)
        self.assertEqual(before, self.snapshot())
        grants = self.root / "grants.json"
        original = grants.read_bytes()
        changed = json.loads(original)
        changed["external_transfer"] = True
        grants.write_text(json.dumps(changed), encoding="utf-8")
        bad = self.starter("fetch", item_id=amber, code=1)
        self.assertNotIn("text", bad)
        self.assertEqual(bad["mcp_tool_calls"], 0)
        grants.write_bytes(original)
        manifest = self.root / "manifest.json"
        manifest.write_bytes(manifest.read_bytes() + b" ")
        refreshed = self.operator("inspect")["manifest_confirmation"]
        bad = self.starter("fetch", item_id=amber, confirmed=refreshed, code=1)
        self.assertNotIn("text", bad)
        self.assertEqual(bad["mcp_tool_calls"], 0)

    def test_source_edition_tamper_rejects_stale_id(self):
        self.starter("create")
        ids = self.inspect()
        amber = ids["alder", 1]
        self.grant([amber])
        changed = self.root / "documents" / "alder.pdf"
        write_pdf(changed, ["Fictional changed edition."])
        before = self.snapshot()
        result = self.starter("fetch", item_id=amber, code=1)
        self.assertNotIn("text", result)
        self.assertEqual(before, self.snapshot())

    def test_invalid_inputs_and_human_friendly_output(self):
        output = self.starter("create", json_result=False)
        self.assertIn("Starter created with no grants", output)
        self.assertIn("reviewed_grants.py", output)
        self.inspect()
        before = self.snapshot()
        output = self.starter("search", query="amber", json_result=False)
        self.assertIn("No approved fictional evidence found", output)
        self.assertIn("not proof of absence", output)
        result = self.starter("search", query="x" * 513, code=1)
        self.assertEqual(result["mcp_tool_calls"], 0)
        self.assertIn("1-512 characters", result["message"])
        result = self.starter("fetch", item_id="bad-id", code=1)
        self.assertEqual(result["mcp_tool_calls"], 0)
        self.assertIn("exact evidence ID", result["message"])
        self.assertEqual(before, self.snapshot())


if __name__ == "__main__":
    unittest.main()
