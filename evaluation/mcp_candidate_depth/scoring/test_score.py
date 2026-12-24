"""Pure synthetic OR-of-AND and receipt validation; no database or new ranks."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "t2_scorer", Path(__file__).with_name("score.py")
)
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


def groups(*alts):
    return tuple(tuple(frozenset(a) for a in g) for g in alts)


def test_or_and_not_partial_and_tie():
    g = groups((("a", "b"), ("c", "d")), (("e",),))
    lens = {i: 100 for i in "abcde"}
    assert s.coverage(g, ["a", "e"]) == {
        "groups_hit": 1,
        "groups_n": 2,
        "complete": False,
    }
    best = s.oracle(g, list(lens), lens)
    assert best["complete"] and best["witness"] == ["a", "b", "e"]


def test_joint_budget_vs_individually_feasible():
    g = groups((("a", "b"),), (("c", "d"),))
    lens = dict.fromkeys("abcd", 100)
    best = s.oracle(g, list(lens), lens)
    assert not best["complete"] and best["groups_hit"] == 1
    assert best["individually_affordable_groups"] == 2
    assert s.oracle(g, list(lens), lens, limit=5, chars=18000)["complete"]
    lens = {"a": 1300, "b": 1300}
    g = groups((("a", "b"),))
    assert s.coverage(g, ["a", "b"])["complete"]
    assert not s.oracle(g, ["a", "b"], lens)["complete"]


def test_missing_pool_and_empty_controls():
    g = groups((), (("x",),))
    assert s.coverage(g, ["x"])["groups_hit"] == 1
    assert not s.oracle(g, ["x"], {"x": 50})["complete"]
    assert not s.coverage((), [])["complete"]
    assert s.oracle((), [], {})["groups_n"] == 0


def test_candidate_bound_and_depth_monotonicity():
    ids = [f"x{i:02d}" for i in range(20)]
    lens = dict.fromkeys(ids, 1)
    g = groups(
        tuple((i,) for i in ids),
    )
    assert s.oracle(g, ids, lens)["subsets_checked"] == 1351
    for k in (5, 10, 20):
        assert s.oracle(g, ids[:k], lens)["complete"]
    # An AND group is absent at K5 and affordable at K10.
    g = groups(
        ((ids[0], ids[6]),),
    )
    assert not s.oracle(g, ids[:5], lens)["complete"]
    assert s.oracle(g, ids[:10], lens)["complete"]
    with pytest.raises(ValueError):
        s.oracle(g, [ids[0], ids[0]], lens)
    with pytest.raises(ValueError):
        s.oracle(g, ["absent"], lens)
    with pytest.raises(ValueError):
        s.oracle(g, ids, lens, limit=6)
    with pytest.raises(ValueError):
        s.oracle(g, [ids[0]], {ids[0]: 0})


def row_fixture():
    aliases = [f"a{i}" for i in range(20)]
    bank = {
        f"id{i}": {"excerpt_id": a, "unicode_chars": 1000 if i == 0 else 800}
        for i, a in enumerate(aliases)
    }
    ids = list(bank)
    q = {"Q": {"question": "synthetic query"}}
    row = {
        "id": "Q",
        "method": "bm25",
        "query_sha256": hashlib.sha256(q["Q"]["question"].encode()).hexdigest(),
        "depth_ids": {str(k): ids[:k] for k in s.DEPTHS},
        "depth_excerpt_ids": {str(k): aliases[:k] for k in s.DEPTHS},
        "exact_public_top5": True,
        "public_top5_ids": ids[:5],
        "public_search_calls": 1,
        "public_search_ms": 1.0,
        "public_fetch_calls": 5,
        "public_fetch_ms": [1.0] * 5,
        "diagnostic_candidate_rechecks": 20,
        "diagnostic_ms_including_rechecks": 2.0,
        "public_packed_ids": ids[:2],
        "public_packed_chars": 1800,
        "status": "ok",
    }
    return row, q, bank


@pytest.mark.parametrize(
    "defect", ["rank", "alias", "pack", "fetch", "recheck", "timing", "status", "query"]
)
def test_bad_row_defects(defect):
    row, q, bank = row_fixture()
    s.verify_row(row, q, bank)
    corrupted = copy.deepcopy(row)
    if defect == "rank":
        corrupted["depth_ids"]["10"][0] = "id9"
    if defect == "alias":
        corrupted["depth_excerpt_ids"]["5"][0] = "a9"
    if defect == "pack":
        corrupted["public_packed_ids"] = ["id0", "id1", "id2"]
    if defect == "fetch":
        corrupted["public_fetch_calls"] = 6
    if defect == "recheck":
        corrupted["diagnostic_candidate_rechecks"] = 21
    if defect == "timing":
        corrupted["public_search_ms"] = float("nan")
    if defect == "status":
        corrupted["status"] = "empty"
    if defect == "query":
        corrupted["query_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        s.verify_row(corrupted, q, bank)


def test_no_rank_needed_for_frozen_bank_and_labels():
    aliases, _ = s.load_bank()
    qs = s.load_questions()
    paths = [
        ("author", s.LABELS / "qrels-candidate.json"),
        ("independent", s.LABELS / "qrels-independent.json"),
    ]
    expected = {"author": (23, 9, 4), "independent": (24, 10, 5)}
    lens = {k: v["unicode_chars"] for k, v in aliases.items()}
    for n, path in paths:
        if n == "independent" and not path.exists():
            path = s.ROOT.parent / "t2-independent-review.json"
        labels = s.load_qrels(path, n, qs, aliases)
        pos = [
            v
            for q, v in labels.items()
            if qs[q]["planned_category"] != "scoped-insufficient-control"
        ]
        assert (
            sum(len(r["groups"]) for r in pos),
            sum(s.coverage(r["groups"], aliases)["groups_hit"] for r in pos),
            sum(s.oracle(r["groups"], list(aliases), lens)["complete"] for r in pos),
        ) == expected[n]
