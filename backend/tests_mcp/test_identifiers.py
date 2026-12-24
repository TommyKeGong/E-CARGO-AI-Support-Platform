"""Frozen owned-fixture identifier behavior; no I1 labels or rankings."""

import hashlib
import json
from pathlib import Path

import pytest

from app.evidence.identifiers import GUIDANCE, IdentifierGuidance, candidates, occurrences
from app.evidence.service import Evidence, EvidenceService, MemoryRepository, Release

FROZEN = Path(__file__).resolve().parents[2] / "evaluation/mcp_identifier_resolution/frozen.json"


def _fixture():
    assert (
        hashlib.sha256(FROZEN.read_bytes()).hexdigest()
        == "9388b6acaf87cc93115f58caf7be3cebf84924bfe10131d63a121ae4722d8776"
    )
    return json.loads(FROZEN.read_text())


@pytest.mark.parametrize("case", _fixture()["cases"], ids=lambda c: c["id"])
def test_frozen_identifier(case):
    fixture = _fixture()
    state = fixture["snapshots"][case["snapshot"]]
    items = {
        k: Evidence(
            k,
            "fixture-v1",
            "p1-a",
            "Synthetic fixture " + k,
            row["text"],
            "https://example.invalid/" + k,
            1,
            row["doi"],
            row["isbn"],
        )
        for k, row in fixture["rows"].items()
    }
    repo = MemoryRepository(
        tuple(
            Release(
                items[k], frozenset({"other" if typ == "hidden" else "reader"}), typ != "withheld"
            )
            for typ in ("visible", "hidden", "withheld")
            for k in state[typ]
        )
    )
    calls = []

    def rank(_query, rows):
        calls.append([r.source for r in rows])
        return []

    service = EvidenceService(repo, dense=rank)
    expected = case["expected"]
    if expected["kind"] == "guidance":
        with pytest.raises(IdentifierGuidance, match=GUIDANCE):
            service.search("reader", case["query"])
        assert calls == []
    else:
        found = service.search("reader", case["query"])
        assert [r["id"] for r in found["results"]] == [
            items[k].id for k in expected["source_labels"]
        ]
        if expected["kind"] == "exact":
            assert calls == [expected["source_labels"]]
        elif expected["kind"] == "empty":
            assert calls == []


def test_bounded_layers_and_explicit_uri_strictness():
    assert len(candidates(occurrences("10.5555/ficta" + "?" * 31))) == 32
    with pytest.raises(ValueError, match="bounded"):
        candidates(occurrences("10.5555/ficta" + "?" * 32))
    # Explicit URL encoding narrows the equivalent raw literal; do not guess base.
    items = occurrences("10.5555/ficta? and https://doi.org/10.5555/ficta%3F")
    assert candidates(items) == (("doi", "10.5555/ficta?"),)
    # A single arbitrary unbroken DOI suffix is not assumed to be a list.
    assert candidates(occurrences("10.5555/part,10.5555/part2")) == (
        ("doi", "10.5555/part,10.5555/part2"),
    )
    assert candidates(occurrences("ISBN 9780000000002abcdef")) == ()
    assert occurrences("What does ISBN mean?") == ()
