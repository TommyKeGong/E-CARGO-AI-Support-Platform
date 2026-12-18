"""Grounded response regressions through normalized and legacy fake Ollama transport."""

import json
import unittest
from collections.abc import Callable
from types import SimpleNamespace
from typing import cast

from sqlalchemy.orm import Session

from app.embeddings.local import SemanticResult
from app.rag.evidence import Evidence
from app.rag.orchestrator import GroundedRAGOrchestrator
from app.rag.providers import OllamaProvider, ProviderOutputError


class GroundedResponseContractTests(unittest.TestCase):
    evidence = Evidence("SYNTH-D", "fiction.pdf", "SYNTH-K", 7, "A synthetic result.", 0.9)
    cases = (
        (
            "valid_english",
            '{"answer":"A synthetic result.","citations":[{"evidence_ref":1}]}',
            "answered",
        ),
        (
            "valid_bilingual",
            '{"answer":"\u5408\u6210\u7ed3\u679c\u3002","citations":[{"evidence_ref":1}]}',
            "answered",
        ),
        ("declared_no_evidence", '{"answer":"","citations":[]}', "insufficient_evidence"),
        (
            "duplicate_answer",
            '{"answer":"","answer":"Fiction.","citations":[{"evidence_ref":1}]}',
            "reject",
        ),
        (
            "duplicate_citations",
            '{"answer":"Fiction.","citations":[],"citations":[{"evidence_ref":1}]}',
            "reject",
        ),
        (
            "duplicate_ref",
            '{"answer":"Fiction.","citations":[{"evidence_ref":0,"evidence_ref":1}]}',
            "reject",
        ),
        ("extra_top", '{"answer":"Fiction.","citations":[{"evidence_ref":1}],"extra":0}', "reject"),
        (
            "extra_citation",
            '{"answer":"Fiction.","citations":[{"evidence_ref":1,"page":12}]}',
            "reject",
        ),
        ("non_object", '[]', "reject"),
        ("missing_answer", '{"citations":[{"evidence_ref":1}]}', "reject"),
        ("bool_ref", '{"answer":"Fiction.","citations":[{"evidence_ref":true}]}', "reject"),
        ("fractional_ref", '{"answer":"Fiction.","citations":[{"evidence_ref":1.0}]}', "reject"),
        ("ref_out_of_scope", '{"answer":"Fiction.","citations":[{"evidence_ref":2}]}', "reject"),
        ("unreferenced_answer", '{"answer":"Fiction.","citations":[]}', "reject"),
        ("blank_with_refs", '{"answer":"","citations":[{"evidence_ref":1}]}', "reject"),
        ("malformed_json", '{"answer":"Fiction.","citations":[', "reject"),
    )

    def run_contract_case(self, mode: str, payload: str, expected: str) -> None:
        sent: list[str] = []
        paths = {"normalized": "/api/chat", "legacy": "/api/generate"}

        def requester(url: str, body: bytes, timeout: float) -> tuple[int, bytes]:
            sent.append(url)
            self.assertEqual(url, f"http://127.0.0.1:11434{paths[mode]}")
            self.assertIs(json.loads(body)["think"], False)
            self.assertGreater(timeout, 0)
            envelope: dict[str, object] = {"done_reason": "stop"}
            if mode == "normalized":
                envelope["message"] = {"content": payload}
            else:
                envelope["response"] = payload
            return 200, json.dumps(envelope).encode()

        provider = OllamaProvider(model="qwen3:4b", requester=requester)
        if mode == "legacy":
            if expected == "reject":
                with self.assertRaises(ProviderOutputError):
                    provider.generate("What is the result?", [self.evidence])
            else:
                result = provider.generate("What is the result?", [self.evidence])
                self.assertEqual(result.status, expected)
                self.assertEqual(
                    [(c.document_id, c.chunk_id, c.pdf_page_number) for c in result.citations],
                    [("SYNTH-D", "SYNTH-K", 7)] if expected == "answered" else [],
                )
        else:
            record = SimpleNamespace(document_id="SYNTH-D", chunk_id="SYNTH-K", pdf_page_number=7)
            looked_up: list[object] = []

            def scalars(query: object) -> SimpleNamespace:
                looked_up.append(query)
                return SimpleNamespace(all=lambda: [record])

            orchestrator = GroundedRAGOrchestrator(
                provider=provider,
                retriever=lambda *_args, **_kwargs: [
                    SemanticResult(
                        "SYNTH-D", "fiction.pdf", "SYNTH-K", 7, "A synthetic result.", 0.9
                    )
                ],
            )
            result = orchestrator.answer(
                cast(Session, SimpleNamespace(scalars=scalars)),
                "What is the result?",
                object(),
                top_k=3,
            )
            self.assertEqual(result.status, "provider_error" if expected == "reject" else expected)
            self.assertEqual(
                result.error_category,
                "PROVIDER_OUTPUT_ERROR"
                if expected == "reject"
                else "INSUFFICIENT_EVIDENCE" if expected == "insufficient_evidence" else None,
            )
            self.assertEqual(
                [(c.document_id, c.chunk_id, c.pdf_page_number) for c in result.citations],
                [("SYNTH-D", "SYNTH-K", 7)] if expected == "answered" else [],
            )
            self.assertEqual(len(looked_up), int(expected == "answered"))
        self.assertEqual(len(sent), 1)


def _make_case(
    mode: str, payload: str, expected: str
) -> Callable[[GroundedResponseContractTests], None]:
    def _test(self: GroundedResponseContractTests) -> None:
        self.run_contract_case(mode, payload, expected)

    return _test


for _mode in ("normalized", "legacy"):
    for _name, _payload, _expected in GroundedResponseContractTests.cases:
        setattr(
            GroundedResponseContractTests,
            f"test_{_mode}_{_name}",
            _make_case(_mode, _payload, _expected),
        )
