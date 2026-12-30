"""Fictional model-double QA with real in-process MCP tools and live grants."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import reviewed_grants as operator
from fictional_pdf import write_pdf
from reviewed_manifest import confirmation
from reviewed_qa_candidate import ScriptedModel, model_stage, run_candidate
from reviewed_starter import create_kit

SCRIPT = Path(__file__).with_name("reviewed_qa_candidate.py")
QUESTION = "What fictional materials are described on Alder page 2 and Birch page 1?"


class QATests(unittest.IsolatedAsyncioTestCase):
    mcp_calls = 0
    double_calls = 0
    cli_commands = 0

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ecargo-fictional-qa-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "kit"
        create_kit(self.root)
        self.manifest = self.root / "manifest.json"
        self.grants = self.root / "grants.json"
        self.confirm = confirmation(self.manifest.read_bytes())
        self.directory = self.root / "documents"
        meta = operator.inspect_manifest(self.manifest)
        ids = {(x["source"], x["page"]): x["id"] for x in meta["local_display_candidates"]}
        self.oak, self.violet, self.amber = ids["alder", 2], ids["birch", 1], ids["alder", 1]

    @classmethod
    def tearDownClass(cls):
        print(f"fictional QA actual MCP tool calls={cls.mcp_calls}; "
              f"scripted model calls={cls.double_calls}; CLI subprocesses={cls.cli_commands}")

    def grant(self, ids, action="set"):
        plan = operator.make_plan(
            self.manifest, self.directory, self.grants, self.confirm, action, ids, False,
        )
        with operator.writer_lock(self.grants):
            operator.install(*plan, approved_plan=plan[1])

    def record(self, result):
        QATests.mcp_calls += result["mcp_tool_calls"]
        QATests.double_calls += result["model_double_calls"]
        self.assertEqual(result["model_mode"], "scripted_test_double")
        self.assertEqual(result["real_model_calls"], 0)
        self.assertFalse(result["academic_accuracy_validated"])
        self.assertFalse(result["external_transfer"])
        return result

    async def run_case(self, case="compare", **kwargs):
        # The actual provider request is forbidden even if a bug attempts an
        # implicit fallback; the MCP service remains real.
        with patch(
            "codex_qa.model_request", side_effect=AssertionError("No real model allowed")
        ) as actual_model:
            result = await run_candidate(self.root, self.confirm, QUESTION, case, **kwargs)
        actual_model.assert_not_called()
        return self.record(result)

    def denied(self, result, status=None):
        self.assertIn(result["status"], ("unavailable", "abstained"))
        if status is not None:
            self.assertEqual(result["status"], status)
        self.assertIsNone(result["answer"])
        self.assertEqual(result["citation_receipts"], [])

    async def test_actual_multi_source_claim_and_citations(self):
        self.grant([self.oak, self.violet, self.amber])
        result = await self.run_case()
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["mcp_tool_trace"], ["search"] + ["fetch"] * 6)
        self.assertEqual(result["model_double_stages"], ["search_plan", "fetch_plan", "answer"])
        self.assertEqual(result["controller_trace"],
                         ["search", "fetch", "fetch", "revalidate_before_answer",
                          "revalidate_after_answer"])
        cited = result["citation_receipts"]
        self.assertEqual([r["id"] for r in cited], [self.oak, self.violet])
        self.assertEqual([r["pdf_page"] for r in cited], [2, 1])
        self.assertEqual([r["doi"] for r in cited],
                         ["10.5555/fictional-alder", "10.5555/fictional-birch"])
        self.assertIn("10.5555/fictional-alder", result["answer"])
        self.assertIn("10.5555/fictional-birch", result["answer"])
        self.assertNotIn(self.amber, str(cited))

    async def test_explicit_abstain_and_no_hit(self):
        empty = await self.run_case()
        self.denied(empty, "abstained")
        self.assertEqual(empty["mcp_tool_trace"], ["search"])
        self.assertEqual(empty["model_double_stages"], ["search_plan"])
        self.grant([self.oak, self.violet])
        nohit = await self.run_case("no-hit")
        self.denied(nohit, "abstained")
        self.assertEqual(nohit["mcp_tool_trace"], ["search"])
        abstained = await self.run_case("abstain")
        self.denied(abstained, "abstained")
        self.assertEqual(abstained["model_double_stages"], ["search_plan", "fetch_plan", "answer"])
        self.assertEqual(abstained["mcp_tool_trace"], ["search"] + ["fetch"] * 4)

    async def test_invalid_model_shapes_ids_citations_and_numbers(self):
        self.grant([self.oak, self.violet, self.amber])
        malformed = await self.run_case("malformed-search")
        self.denied(malformed, "unavailable")
        self.assertEqual(malformed["mcp_tool_calls"], 0)
        hallucinated = await self.run_case("hallucinated-id")
        self.denied(hallucinated, "unavailable")
        self.assertEqual(hallucinated["mcp_tool_trace"], ["search"])
        for case in ("invalid-citation", "malformed-answer", "unsupported-number"):
            with self.subTest(case=case):
                result = await self.run_case(case)
                self.denied(result, "abstained")
                self.assertIn("answer", result["model_double_stages"])

    async def test_live_revocation_between_turns(self):
        self.grant([self.oak, self.violet])
        first = await self.run_case()
        self.assertEqual(first["status"], "answered")
        self.grant([self.violet], action="withdraw")
        second = await self.run_case()
        self.denied(second, "abstained")
        self.assertEqual(second["mcp_tool_trace"], ["search", "fetch", "fetch"])
        self.assertNotIn(self.violet, str(second["citation_receipts"]))

    async def test_new_grant_after_search_only_affects_later_turn(self):
        self.grant([self.oak])

        async def after_tool(name, args, count):
            if name == "search" and count == 1:
                self.grant([self.oak, self.violet])

        first = await self.run_case(after_tool=after_tool)
        self.denied(first, "abstained")
        self.assertEqual(first["mcp_tool_trace"], ["search", "fetch", "fetch"])
        second = await self.run_case()
        self.assertEqual(second["status"], "answered")
        self.assertEqual([r["id"] for r in second["citation_receipts"]],
                         [self.oak, self.violet])

    async def test_revocation_after_initial_fetches_blocks_answer_generation(self):
        self.grant([self.oak, self.violet])

        async def after_tool(name, args, count):
            if name == "fetch" and count == 3:
                self.grant([self.violet], action="withdraw")

        result = await self.run_case(after_tool=after_tool)
        self.denied(result, "abstained")
        self.assertEqual(result["model_double_stages"], ["search_plan", "fetch_plan"])
        self.assertIn("revalidate_before_answer", result["controller_trace"])

    async def test_revocation_during_generation_withholds_all_claims(self):
        self.grant([self.oak, self.violet])

        def generator(case, evidence, question):
            model = ScriptedModel(case, evidence, question)

            async def generate(messages, schema, tokens):
                result = await model(messages, schema, tokens)
                if model_stage(schema) == "answer":
                    self.grant([self.violet], action="withdraw")
                return result
            return generate

        result = await self.run_case(generator_factory=generator)
        self.denied(result, "abstained")
        self.assertIn("answer", result["model_double_stages"])
        self.assertIn("revalidate_after_answer", result["controller_trace"])

    async def test_uncited_fetched_dependency_revoked_at_last_refetch(self):
        self.grant([self.oak, self.violet])

        async def after_tool(name, args, count):
            # Last refetch succeeded, then withdraw the uncited dependency.
            # The final repository snapshot must catch it before rendering.
            if name == "fetch" and count == 7:
                self.grant([self.violet], action="withdraw")

        result = await self.run_case("uncited-dependency", after_tool=after_tool)
        self.denied(result, "abstained")
        self.assertEqual(result["mcp_tool_calls"], 7)
        self.assertIn("revalidate_after_answer", result["controller_trace"])

    async def test_source_version_change_after_fetch_and_before_new_turn(self):
        self.grant([self.oak, self.violet])

        async def after_tool(name, args, count):
            if name == "fetch" and count == 3:
                write_pdf(self.directory / "alder.pdf", ["Fictional new edition."])

        result = await self.run_case(after_tool=after_tool)
        self.denied(result, "abstained")
        self.assertNotIn("answer", result["model_double_stages"])
        again = await self.run_case()
        self.denied(again, "unavailable")
        self.assertEqual(again["mcp_tool_calls"], 0)
        self.assertEqual(again["model_double_calls"], 0)

    async def test_source_version_change_during_answer_withholds_all_claims(self):
        self.grant([self.oak, self.violet])

        def generator(case, evidence, question):
            model = ScriptedModel(case, evidence, question)

            async def generate(messages, schema, tokens):
                result = await model(messages, schema, tokens)
                if model_stage(schema) == "answer":
                    write_pdf(self.directory / "birch.pdf", ["Fictional changed edition."])
                return result
            return generate

        result = await self.run_case(generator_factory=generator)
        self.denied(result, "abstained")
        self.assertIn("answer", result["model_double_stages"])
        self.assertIn("revalidate_after_answer", result["controller_trace"])

    def cli(self, *, explicit=True, case="compare", code=0):
        argv = [
            sys.executable, "-B", str(SCRIPT), "--kit", str(self.root),
            "--manifest-confirmation", self.confirm, "--case", case,
            "--question", QUESTION, "--json",
        ]
        if explicit:
            argv.append("--fictional-model-double")
        QATests.cli_commands += 1
        process = subprocess.run(argv, capture_output=True, text=True, timeout=30)
        self.assertEqual(process.returncode, code, process.stdout + process.stderr)
        return json.loads(process.stdout) if code in (0, 1) else process

    async def test_actual_cli_requires_explicit_double_and_preserves_grants(self):
        self.grant([self.oak, self.violet])
        before = self.grants.read_bytes()
        result = self.record(self.cli())
        self.assertEqual(result["status"], "answered")
        self.assertEqual([r["id"] for r in result["citation_receipts"]],
                         [self.oak, self.violet])
        self.assertEqual(before, self.grants.read_bytes())
        denied = self.cli(explicit=False, code=2)
        self.assertEqual(denied.stdout, "")
        result = self.record(self.cli(case="hallucinated-id", code=1))
        self.denied(result)
        self.assertEqual(before, self.grants.read_bytes())


if __name__ == "__main__":
    unittest.main()
