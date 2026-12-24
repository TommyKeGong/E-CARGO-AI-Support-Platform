"""P2 retrieval-only three-arm benchmark. Synthetic preflight; no gold or scoring."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import logging
import re
import sys
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace

from app.evidence import identifiers
from app.evidence.excerpt_embeddings import (
    index_approved_excerpt,
    scoped_excerpt_ranker,
)
from app.evidence.onnx_encoder import PROFILE, LocalONNXEncoder
from app.evidence.service import Evidence
from app.evidence.sql_repository import chunks, exports, grants, papers
from sqlalchemy import insert, text

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
R1 = ROOT / "evaluation/mcp_scoped_query_pairs"
ADAPTER_SHA = "4975f38bd1c2662b50110383dea5757b29f9478a8d3474689388de3a11b58a1a"
R1_RUN_SHA = "b213eab0006386062563e2e21bef646a1337dcb331cd7cd8bdc420d16ed0ca0c"
assert (
    hashlib.sha256((R1 / "scoped_adapter.py").read_bytes()).hexdigest() == ADAPTER_SHA
)
assert hashlib.sha256((R1 / "run.py").read_bytes()).hexdigest() == R1_RUN_SHA
sys.path.insert(0, str(R1))
spec = importlib.util.spec_from_file_location("p2_r1_helpers", R1 / "run.py")
r1 = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = r1
spec.loader.exec_module(r1)
p1 = r1.p1
BUDGET = p1.BUDGET
METHODS = r1.METHODS
ARMS = {
    "B": ("broad_query", "raw"),
    "N0": ("narrow_question", "raw"),
    "N1": ("narrow_question", "stripped"),
}
PRINCIPAL = "p2-local-benchmark-reader"
OTHER = "p2-other"
Q_SHA = "a8f14a08a3a7ebb62c8b809891839e93d2cf36084c896ae7d7c2e7cf9277a857"
PROTOCOL_SHA = "088325718c1bb3d5bcabfc98f193cdda8f9e7a45743e6010f774326dda2e223e"
NEW_PINS = {
    "metadata": "97c79744b4fdf3de692421f05435481b6e57e180f46bb1f8f3314534c81855a4",
    "private": "539248c57850e9a28faae049c77b0355583c30d4f07e540c5d5e63fb62e48b32",
    "receipt": "f1ee99edbf74e9d79119e9d3af0bd43ecf2c2c19240e0752cb3400d39c6a7faf",
    "pdf": "774f4991be07f83bc3fb10902b75150a19920ae159fa4d0d32fb8cbf59ed7167",
}
NEW_KEY = "gmraccf"
NEW_DOI = "10.26599/TST.2023.9010145"
NEW_PDF_URL = "https://www.sciopen.com/local/article_pdf/" + NEW_DOI + ".pdf"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class P2Approved:
    evidence: Evidence
    excerpt_id: str
    recipients: tuple[str, ...]
    normalized_page_sha256: str
    start_char: int
    end_char: int

    def receipt(self):
        base = p1.Approved(
            self.evidence, None, self.excerpt_id, self.recipients
        ).receipt()
        base.update(
            locator=self.evidence.locator,
            normalized_page_sha256=self.normalized_page_sha256,
            start_char=self.start_char,
            end_char=self.end_char,
        )
        return base


def read_questions():
    raw = (HERE / "query-only.jsonl").read_bytes()
    assert sha(raw) == Q_SHA
    rows = [json.loads(line) for line in raw.decode().splitlines()]
    assert len(rows) == len({r["id"] for r in rows}) == 8
    assert all(set(r) == {"id", "broad_query", "narrow_question"} for r in rows)
    assert all(
        1 <= len(r[k]) <= 512 for r in rows for k in ("broad_query", "narrow_question")
    )
    assert all(not identifiers.occurrences(r["broad_query"]) for r in rows)
    return rows


def synthetic_fixture(owner):
    approved = {}
    for i in range(1, 8):
        paper = f"fiction-{i}"
        doi = f"10.5555/p2-fiction-{i}"
        entries = [
            f"Fictional role assignment project model with resource group number {i}."
        ]
        if i == 6:
            entries += [
                "Fictional sixth source: an alternate role assignment process for the work."
            ]
        page = " ".join(entries)
        edition = sha(page.encode())
        source_principal = OTHER if i == 7 else PRINCIPAL
        with owner.begin() as conn:
            conn.execute(
                insert(papers),
                {
                    "document_id": paper,
                    "title": "Synthetic " + paper,
                    "source_filename": paper + ".test",
                    "content_hash": edition,
                    "doi": doi,
                    "page_count": 1,
                    "rights_status": "synthetic_fixture_only",
                },
            )
            low = 0
            for j, body in enumerate(entries, 1):
                high = low + len(body)
                item = Evidence(
                    paper,
                    edition,
                    f"p1:{low}-{high}",
                    "Synthetic " + paper,
                    body,
                    "https://example.invalid/p2/" + paper,
                    1,
                    doi,
                    None,
                    "Owned synthetic fixture",
                    "https://creativecommons.org/publicdomain/zero/1.0/",
                )
                key = f"{paper}-{j}"
                approved[item.id] = P2Approved(
                    item, key, (source_principal,), edition, low, high
                )
                conn.execute(
                    insert(chunks),
                    {
                        "chunk_id": key,
                        "document_id": paper,
                        "chunk_index": j - 1,
                        "chunk_text": item.text,
                        "pdf_page_index": 0,
                        "pdf_page_number": 1,
                    },
                )
                conn.execute(
                    insert(exports),
                    {
                        "item_id": item.id,
                        "document_id": paper,
                        "document_hash": edition,
                        "chunk_id": key,
                        "start_char": 0,
                        "char_count": len(body),
                        "source_key": paper,
                        "edition": edition,
                        "locator": item.locator,
                        "title": item.title,
                        "canonical_url": item.url,
                        "doi": doi,
                        "attribution": item.attribution,
                        "license_url": item.license_url,
                        "external_transfer": True,
                    },
                )
                conn.execute(
                    insert(grants), {"principal": source_principal, "item_id": item.id}
                )
                low = high + 1
    questions = [
        {
            "id": "S1",
            "broad_query": "How is role assignment modeled for a project?",
            "narrow_question": "DOI 10.5555/p2-fiction-6\nHow does the assignment process organize work?",
        },
        {
            "id": "S2",
            "broad_query": "How is role assignment modeled for a project?",
            "narrow_question": "DOI 10.5555/p2-fixture-missing\nHow does the assignment process organize work?",
        },
        {
            "id": "S3",
            "broad_query": "How is role assignment modeled for a project?",
            "narrow_question": "DOI 10.5555/p2-fiction-7\nHow does the assignment process organize work?",
        },
    ]
    return approved, questions


def execute(owner, reader, approved, questions, model_dir):
    visible = p1.approved_set(owner, reader, approved, PRINCIPAL)
    encoder = LocalONNXEncoder(model_dir)
    calls = {"index": 0, "query": 0}

    def encode_excerpt(body):
        calls["index"] += 1
        return encoder.encode_query(body)

    for key in sorted(visible):
        assert index_approved_excerpt(owner, PRINCIPAL, key, PROFILE, encode_excerpt)
    assert calls["index"] == len(visible)
    rows = []
    for method in METHODS:
        for arm, (field, condition) in ARMS.items():
            queries = [{"id": q["id"], "question": q[field]} for q in questions]
            rank = None
            if method != "bm25":

                def encode_query(query):
                    calls["query"] += 1
                    return encoder.encode_query(query)

                rank = scoped_excerpt_ranker(reader, PROFILE, encode_query)
            service = r1.ScopedPairService(
                r1.TraceRepository(reader),
                condition=condition,
                scoped_dense=rank,
                retrieval_mode=method,
            )
            arm_rows = asyncio.run(
                r1.run_condition(
                    service,
                    PRINCIPAL,
                    approved,
                    visible,
                    queries,
                    method,
                    condition,
                    calls,
                )
            )
            for row in arm_rows:
                row["arm"] = arm
            rows.extend(arm_rows)

    pairs = []
    for method in METHODS:
        for q in questions:
            by_arm = {
                r["arm"]: r
                for r in rows
                if r["method"] == method and r["id"] == q["id"]
            }
            broad, n0, n1 = (by_arm[name] for name in ("B", "N0", "N1"))
            assert broad["question_sha256"] == sha(q["broad_query"].encode())
            assert (
                n0["question_sha256"]
                == n1["question_sha256"]
                == sha(q["narrow_question"].encode())
            )
            a, b = (r["scope_trace"] for r in (n0, n1))
            scope_fields = (
                "scope_count",
                "scope_ids_sha256",
                "selected_key_sha256",
                "scope_sources",
            )
            identical = bool(a and b and all(a[k] == b[k] for k in scope_fields))
            narrow_single = (
                identical and a["scope_count"] > 0 and len(a["scope_sources"]) == 1
            )
            pairs.append(
                {
                    "method": method,
                    "id": q["id"],
                    "identical_authorized_scope": identical,
                    "narrow_single_source": narrow_single,
                    "candidate_stripped": bool(b and b["normalization"] == "stripped"),
                    "broad_authorized_scope_count": broad["scope_trace"]["scope_count"],
                }
            )
    return {
        "rows": rows,
        "scope_pairs": pairs,
        "budget": BUDGET,
        "methods": list(METHODS),
        "arms": list(ARMS),
        "eligible_count": len(visible),
        "catalog_count": len(approved),
        "reader_read_only": True,
        "encoder_calls": calls,
        "encoder_profile": {
            "model_id": PROFILE.model_id,
            "revision": PROFILE.revision,
            "dimension": PROFILE.dimension,
        },
        "generation_calls": 0,
        "external_ai_hosts": 0,
        "qrels_access": False,
        "scored": False,
        "protected_official_sdk": True,
    }


def run_synthetic(args):
    with (
        p1.pg.private_cluster(args.pg_bin.resolve(), args.scratch.resolve()) as admin,
        p1.isolated_database(admin, str(uuid.uuid4()), None) as (owner, reader, _),
    ):
        approved, questions = synthetic_fixture(owner)
        result = execute(owner, reader, approved, questions, args.model_dir)
        for method in METHODS:
            rows = {
                (r["id"], r["arm"]): r for r in result["rows"] if r["method"] == method
            }
            for q in questions:
                row = rows[q["id"], "B"]
                assert row["scope_trace"]["scope_count"] == 7
                assert "fiction-7" not in row["scope_trace"]["scope_sources"]
            for arm in ("N0", "N1"):
                selected = rows["S1", arm]
                assert selected["scope_trace"]["scope_sources"] == ["fiction-6"]
                assert selected["scope_trace"]["scope_count"] == 2
                assert selected["status"] == "ok"
                for control in ("S2", "S3"):
                    empty = rows[control, arm]
                    assert empty["status"] == "empty" and empty["fetch_calls"] == 0
                    assert empty["scope_trace"]["scope_count"] == 0
            assert rows["S1", "N1"]["scope_trace"]["normalization"] == "stripped"
            assert rows["S1", "N1"]["scope_trace"]["ranking_query_sha256"] == sha(
                b"How does the assignment process organize work?"
            )
        assert len(result["rows"]) == 27
        assert all(p["identical_authorized_scope"] for p in result["scope_pairs"])
        with owner.connect() as conn:
            result["postgresql_version"] = conn.scalar(text("SHOW server_version"))
    result["private_cluster_stopped"] = True
    result["synthetic_scope_controls_passed"] = True
    return result


def _verified(path, digest):
    raw = path.read_bytes()
    assert sha(raw) == digest, "independently frozen source/artifact differs"
    return raw


def real_bank():
    """Rebuild the fixed 315+69 local bank, without ranking or reading labels."""
    import pypdf

    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    assert pypdf.__version__ == "6.21.4"
    base = ROOT / "evaluation/mcp_academic_scope"
    p1_args = SimpleNamespace(
        scopes=base / "scopes.json",
        manifest=base / "approved-315-manifest.json",
        metadata=base / "approved-315-metadata.jsonl",
        corpus=ROOT.parent / "p1-approved/p1-approved-315.jsonl",
        historic_corpus=ROOT.parent / "e3-frozen/corpus.jsonl",
        questions=base / "questions.jsonl",
    )
    historical, sources, _ = p1.benchmark_inputs(p1_args)
    assert len(historical) == 315
    # Recompute physical normalized-page hashes for the historical rows as well;
    # P1 approved identities and exact bodies are retained, only the local grant
    # principal changes within this distinct benchmark.
    previous = {}
    for key, source in sources.items():
        source_pdf = (ROOT / source["pdf_path"]).resolve(strict=True)
        _verified(source_pdf, source["edition"])
        pdf = pypdf.PdfReader(source_pdf)
        assert len(pdf.pages) == source["pages"]
        items = [entry for entry in historical.values() if entry.evidence.source == key]
        pages = {
            n: p1._normalize(pdf.pages[n - 1].extract_text())
            for n in {x.evidence.page for x in items}
        }
        for entry in items:
            item = entry.evidence
            m = re.fullmatch(r"p(\d+):(\d+)-(\d+)", item.locator)
            assert m is not None
            page, low, high = map(int, m.groups())
            assert page == item.page
            assert item.text == pages[page][low:high]
            previous[item.id] = P2Approved(
                item,
                entry.excerpt_id,
                (PRINCIPAL,),
                sha(pages[page].encode()),
                low,
                high,
            )
    assert len(previous) == 315

    meta_path = ROOT / "evaluation/mcp_gmraccf_pool/approved-metadata.jsonl"
    receipt_path = ROOT / "evaluation/mcp_gmraccf_pool/approved-receipt.json"
    private_path = ROOT.parent / "p2-frozen-local/gmraccf-approved.jsonl"
    pdf_path = ROOT.parent / "p1-approved/gmraccf.pdf"
    metadata = [
        json.loads(line)
        for line in _verified(meta_path, NEW_PINS["metadata"]).decode().splitlines()
    ]
    rows = [
        json.loads(line)
        for line in _verified(private_path, NEW_PINS["private"]).decode().splitlines()
    ]
    receipt = json.loads(_verified(receipt_path, NEW_PINS["receipt"]))
    _verified(pdf_path, NEW_PINS["pdf"])
    assert receipt["source_sha256"] == NEW_PINS["pdf"]
    assert receipt["metadata_sha256"] == NEW_PINS["metadata"]
    assert receipt["private_sha256"] == NEW_PINS["private"]
    assert receipt["accepted_count"] == len(rows) == len(metadata) == 69
    assert receipt["pypdf"] == "6.21.4"
    assert (
        receipt["qrels_access"] is False
        and receipt["ranking_calls"] == receipt["provider_calls"] == 0
    )
    assert receipt["source_fulltext_in_git"] is False
    assert "not human/expert/production/external authorization" in receipt["status"]
    assert [{k: v for k, v in row.items() if k != "text"} for row in rows] == metadata
    assert len({r["id"] for r in rows}) == 69
    pdf = pypdf.PdfReader(pdf_path)
    assert len(pdf.pages) == 15
    normal = [p1._normalize(page.extract_text()) for page in pdf.pages]
    page_hashes = [sha(t.encode()) for t in normal]
    assert page_hashes == receipt["page_hashes"]
    first = rows[0]
    source = {
        "key": NEW_KEY,
        "title": first["title"],
        "edition": NEW_PINS["pdf"],
        "pages": 15,
        "doi": NEW_DOI.casefold(),
    }
    offsets = defaultdict(list)
    new = {}
    for row in rows:
        page, low, high = row["page"], row["start_char"], row["end_char"]
        assert row["paper"] == row["source_key"] == NEW_KEY
        assert row["edition"] == NEW_PINS["pdf"] and row["doi"] == NEW_DOI
        assert row["title"] == source["title"]
        assert row["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
        assert row["url"] == NEW_PDF_URL + "#page=" + str(page)
        assert row["locator"] == row["loc"] == f"p{page}:{low}-{high}"
        assert page == row["pdf_page"] and 1 <= page <= 15
        assert 0 <= low < high <= len(normal[page - 1])
        assert all(high <= a or low >= b for a, b in offsets[page])
        offsets[page].append((low, high))
        exact = normal[page - 1][low:high]
        assert exact == row["text"] and sha(exact.encode()) == row["sha256"]
        # SQL canonical DOI is casefolded (matching K1); preserve exact publisher
        # URL, page, edition, normalized excerpt and acknowledged attribution.
        item = Evidence(
            NEW_KEY,
            row["edition"],
            row["locator"],
            row["title"],
            exact,
            row["url"],
            page,
            NEW_DOI.casefold(),
            None,
            row["attribution"],
            row["license_url"],
        )
        assert item.id not in new and item.id not in previous
        new[item.id] = P2Approved(
            item, row["id"], (PRINCIPAL,), page_hashes[page - 1], low, high
        )
    assert len(new) == 69
    approved = {**previous, **new}
    all_sources = {**sources, NEW_KEY: source}
    assert len(approved) == len({v.excerpt_id for v in approved.values()}) == 384
    assert Counter(v.evidence.source for v in approved.values()) == {
        "agra": 107,
        "training": 46,
        "privacy": 48,
        "maintenance": 64,
        "offload": 50,
        NEW_KEY: 69,
    }
    return approved, all_sources, page_hashes


def bank_receipt(approved, page_hashes):
    return {
        "scope": "384 exact screened local benchmark-to-self spans; no human approval claim",
        "historic_p1_frozen_inputs": p1.P1_PINS,
        "new_frozen_inputs": NEW_PINS,
        "source_counts": dict(Counter(v.evidence.source for v in approved.values())),
        "all_ids_sha256": sha(
            json.dumps(sorted(approved), separators=(",", ":")).encode()
        ),
        "sixth_ids_sha256": sha(
            json.dumps(
                sorted(k for k, v in approved.items() if v.evidence.source == NEW_KEY),
                separators=(",", ":"),
            ).encode()
        ),
        "sixth_page_hashes": page_hashes,
        "bank": [
            v.receipt() for v in sorted(approved.values(), key=lambda v: v.excerpt_id)
        ],
        "qrels_access": False,
        "ranking_calls": 0,
        "provider_calls": 0,
        "external_transfer_authorization": False,
        "human_review_or_production_claim": False,
    }


def index_p2_benchmark(owner, approved, sources):
    """Same benchmark-only exact-slice import, with explicit P2 recipient grants.

    P1's historical helper hardcodes its own benchmark principal. Reusing it
    without this P2-specific boundary correctly failed the reader grant
    equality preflight; this adapter avoids modifying the historical helper.
    """
    with owner.begin() as conn:
        for key, source in sources.items():
            conn.execute(
                papers.insert(),
                {
                    "document_id": key,
                    "title": source["title"],
                    "source_filename": key + ".pdf",
                    "content_hash": source["edition"],
                    "doi": source["doi"],
                    "page_count": source["pages"],
                    "rights_status": "benchmark_to_self_agent_screened_only",
                },
            )
        for serial, entry in enumerate(
            sorted(approved.values(), key=lambda a: a.excerpt_id)
        ):
            item = entry.evidence
            chunk_id = f"p2x{serial:04d}"
            assert entry.recipients == (PRINCIPAL,)
            conn.execute(
                chunks.insert(),
                {
                    "chunk_id": chunk_id,
                    "document_id": item.source,
                    "chunk_index": serial,
                    "chunk_text": item.text,
                    "pdf_page_index": item.page - 1,
                    "pdf_page_number": item.page,
                },
            )
            conn.execute(
                exports.insert(),
                {
                    "item_id": item.id,
                    "document_id": item.source,
                    "document_hash": item.edition,
                    "chunk_id": chunk_id,
                    "start_char": 0,
                    "char_count": len(item.text),
                    "source_key": item.source,
                    "edition": item.edition,
                    "locator": item.locator,
                    "title": item.title,
                    "canonical_url": item.url,
                    "doi": item.doi,
                    "isbn": None,
                    "attribution": item.attribution,
                    "license_url": item.license_url,
                    "external_transfer": True,
                },
            )
            conn.execute(
                grants.insert(), {"principal": entry.recipients[0], "item_id": item.id}
            )


def run_real(args):
    assert args.annotation_freeze and re.fullmatch(
        r"[0-9a-f]{64}", args.annotation_freeze
    )
    approved, sources, page_hashes = real_bank()
    bank = bank_receipt(approved, page_hashes)
    assert (
        args.bank_sha
        and sha(json.dumps(bank, indent=2).encode() + b"\n") == args.bank_sha
    )
    questions = read_questions()
    # Raw broad queries have no explicit identifiers; all narrow questions must
    # use only the supplied source assertion, not a hidden fixture or lookup table.
    assert all(identifiers.occurrences(q["narrow_question"]) for q in questions)
    with (
        p1.pg.private_cluster(args.pg_bin.resolve(), args.scratch.resolve()) as admin,
        p1.isolated_database(admin, str(uuid.uuid4()), None) as (owner, reader, _),
    ):
        index_p2_benchmark(owner, approved, sources)
        result = execute(owner, reader, approved, questions, args.model_dir)
        assert len(result["rows"]) == 72 and len(result["scope_pairs"]) == 24
        with owner.connect() as conn:
            result["postgresql_version"] = conn.scalar(text("SHOW server_version"))
    result.update(
        {
            "scope": "isolated six-source benchmark-to-self; no actual L1 publication",
            "private_cluster_stopped": True,
            "bank_receipt_sha256": args.bank_sha,
            "independent_annotation_freeze_sha256": args.annotation_freeze,
            "new_source_frozen_sha256": NEW_PINS,
            "historic_p1_frozen_sha256": p1.P1_PINS,
            "source_counts": bank["source_counts"],
            "human_review_or_production_claim": False,
            "external_transfer_authorization": False,
        }
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--synthetic", action="store_true")
    modes.add_argument("--verify-bank", action="store_true")
    modes.add_argument("--real", action="store_true")
    for flag in ("pg-bin", "scratch", "model-dir", "encoder-site-packages", "out"):
        parser.add_argument("--" + flag, type=Path, required=(flag == "out"))
    parser.add_argument("--annotation-freeze")
    parser.add_argument("--bank-sha")
    args = parser.parse_args()
    assert sha((HERE / "PROTOCOL.md").read_bytes()) == PROTOCOL_SHA
    if args.verify_bank:
        approved, _, page_hashes = real_bank()
        result = bank_receipt(approved, page_hashes)
        args.out.write_text(json.dumps(result, indent=2) + "\n")
        print(f"P2 exact bank verified: {len(approved)} passages, zero ranking.")
        return
    assert all(
        getattr(args, k) is not None
        for k in ("pg_bin", "scratch", "model_dir", "encoder_site_packages")
    )
    sys.path.append(str(args.encoder_site_packages.resolve(strict=True)))
    assert {p: version(p) for p in ("numpy", "onnxruntime", "tokenizers")} == {
        "numpy": "2.2.6",
        "onnxruntime": "1.24.2",
        "tokenizers": "0.22.2",
    }
    result = run_real(args) if args.real else run_synthetic(args)
    result.update(
        {
            "execution_mode": "real benchmark-to-self"
            if args.real
            else "owned synthetic CLI preflight",
            "protocol_sha256": PROTOCOL_SHA,
            "future_questions_sha256": Q_SHA,
            "implementation_sha256": {
                "runner": sha(Path(__file__).read_bytes()),
                "r1_adapter": ADAPTER_SHA,
                "r1_runner": R1_RUN_SHA,
            },
            "human_review_or_production_claim": False,
            "external_transfer_authorization": False,
        }
    )
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(f"P2 receipt saved {len(result['rows'])} actual tool-query rows.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - no secret-bearing exception payload
        import traceback

        loc = traceback.extract_tb(exc.__traceback__)[-1]
        raise SystemExit(
            f"P2 failed: {type(exc).__name__} at line {loc.lineno}"
        ) from None
