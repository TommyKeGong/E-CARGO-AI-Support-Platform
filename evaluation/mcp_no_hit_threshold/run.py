"""No-hit threshold candidate: local retrieval only, never a serving route."""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections import Counter
from pathlib import Path

from app.evidence import identifiers
from app.evidence.service import EvidenceService, _tokens

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
P2 = ROOT / "evaluation/mcp_external_source_pairs/run.py"
PRINCIPAL = "p2-local-benchmark-reader"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def eligible(text):
    return {t for t in _tokens(text) if len(t) >= 3 and any(c.isalpha() for c in t)}


def features(item):
    return eligible(f"{item.title} {item.text} {item.doi or ''} {item.isbn or ''}")


def gate(query, baseline, authorized):
    """Gate only on authorized snapshot; always keep entire untouched baseline if passed."""
    if identifiers.occurrences(query):
        return baseline
    terms = eligible(query)
    if not terms or not baseline["results"] or not authorized:
        return {"results": []}
    docs = {e.id: features(e) for e in authorized}
    if len(docs) != len(authorized):
        raise ValueError("duplicate eligible rows")
    ranked = baseline["results"]
    if any(r["id"] not in docs for r in ranked):
        raise ValueError("baseline candidate outside approved scope")
    n = len(docs)
    counts = Counter(t for row in docs.values() for t in row)
    weights = {t: 1 + math.log((n + 1) / (counts[t] + 1)) for t in sorted(terms)}
    denominator = math.fsum(weights.values())
    for result in ranked:
        shared = terms & docs[result["id"]]
        uncommon = any(0 < 3 * counts[t] <= n for t in shared)
        overlap = math.fsum(weights[t] for t in sorted(shared)) / denominator
        if uncommon and overlap >= 1 / 3:
            return baseline
    return {"results": []}


class LocalResearchRepository:
    """Reuse only the existing P2 local-purpose recipient scope, no Release/external grant."""

    def __init__(self, approved):
        self._approved = approved

    def visible(
        self, principal, *, doi=None, isbn=None, item_id=None, identifiers=None
    ):
        from app.evidence.identifiers import evidence_keys, validate_candidates

        validate_candidates(identifiers)
        if identifiers is not None and any(x is not None for x in (doi, isbn, item_id)):
            raise ValueError("mixed selectors")
        if principal != PRINCIPAL:
            return ()
        rows = tuple(
            x.evidence for x in self._approved.values() if principal in x.recipients
        )
        return tuple(
            x
            for x in rows
            if (doi is None or x.doi == doi)
            and (isbn is None or x.isbn == isbn)
            and (item_id is None or x.id == item_id)
            and (
                identifiers is None
                or bool(set(identifiers) & evidence_keys(x.doi, x.isbn))
            )
        )


def observe(service, principal, question):
    try:
        original = service.search(principal, question)
    except Exception:  # noqa: BLE001 -- diagnostic must not leak body or classify exception as an empty success
        return {"baseline": None, "candidate": None, "status": "baseline_error"}
    try:
        if identifiers.occurrences(question):
            updated = original
        else:
            updated = gate(question, original, service.repository.visible(principal))
        return {
            "baseline": original["results"],
            "candidate": updated["results"],
            "status": "ok",
        }
    except Exception:  # noqa: BLE001 -- fail closed, error is not a quality success
        return {
            "baseline": original["results"],
            "candidate": None,
            "status": "candidate_error",
        }


def real_bank():
    spec = importlib.util.spec_from_file_location("nt1_p2_loader", P2)
    loader = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = loader
    spec.loader.exec_module(loader)
    approved, _, page_hashes = loader.real_bank()
    preserved = json.loads((P2.parent / "bank-verified.json").read_text())
    rebuilt = loader.bank_receipt(approved, page_hashes)
    assert preserved == rebuilt
    return approved, rebuilt["all_ids_sha256"]


def run(qfile, expected_hash, output):
    raw = qfile.read_bytes()
    if sha(raw) != expected_hash:
        raise ValueError("question hash mismatch")
    items = [json.loads(line) for line in raw.splitlines()]
    # Exact no-label review-independent schema.
    if (
        len(items) != 24
        or len({r["id"] for r in items}) != 24
        or any(
            set(r) != {"id", "question"}
            or not isinstance(r["question"], str)
            or not 1 <= len(r["question"].strip()) <= 512
            or len(r["question"]) > 512
            or identifiers.occurrences(r["question"])
            for r in items
        )
    ):
        raise ValueError("question-only schema mismatch")
    approved, bank_sha = real_bank()
    repo = LocalResearchRepository(approved)
    assert len(repo.visible(PRINCIPAL)) == 384 and not repo.visible("unapproved")
    service = EvidenceService(repo, retrieval_mode="bm25")
    rows = []
    for item in items:
        trace = observe(service, PRINCIPAL, item["question"])

        def ids(rows):
            if rows is None:
                return None
            return [
                {
                    "id": r["id"],
                    "excerpt_id": approved[r["id"]].excerpt_id,
                    "edition": approved[r["id"]].evidence.edition,
                    "page": approved[r["id"]].evidence.page,
                    "excerpt_sha256": sha(approved[r["id"]].evidence.text.encode()),
                }
                for r in rows
            ]

        rows.append(
            {
                "id": item["id"],
                "question_sha256": sha(item["question"].encode()),
                "status": trace["status"],
                "baseline": ids(trace["baseline"]),
                "candidate": ids(trace["candidate"]),
            }
        )
    output.write_text(
        json.dumps(
            {
                "question_list_sha256": expected_hash,
                "approved_ids_sha256": bank_sha,
                "authorized_count": 384,
                "rows": rows,
                "generation_calls": 0,
                "model_calls": 0,
                "external_host_calls": 0,
                "labels_read": False,
                "protocol_sha256": sha((HERE / "PROTOCOL.md").read_bytes()),
            },
            sort_keys=True,
            indent=2,
        )
        + "\n"
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--questions", type=Path, required=True)
    p.add_argument("--question-sha256", required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    run(a.questions, a.question_sha256, a.output)


if __name__ == "__main__":
    main()
