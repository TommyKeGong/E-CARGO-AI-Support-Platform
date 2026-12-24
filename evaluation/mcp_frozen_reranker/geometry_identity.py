"""Validate immutable geometry inputs and synthetic union truth predicates."""

from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def main():
    variant, pages, pin = sys.argv[1:]
    if variant == "original":
        from score_original import load_geometry
    elif variant == "bounded":
        from score_bounded import load_geometry
    else:
        raise ValueError("Unknown frozen variant")
    bank, reviewers = load_geometry(Path(pages), pin)
    from bounds import CoordinateMetric, Group, Question, Span

    page = "a" * 64
    edition = "b" * 64
    wrong = "c" * 64
    spans = (
        Span("left", "invented", edition, 1, page, 0, 5, 5),
        Span("right", "invented", edition, 1, page, 5, 10, 5),
        Span("gap", "invented", edition, 1, page, 6, 10, 4),
        Span("wrong", "invented", wrong, 1, page, 0, 10, 10),
    )
    required = Span("target", "invented", edition, 1, page, 0, 10, 10)
    q = Question("inv", True, (Group("g", ((required,),)),))
    m = CoordinateMetric(q, spans)
    assert m.complete(m.mask_for_ids(["left", "right"]))
    assert not m.complete(m.mask_for_ids(["left", "gap"]))
    assert not m.complete(m.mask_for_ids(["wrong"]))
    assert m.feasible(["left", "right"])["status"] == "YES"
    assert m.feasible(["left", "gap"])["status"] == "NO"
    assert m.feasible(["left", "right"], max_chars=9)["status"] == "NO"
    print(
        json.dumps(
            {
                "bank_span_identity_sha": digest([asdict(x) for x in bank]),
                "review_reference_identity_sha": digest(
                    {k: [asdict(q) for q in qs] for k, qs in reviewers.items()}
                ),
                "positive_negative_synthetic": 6,
                "bank_span_count": len(bank),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
