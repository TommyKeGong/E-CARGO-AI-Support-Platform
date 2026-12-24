from __future__ import annotations

from geometry import merge_a1, sha, union


def test_artificial_union_gap_page_and_cap():
    pages = {1: "abcdefghijklmnopqrstuvwx", 2: "ABCDEFGHIJK"}
    pairs = [
        (1, 0, 3),
        (1, 3, 6),
        (1, 7, 9),
        (1, 9, 13),
        (1, 14, 20),
        (1, 20, 24),
        (2, 0, 3),
    ]
    rows = [
        {
            "source": "fictional",
            "doi": "10.5555/fictional",
            "edition_sha256": "a" * 64,
            "physical_page": page,
            "start": lo,
            "end": hi,
            "unicode_chars": hi - lo,
            "text_sha256": sha(pages[page][lo:hi].encode()),
            "license_url": "https://example.invalid/license",
            "original_metadata_id": f"item{i}",
        }
        for i, (page, lo, hi) in enumerate(pairs)
    ]
    merged = merge_a1(rows, pages, cap=6)
    assert [(x["physical_page"], x["start"], x["end"]) for x in merged] == [
        (1, 0, 6),
        (1, 7, 13),
        (1, 14, 20),
        (1, 20, 24),
        (2, 0, 3),
    ]
    assert union(rows) == union(merged)
    assert sum(x["unicode_chars"] for x in merged) == sum(
        x["unicode_chars"] for x in rows
    )
    assert all(not x["release_authority"] and not x["production_id"] for x in merged)


def test_synthetic_dual_match_and_exclusions():
    from paragraphs import mechanical_reason, sentence_groups, unique_at

    body = (
        "Fictional project personnel contribute role-specific effort. "
        "An independent synthetic planning example illustrates this."
    )
    assert mechanical_reason(body, 3) is None
    assert unique_at("prefix " + body + " trailing", body) == 7
    assert unique_at(body + " " + body, body) is None
    assert unique_at("a different body", body) is None
    assert mechanical_reason(body + " [12]", 3) == "reference-or-link-token"
    assert mechanical_reason(body + " a=2", 3) == "math-or-symbol"
    assert mechanical_reason(body + ' "quoted"', 3) == "quotation-marker"
    long = f"{body} {body} {body} {body} {body} {body} {body}"
    chunks = sentence_groups(long)
    assert chunks and all(h - l <= 640 and long[l:h].endswith(".") for l, h in chunks)


def test_synthetic_budget_exact_and_order_invariant():
    from paragraphs import select_budget

    rows = [
        {
            "candidate_id": "a",
            "physical_page": 1,
            "start": 0,
            "end": 100,
            "unicode_chars": 100,
        },
        {
            "candidate_id": "b",
            "physical_page": 1,
            "start": 120,
            "end": 240,
            "unicode_chars": 120,
        },
        {
            "candidate_id": "c",
            "physical_page": 2,
            "start": 0,
            "end": 130,
            "unicode_chars": 130,
        },
        {
            "candidate_id": "d",
            "physical_page": 2,
            "start": 140,
            "end": 280,
            "unicode_chars": 140,
        },
    ]
    a, receipt = select_budget(rows, {1: 100, 2: 140}, "fixture-seed")
    b, replay = select_budget(list(reversed(rows)), {1: 100, 2: 140}, "fixture-seed")
    assert a == b and receipt == replay and receipt["budget_matched"]
    assert [x["candidate_id"] for x in a] == ["a", "d"]
    held, receipt = select_budget(rows, {1: 1000, 2: 1000}, "fixture-seed")
    assert not receipt["budget_matched"] and len(held) == 4
