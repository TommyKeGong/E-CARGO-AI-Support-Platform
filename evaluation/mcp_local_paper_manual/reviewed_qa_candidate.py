"""Fictional-only natural-language QA controller wiring test.

Uses the real local in-process MCP service and an explicitly selected
scripted model double. It is not a language model, accuracy benchmark,
installed launcher, or real-corpus entry point.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from ecargo_evidence_local.mcp_adapter import make_server
from ecargo_evidence_local.service import EvidenceService
from mcp import Client

from codex_qa import answer_question
from reviewed_manifest import require
from reviewed_starter import open_reviewed_fixture, source_receipt

CASES = (
    "compare", "no-hit", "abstain", "malformed-search", "hallucinated-id",
    "invalid-citation", "malformed-answer", "unsupported-number", "uncited-dependency",
)


def model_stage(schema):
    if schema["type"] == "array":
        return schema["items"]["properties"]["name"]["enum"][0] + "_plan"
    return "answer"


class ScriptedModel:
    """Deterministic fixture responses, not natural-language understanding."""

    def __init__(self, case, evidence, question):
        require(case in CASES, "Unknown fictional test case")
        self.case = case
        self.question = question
        self.evidence = evidence
        targets = {(row.source, row.page): row.id for row in evidence.values()}
        self.target_ids = [targets["alder", 2], targets["birch", 1]]
        self.selected = []

    async def __call__(self, messages, schema, max_tokens):  # noqa: ARG002
        stage = model_stage(schema)
        require(any(self.question in message["content"] for message in messages),
                "Question missing from controller prompt")
        if stage == "search_plan":
            if self.case == "malformed-search":
                return [None]
            query = "10.5555/fictional-absent" if self.case == "no-hit" else "oak violet"
            return [{"name": "search", "arguments": {"query": query}}]
        if stage == "fetch_plan":
            candidates = schema["items"]["properties"]["arguments"]["properties"]["id"]["enum"]
            if self.case == "hallucinated-id":
                return [{"name": "fetch", "arguments": {"id": "ev1_" + "f" * 64}}]
            self.selected = [key for key in self.target_ids if key in candidates]
            # A partial comparison must never turn into a fabricated second source.
            return [{"name": "fetch", "arguments": {"id": key}} for key in self.selected]
        if self.case == "malformed-answer":
            return {"claims": [None]}
        if self.case == "abstain" or self.selected != self.target_ids:
            return {"claims": []}
        text = "\n".join(message["content"] for message in messages)
        for key in self.selected:
            require(self.evidence[key].text in text, "Expected fetched fictional excerpt missing")
        claims = [
            {"text": "\u865a\u6784\u8bb0\u5f55\u4f7f\u7528\u6a61\u6728\u6587\u4ef6\u5939",
             "evidence": 1, "anchor": 1},
            {"text": "\u865a\u6784\u8bb0\u5f55\u4f7f\u7528\u7d2b\u8272\u4e66\u7b7e",
             "evidence": 2, "anchor": 1},
        ]
        if self.case == "invalid-citation":
            claims[0]["evidence"] = 3
        elif self.case == "unsupported-number":
            claims[0]["text"] = "\u670999\u4e2a\u6587\u4ef6\u5939"
        elif self.case == "uncited-dependency":
            claims = claims[:1]
        return {"claims": claims}


def output(status, tools, stages, trace=None, answer=None, citations=None):
    return {
        "status": status,
        "fictional_only": True,
        "model_mode": "scripted_test_double",
        "real_model_calls": 0,
        "academic_accuracy_validated": False,
        "external_transfer": False,
        "mcp_tool_calls": len(tools),
        "mcp_tool_trace": list(tools),
        "model_double_calls": len(stages),
        "model_double_stages": list(stages),
        "controller_trace": list(trace or []),
        "answer": answer,
        "citation_receipts": list(citations or []),
    }


def validate_document(doc, item, ref):
    require(doc == item.document() and source_receipt(doc) == ref,
            "Exact fictional source receipt did not validate")


async def run_candidate(path, approved_confirmation, question, case, *,
                        generator_factory=ScriptedModel, after_tool=None):
    """A local fictional controller trial; hooks are only used by tests."""
    tools, stages, citations = [], [], []
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 512:
        return output("unavailable", tools, stages)
    if len(question) > 512 or case not in CASES:
        return output("unavailable", tools, stages)
    try:
        repo, evidence, current = open_reviewed_fixture(path, approved_confirmation)
        # Freeze the initially granted candidates for this question, in addition
        # to the service's live per-operation scope. A newly added grant does
        # not silently broaden this turn.
        approved = {
            key: (evidence[key], source_receipt(evidence[key].document())) for key in current
        }
        model = generator_factory(case, evidence, question)
        server = make_server(EvidenceService(repo, retrieval_mode="bm25"),
                             lambda: repo.capability)
        async with Client(server, cache=None, read_timeout_seconds=10) as client:
            async def tool(name, args):
                require(name in {"search", "fetch"}, "Unknown local tool")
                result = await client.call_tool(name, args)
                tools.append(name)
                if after_tool is not None:
                    await after_tool(name, args, len(tools))
                return {"isError": result.is_error, "structuredContent": result.structured_content}

            async def generation(messages, schema, max_tokens):
                stages.append(model_stage(schema))
                return await model(messages, schema, max_tokens)

            async def revalidate(fetched):
                # Reuse the actual fetch tool against the current grant and
                # source files. Every fetched passage is a dependency, even if
                # the generated answer does not finally cite it.
                for original, ref in fetched:
                    result = await tool("fetch", {"id": original["id"]})
                    if result["isError"]:
                        return False
                    doc = result["structuredContent"]
                    try:
                        validate_document(doc, approved[original["id"]][0], ref)
                    except (ValueError, KeyError, TypeError):
                        return False
                    if doc != original:
                        return False
                # One final scoped repository snapshot catches a grant/source
                # change between the individual MCP re-fetches. Like all local
                # grants, it cannot recall data emitted before a later change.
                current_rows = {
                    row.id: row.document() for row in repo.visible(repo.capability)
                }
                return all(current_rows.get(doc["id"]) == doc for doc, _ in fetched)

            def citation_sink(doc, ref):
                require(source_receipt(doc) == ref, "Citation receipt changed")
                citations.append(ref)

            try:
                answer, trace, dois = await answer_question(
                    question, tool, approved, generation=generation,
                    document_validator=validate_document, revalidate=revalidate,
                    citation_sink=citation_sink,
                )
            except (ValueError, TypeError, KeyError, AttributeError, AssertionError):
                return output("unavailable", tools, stages)
            if not dois or not citations:
                return output("abstained", tools, stages, trace)
            return output("answered", tools, stages, trace, answer, citations)
    except Exception:
        # Suppress implementation/fixture path details; no prior text survives
        # a failed turn, and no real-model retry or external fallback exists.
        return output("unavailable", tools, stages)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid command. Explicit fictional-model-double mode is required.\n")


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--kit", required=True, type=Path)
    parser.add_argument("--manifest-confirmation", required=True)
    parser.add_argument("--fictional-model-double", action="store_true", required=True)
    parser.add_argument("--case", choices=CASES, required=True)
    parser.add_argument("--question", required=True)
    parser.add_argument("--json", action="store_true")
    argv = list(sys.argv[1:] if argv is None else argv)
    seen = set()
    for value in argv:
        option = value.split("=", 1)[0]
        if option in {
            "--kit", "--manifest-confirmation", "--fictional-model-double", "--case",
            "--question", "--json",
        }:
            if option in seen:
                parser.error("Ambiguous repeated option")
            seen.add(option)
    args = parser.parse_args(argv)
    result = asyncio.run(run_candidate(args.kit, args.manifest_confirmation,
                                       args.question, args.case))
    if args.json:
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    else:
        print("Fictional QA controller - scripted model double, not a real model")
        if result["status"] == "answered":
            print(result["answer"])
            for ref in result["citation_receipts"]:
                print(
                    f"Fictional source: {ref['doi']} | PDF p. {ref['pdf_page']} | {ref['locator']}"
                )
                print(f"Excerpt SHA-256: {ref['excerpt_sha256']}")
        else:
            print("No answer displayed. Check the fictional kit, current grants, and test case.")
    return 1 if result["status"] == "unavailable" else 0


if __name__ == "__main__":
    raise SystemExit(main())
