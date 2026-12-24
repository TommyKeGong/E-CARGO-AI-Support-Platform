"""R1 paired local retrieval execution only; no gold, no scoring or default changes."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import httpx2
from app.evidence import identifiers
from app.evidence.excerpt_embeddings import (
    index_approved_excerpt,
    scoped_excerpt_ranker,
)
from app.evidence.onnx_encoder import PROFILE, LocalONNXEncoder
from app.evidence.service import Evidence
from app.evidence.sql_repository import chunks, exports, grants, papers
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from scoped_adapter import ScopedPairService, TraceRepository
from sqlalchemy import insert, text

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
P1_PATH = ROOT / "evaluation/mcp_scholarly_corpus/smoke_runner.py"
P1_SHA = "e0d459b88034fe4c797afe09a09bc39b3df325c106be26f134a5a5a833a6c16c"
SPEC = importlib.util.spec_from_file_location("r1_p1_fixture_helpers", P1_PATH)
p1 = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = p1
SPEC.loader.exec_module(p1)
FROZEN = {
    "queries.jsonl": "18495e9443efacc60c11cf0bdcd04cda3191fe1758d5fc5885f49f6675d80458",
    "functional-controls.jsonl": "8bbfd843da920c1aceb74f83a2a1f8a5516e128c24aa49c0b6da0993ebcc24a7",
    "synthetic-fixture-contract.json": "0cbf9dcedfd4c95f80e3b8fd3c72def2cff6064462fb0e0ec0d1dc63f1112f29",
    "PROTOCOL.md": "b5538d9bf790bfe2b3a02418001f1b2e5471d15b201554f30b13493f8d20143e",
    "manifest.json": "fae30d823cf9f5f8d2b7edd79b572499f62f64157de30da927794936b793fc5b",
}
ANNOTATION_FREEZE_SHA = (
    "98663843a0e5c882b745cc20a482ccf59cbb2fa8d8117150befe2c97a7ba941e"
)
METHODS = ("bm25", "dense", "hybrid")
CONDITIONS = ("raw", "stripped")
BUDGET = p1.BUDGET
FIXTURE_PRINCIPAL = "r1-local-reader"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pinned(name):
    raw = (HERE / name).read_bytes()
    assert sha(raw) == FROZEN[name], "frozen R1 input differs"
    return raw


def read_queries():
    rows = [json.loads(line) for line in pinned("queries.jsonl").decode().splitlines()]
    assert len(rows) == len({r["id"] for r in rows}) == 32
    assert all(
        set(r) == {"id", "question"} and 1 <= len(r["question"]) <= 512 for r in rows
    )
    return rows


def control_rows(fixture):
    rows = [
        json.loads(line)
        for line in pinned("functional-controls.jsonl").decode().splitlines()
    ]
    assert len(rows) == 18
    return [
        {"id": r["id"], "question": r["query"], "control_type": r["type"]}
        for r in rows
        if r["fixture"] == fixture
    ]


def synthetic_inputs(owner):
    doc = json.loads(pinned("synthetic-fixture-contract.json"))
    assert doc["principal"] == FIXTURE_PRINCIPAL
    approved = {}
    with owner.begin() as conn:
        for index, row in enumerate(doc["rows"]):
            body = row["text"]
            key = row["label"]
            version = sha(body.encode())
            item = Evidence(
                key,
                version,
                "p1-a",
                "Invented fixture " + key,
                body,
                "https://example.invalid/r1/" + key,
                1,
                row["doi"],
                row["isbn"],
                "Owned artificial contract fixture",
                "https://creativecommons.org/publicdomain/zero/1.0/",
            )
            approved[item.id] = p1.Approved(item, None, key, (row["principal"],))
            chunk = f"r1-fixture-{index}"
            conn.execute(
                insert(papers),
                {
                    "document_id": key,
                    "title": item.title,
                    "source_filename": key + ".test",
                    "content_hash": version,
                    "doi": item.doi,
                    "page_count": 1,
                    "rights_status": "synthetic_fixture_only",
                },
            )
            conn.execute(
                insert(chunks),
                {
                    "chunk_id": chunk,
                    "document_id": key,
                    "chunk_index": 0,
                    "chunk_text": item.text,
                    "pdf_page_index": 0,
                    "pdf_page_number": 1,
                },
            )
            conn.execute(
                insert(exports),
                {
                    "item_id": item.id,
                    "document_id": key,
                    "document_hash": version,
                    "chunk_id": chunk,
                    "start_char": 0,
                    "char_count": len(body),
                    "source_key": key,
                    "edition": version,
                    "locator": item.locator,
                    "title": item.title,
                    "canonical_url": item.url,
                    "doi": item.doi,
                    "isbn": item.isbn,
                    "attribution": item.attribution,
                    "license_url": item.license_url,
                    "external_transfer": True,
                },
            )
            conn.execute(
                insert(grants), {"principal": row["principal"], "item_id": item.id}
            )
    return approved


def _row(q, method, condition):
    return {
        "method": method,
        "condition": condition,
        "id": q["id"],
        "question_sha256": sha(q["question"].encode()),
        "search_calls": 1,
        "fetch_calls": 0,
        "query_encoder_calls": 0,
        "search_results": [],
        "fetch_results": [],
        "packed_evidence_ids": [],
        "packed_excerpt_ids": [],
        "packed_unicode_chars": 0,
        "status": "ok",
        "error": None,
        "scope_trace": None,
    }


async def run_condition(
    service, principal, approved, visible, questions, method, condition, calls
):
    rows = []
    guidance = []
    with p1.wire(service, principal) as (endpoint, auth):
        async with (
            httpx2.AsyncClient(auth=auth, trust_env=False, timeout=20) as transport,
            Client(
                streamable_http_client(endpoint, http_client=transport),
                read_timeout_seconds=20,
            ) as sdk,
        ):
            tools = (await sdk.list_tools()).tools
            assert {t.name: set(t.input_schema["properties"]) for t in tools} == {
                "search": {"query"},
                "fetch": {"id"},
            }
            for q in questions:
                row = _row(q, method, condition)
                before = calls["query"]
                try:
                    result = await sdk.call_tool("search", {"query": q["question"]})
                except Exception:  # noqa: BLE001 - sanitized no payload
                    row.update(status="error", error="search_transport")
                    row["query_encoder_calls"] = calls["query"] - before
                    row["scope_trace"] = service.last_trace
                    rows.append(row)
                    continue
                row["query_encoder_calls"] = calls["query"] - before
                row["scope_trace"] = service.last_trace
                assert row["scope_trace"] is not None
                if result.is_error:
                    fixed = identifiers.GUIDANCE in str(result.content)
                    if fixed:
                        guidance.append(result.content)
                    row.update(
                        status="error",
                        error="fixed_guidance" if fixed else "search_tool",
                    )
                    rows.append(row)
                    continue
                hits = result.structured_content["results"]
                ids = [h["id"] for h in hits]
                assert len(ids) <= BUDGET["max_search_results"] and len(ids) == len(
                    set(ids)
                )
                assert all(key in visible for key in ids)
                row["search_results"] = [approved[key].receipt() for key in ids]
                if not hits:
                    assert result.structured_content == {"results": []}
                    row["status"] = "empty"
                for key, hit in zip(ids, hits, strict=True):
                    item = approved[key]
                    assert hit == item.evidence.listing()
                    assert item.evidence.source in row["scope_trace"]["scope_sources"]
                    row["fetch_calls"] += 1
                    try:
                        got = await sdk.call_tool("fetch", {"id": key})
                    except Exception:  # noqa: BLE001 - sanitized no payload
                        row["fetch_results"].append(
                            {
                                "evidence_id": key,
                                "status": "error",
                                "error": "fetch_transport",
                            }
                        )
                        row.update(status="error", error="fetch_transport")
                        continue
                    if got.is_error:
                        row["fetch_results"].append(
                            {
                                "evidence_id": key,
                                "status": "error",
                                "error": "fetch_tool",
                            }
                        )
                        row.update(status="error", error="fetch_tool")
                        continue
                    assert got.structured_content == item.evidence.document()
                    length = len(got.structured_content["text"])
                    entry = item.receipt()
                    assert length == entry["unicode_chars"]
                    entry["status"] = "verified"
                    row["fetch_results"].append(entry)
                    if (
                        len(row["packed_evidence_ids"]) < BUDGET["max_packed"]
                        and row["packed_unicode_chars"] + length
                        <= BUDGET["max_packed_unicode_chars"]
                    ):
                        row["packed_evidence_ids"].append(key)
                        row["packed_excerpt_ids"].append(item.excerpt_id)
                        row["packed_unicode_chars"] += length
                assert row["fetch_calls"] <= BUDGET["max_fetches"]
                rows.append(row)
    if guidance:
        assert all(g == guidance[0] for g in guidance)
    return rows


def validate_controls(rows, controls):
    by_type = {r["id"]: r["control_type"] for r in controls}
    for row in rows:
        typ = by_type[row["id"]]
        trace = row["scope_trace"]
        if typ in {
            "unknown_identifier",
            "synthetic_unknown",
            "synthetic_unavailable",
            "invalid_isbn",
        }:
            assert row["status"] == "empty" and trace["scope_count"] == 0
            assert row["fetch_calls"] == row["query_encoder_calls"] == 0
        elif typ in {
            "multiple_distinct",
            "one_visible_one_hidden",
            "one_visible_one_unknown",
            "negated_multisource",
            "quotation_and_negation",
            "mixed_identifier_types",
        }:
            assert row["error"] == "fixed_guidance" and trace["scope_count"] == 0
            assert row["fetch_calls"] == row["query_encoder_calls"] == 0
        else:
            assert row["status"] == "ok" and trace["scope_count"] > 0
            assert len(trace["scope_sources"]) == 1
            if row["condition"] == "stripped":
                if typ in {
                    "pure_identifier",
                    "pure_resolver_identifier",
                    "pure_isbn",
                    "negated_single",
                }:
                    assert (
                        trace["ranking_query_sha256"] == trace["original_query_sha256"]
                    )
                    assert trace["normalization"] in {
                        "pure_identifier_or_empty",
                        "negated_reference",
                    }
                else:
                    assert trace["normalization"] == "stripped"
    for method in METHODS:
        pairs = {(r["id"], r["condition"]): r for r in rows if r["method"] == method}
        for control in controls:
            raw, clean = (pairs[(control["id"], cond)] for cond in CONDITIONS)
            # Even on pure/no-op/error controls the original-query scope cannot change.
            assert all(
                raw["scope_trace"][k] == clean["scope_trace"][k]
                for k in (
                    "scope_ids_sha256",
                    "scope_count",
                    "selected_key_sha256",
                    "scope_sources",
                )
            )
            if (
                raw["scope_trace"]["ranking_query_sha256"]
                == clean["scope_trace"]["ranking_query_sha256"]
            ):
                assert raw["search_results"] == clean["search_results"]
    return {
        "control_count": len(controls),
        "condition_method_rows": len(rows),
        "all_contract_checks_passed": True,
    }


def execute(owner, reader, approved, principal, questions, controls, model_dir):
    visible = p1.approved_set(owner, reader, approved, principal)
    encoder = LocalONNXEncoder(model_dir)
    calls = {"index": 0, "query": 0}

    def encode_excerpt(body):
        calls["index"] += 1
        return encoder.encode_query(body)

    for key in sorted(visible):
        assert index_approved_excerpt(owner, principal, key, PROFILE, encode_excerpt)
    assert calls["index"] == len(visible)
    query_rows = []
    control_receipts = []
    for method in METHODS:
        for condition in CONDITIONS:
            rank = None
            if method != "bm25":

                def encode_query(query):
                    calls["query"] += 1
                    return encoder.encode_query(query)

                rank = scoped_excerpt_ranker(reader, PROFILE, encode_query)
            service = ScopedPairService(
                TraceRepository(reader),
                condition=condition,
                scoped_dense=rank,
                retrieval_mode=method,
            )
            if questions:
                query_rows.extend(
                    asyncio.run(
                        run_condition(
                            service,
                            principal,
                            approved,
                            visible,
                            questions,
                            method,
                            condition,
                            calls,
                        )
                    )
                )
            if controls:
                control_receipts.extend(
                    asyncio.run(
                        run_condition(
                            service,
                            principal,
                            approved,
                            visible,
                            controls,
                            method,
                            condition,
                            calls,
                        )
                    )
                )
    summary = validate_controls(control_receipts, controls)
    scope_pairs = []
    for method in METHODS:
        for q in questions:
            pair = [
                r for r in query_rows if r["method"] == method and r["id"] == q["id"]
            ]
            assert len(pair) == 2
            raw, clean = pair
            a, b = raw["scope_trace"], clean["scope_trace"]
            matched = (
                a is not None
                and b is not None
                and a["scope_count"] > 0
                and len(a["scope_sources"]) == 1
                and all(
                    a[k] == b[k]
                    for k in (
                        "scope_ids_sha256",
                        "scope_count",
                        "selected_key_sha256",
                        "scope_sources",
                    )
                )
            )
            scope_pairs.append(
                {
                    "method": method,
                    "id": q["id"],
                    "identical_authorized_single_scope": matched,
                    "candidate_stripped": bool(b and b["normalization"] == "stripped"),
                }
            )
    with owner.connect() as conn:
        pg_version = conn.scalar(text("SHOW server_version"))
    return {
        "budget": BUDGET,
        "methods": list(METHODS),
        "conditions": list(CONDITIONS),
        "query_rows": query_rows,
        "scope_pairs": scope_pairs,
        "functional_controls": control_receipts,
        "control_summary": summary,
        "eligible_count": len(visible),
        "encoder_calls": calls,
        "encoder_profile": {
            "model_id": PROFILE.model_id,
            "revision": PROFILE.revision,
            "dimension": PROFILE.dimension,
        },
        "postgresql_version": pg_version,
        "protected_official_sdk": True,
        "reader_read_only": True,
        "generation_calls": 0,
        "external_ai_hosts": 0,
        "qrels_access": False,
        "scored": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--synthetic", action="store_true")
    mode.add_argument("--real", action="store_true")
    for key in ("pg-bin", "scratch", "model-dir", "out", "encoder-site-packages"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    assert sha(P1_PATH.read_bytes()) == P1_SHA
    for name in (
        "manifest.json",
        "PROTOCOL.md",
        "functional-controls.jsonl",
        "synthetic-fixture-contract.json",
    ):
        pinned(name)
    sys.path.append(str(args.encoder_site_packages.resolve(strict=True)))
    from importlib.metadata import version

    assert {p: version(p) for p in ("numpy", "onnxruntime", "tokenizers")} == {
        "numpy": "2.2.6",
        "onnxruntime": "1.24.2",
        "tokenizers": "0.22.2",
    }
    if args.real:
        base = ROOT / "evaluation/mcp_academic_scope"
        p1_args = SimpleNamespace(
            scopes=base / "scopes.json",
            manifest=base / "approved-315-manifest.json",
            metadata=base / "approved-315-metadata.jsonl",
            corpus=ROOT.parent / "p1-approved/p1-approved-315.jsonl",
            historic_corpus=ROOT.parent / "e3-frozen/corpus.jsonl",
            questions=base / "questions.jsonl",
        )
        approved, sources, _p1_questions = p1.benchmark_inputs(p1_args)
        # P1 helper verifies only its frozen question-only provenance, never labels;
        # the P1 questions are discarded and never submitted to any ranking method.
        questions = read_queries()
        controls = control_rows("real-approved-five")
        principal = p1.BENCHMARK_PRINCIPAL
    else:
        questions = []
        controls = control_rows("synthetic-contract")
        principal = FIXTURE_PRINCIPAL
    with (
        p1.pg.private_cluster(args.pg_bin.resolve(), args.scratch.resolve()) as admin,
        p1.isolated_database(admin, str(uuid.uuid4()), None) as (owner, reader, _),
    ):
        if args.real:
            p1.index_benchmark(owner, approved, sources)
        else:
            approved = synthetic_inputs(owner)
        receipt = execute(
            owner, reader, approved, principal, questions, controls, args.model_dir
        )
    receipt.update(
        {
            "scope": "real benchmark-to-self"
            if args.real
            else "owned synthetic controls only",
            "frozen_input_sha256": FROZEN,
            "annotation_frozen_external_sha256": ANNOTATION_FREEZE_SHA,
            "private_cluster_stopped": True,
            "external_transfer_authorization": False,
            "human_review_or_l1_claim": False,
            "implementation_sha256": {
                "adapter": sha((HERE / "scoped_adapter.py").read_bytes()),
                "runner": sha(Path(__file__).read_bytes()),
                "p1_helper": P1_SHA,
                "raw_service": sha(
                    (ROOT / "backend/app/evidence/service.py").read_bytes()
                ),
                "identifiers": sha(
                    (ROOT / "backend/app/evidence/identifiers.py").read_bytes()
                ),
            },
        }
    )
    if args.real:
        assert len(receipt["query_rows"]) == 192 and len(receipt["scope_pairs"]) == 96
    args.out.write_text(json.dumps(receipt, indent=2) + "\n")
    print(
        f"R1 receipt saved: {len(receipt['query_rows'])} pair query rows, {len(receipt['functional_controls'])} functional control rows."
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - sanitized failure only
        import traceback

        loc = traceback.extract_tb(exc.__traceback__)[-1]
        raise SystemExit(
            f"R1 failed: {type(exc).__name__} at line {loc.lineno}"
        ) from None
