from __future__ import annotations

import itertools
import random
import unittest

from adapters import (
    CanonicalPages,
    approved_bank,
    author_labels,
    canonical_bank,
    independent_labels,
)
from bounds import CoordinateMetric, Group, Question, Span, rank_order_pack, score

EDITION = "a" * 64
PAGE = "b" * 64
HASH = "c" * 64


def span(id, lo, hi, *, paper="p", edition=EDITION, page=1, ph=PAGE, cost=None):
    return Span(id, paper, edition, page, ph, lo, hi, hi - lo if cost is None else cost)


def q(*alternatives):
    return Question(
        "q", True, tuple(Group(f"G{i}", a) for i, a in enumerate(alternatives))
    )


class CoordinateTests(unittest.TestCase):
    def test_adjacent_subspans_exactly_fill(self):
        m = CoordinateMetric(
            q(((span("x", 0, 8),),)), [span("a", 0, 2), span("b", 2, 8)]
        )
        self.assertTrue(m.coverage(m.mask_for_ids(["a", "b"]))["complete_question"])

    def test_single_character_gap_never_complete(self):
        m = CoordinateMetric(
            q(((span("x", 0, 8),),)), [span("a", 0, 2), span("b", 3, 8)]
        )
        c = m.coverage(m.mask_for_ids(["a", "b"]))
        self.assertFalse(c["complete_question"])
        self.assertEqual(c["unique_covered_chars"], 7)
        self.assertEqual(m.feasible(m.bank)["proof"], "pool_missing_group")

    def test_overlaps_not_double_counted(self):
        m = CoordinateMetric(
            q(((span("x", 0, 8), span("y", 5, 10)),)),
            [span("a", 0, 7), span("b", 4, 6)],
        )
        c = m.coverage(m.mask_for_ids(["a", "b"]))
        self.assertEqual(
            (c["unique_required_chars"], c["unique_covered_chars"]), (10, 7)
        )

    def test_identity_versions_pages_and_sources(self):
        wanted = span("x", 0, 8)
        bad = [
            span("a", 0, 8, paper="other"),
            span("b", 0, 8, edition="d" * 64),
            span("c", 0, 8, page=2),
        ]
        m = CoordinateMetric(q(((wanted,),)), bad)
        self.assertEqual(m.coverage(m.mask_for_ids(m.bank))["unique_covered_chars"], 0)
        with self.assertRaisesRegex(ValueError, "Conflicting canonical"):
            CoordinateMetric(q(((wanted,),)), [span("d", 0, 8, ph="e" * 64)])

    def test_or_and_and_partial(self):
        r = span("x", 0, 5)
        s = span("y", 6, 10)
        t = span("z", 20, 24)
        u = span("u", 30, 32)
        m = CoordinateMetric(
            q(((r,), (s, t)), ((u,),)),
            [
                span("a", 6, 10),
                span("b", 20, 24),
                span("c", 30, 32),
            ],
        )
        self.assertEqual(m.group_hit_count(m.mask_for_ids(["a", "c"])), 1)
        self.assertTrue(m.complete(m.mask_for_ids(m.bank)))
        self.assertEqual(m.feasible(m.bank, 2)["status"], "NO")
        self.assertEqual(m.feasible(m.bank, 3)["status"], "YES")

    def test_budget_counts_actual_delivery_cost_not_unique_chars(self):
        m = CoordinateMetric(
            q(((span("x", 0, 8),),)), [span("a", 0, 5, cost=9), span("b", 5, 8, cost=5)]
        )
        self.assertEqual(m.feasible(m.bank, max_chars=13)["status"], "NO")
        self.assertEqual(m.feasible(m.bank, max_chars=14)["witness_chars"], 14)

    def test_oracle_limit_is_indeterminate(self):
        m = CoordinateMetric(
            q(((span("x", 0, 8),),)), [span("a", 0, 4), span("b", 4, 8)]
        )
        self.assertEqual(m.feasible(m.bank, max_nodes=1)["status"], "INDETERMINATE")

    def test_independent_control_with_empty_groups(self):
        m = CoordinateMetric(Question("control", False, ()), [span("a", 0, 10)])
        self.assertIsNone(m.coverage(m.mask_for_ids(["a"]))["complete_question"])
        self.assertEqual(m.feasible(["a"])["status"], "NOT_APPLICABLE")

    def test_pack_is_rank_order_subset_and_skips_oversize(self):
        bank = {
            s.id: s
            for s in [span("a", 0, 8, cost=20), span("b", 10, 12), span("c", 0, 8)]
        }
        self.assertEqual(rank_order_pack(bank, bank, max_chars=10), ("b", "c"))
        m = CoordinateMetric(q(((span("x", 0, 8),),)), bank.values())
        r = score(m, bank, ["b", "c"], max_chars=10)
        self.assertEqual(r["delivered_chars"], 10)
        self.assertTrue(r["delivered"]["complete_question"])
        self.assertTrue(r["rank_order_agrees"])
        with self.assertRaises(ValueError):
            score(m, bank, ["c", "b"], max_chars=10)
        with self.assertRaises(ValueError):
            score(m, bank, ["a"], max_chars=10)

    def test_unapproved_duplicate_not_scored(self):
        m = CoordinateMetric(q(((span("x", 0, 8),),)), [span("a", 0, 8)])
        for ids in (["a", "a"], ["unknown"]):
            with self.assertRaises(ValueError):
                m.mask_for_ids(ids)

    def test_bounded_oracle_matches_small_exhaustive_for_250_cases(self):
        rng = random.Random(51927)
        for case in range(250):

            def random_ref(id):
                lo = rng.randrange(15)
                return span(id, lo, rng.randrange(lo + 1, 17))

            groups = []
            for i in range(rng.randrange(1, 4)):
                alternatives = tuple(
                    tuple(
                        random_ref(f"r{i}-{j}-{h}") for h in range(rng.randrange(1, 3))
                    )
                    for j in range(rng.randrange(1, 4))
                )
                groups.append(Group(f"g{i}", alternatives))
            bank = [random_ref(f"b{i}") for i in range(rng.randrange(1, 11))]
            m = CoordinateMetric(Question(f"q{case}", True, tuple(groups)), bank)
            cap, count = rng.randrange(1, 25), rng.randrange(1, 4)
            exact = any(
                sum(m.bank[i].char_cost for i in ids) <= cap
                and m.complete(m.mask_for_ids(ids))
                for n in range(count + 1)
                for ids in itertools.combinations(m.bank, n)
            )
            result = m.feasible(m.bank, count, cap)
            self.assertEqual(result["status"], "YES" if exact else "NO", f"case {case}")


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.pages = CanonicalPages(
            [
                {
                    "paper": "p",
                    "edition": EDITION,
                    "physical_pdf_page": 1,
                    "normalized_page_sha256": PAGE,
                    "normalized_chars": 100,
                }
            ]
        )

    def test_approved_and_canonical_match(self):
        a = {
            "id": "b",
            "paper": "p",
            "edition": EDITION,
            "page": 1,
            "start_char": 1,
            "end_char": 3,
            "sha256": HASH,
        }
        b = {
            "id": "b",
            "paper": "p",
            "edition": EDITION,
            "physical_pdf_page": 1,
            "start_char": 1,
            "end_char": 3,
            "span_sha256": HASH,
            "normalized_page_sha256": PAGE,
            "char_cost": 2,
        }
        self.assertEqual(
            approved_bank([a], self.pages), canonical_bank([b], self.pages)
        )
        with self.assertRaises(ValueError):
            canonical_bank([dict(b, normalized_page_sha256=HASH)], self.pages)
        with self.assertRaises(ValueError):
            approved_bank([dict(a, text="forbidden")], self.pages)
        with self.assertRaises(ValueError):
            approved_bank([dict(a, end_char=101)], self.pages)

    def test_adapter_preserves_alternatives_and_separate_control_schemas(self):
        author = {
            "source_references": [
                {
                    "id": "r",
                    "paper": "p",
                    "edition": EDITION,
                    "physical_pdf_page": 1,
                    "start_char": 1,
                    "end_char": 4,
                    "sha256": HASH,
                },
                {
                    "id": "s",
                    "paper": "p",
                    "edition": EDITION,
                    "physical_pdf_page": 1,
                    "start_char": 4,
                    "end_char": 5,
                    "sha256": HASH,
                },
            ],
            "questions": [
                {
                    "id": "q",
                    "groups": [{"id": "G1", "alternative_source_sets": [["r"], ["s"]]}],
                },
                {"id": "u", "groups": [{"id": "G1", "alternative_source_sets": []}]},
            ],
        }
        origins = {
            "origins": [
                {"id": "q", "paper": "p", "answerable_candidate": True},
                {"id": "u", "paper": "p", "answerable_candidate": False},
            ]
        }
        independent = {
            "schema": "v1-independent-source-qrels-1",
            "spans": {
                "r": {
                    "source": "p",
                    "edition_sha256": EDITION,
                    "physical_page": 1,
                    "start_char": 1,
                    "end_char": 4,
                    "span_sha256": HASH,
                    "normalized_page_sha256": PAGE,
                    "chars": 3,
                }
            },
            "questions": [
                {
                    "id": "q",
                    "source": "p",
                    "source_status": "complete",
                    "required_claim_groups": [{"alternatives": [["r"]]}],
                },
                {
                    "id": "u",
                    "source": "p",
                    "source_status": "insufficient_scope",
                    "required_claim_groups": [],
                },
            ],
        }
        a = author_labels(author, origins, self.pages)
        b = independent_labels(independent, self.pages)
        self.assertEqual(len(a[0].groups[0].alternatives), 2)
        self.assertEqual(len(b[0].groups[0].alternatives), 1)
        self.assertFalse(a[1].answerable)
        self.assertFalse(b[1].answerable)
        self.assertEqual(len(b[1].groups), 0)
        # Reviewer metrics stay independent: a's alternate can be covered
        # even where b's sole original range is not.
        bank = [span("z", 4, 5)]
        self.assertTrue(CoordinateMetric(a[0], bank).complete(1))
        self.assertFalse(CoordinateMetric(b[0], bank).complete(0))


if __name__ == "__main__":
    unittest.main()
