from __future__ import annotations

import unittest

from bounds import Group, Question, Span
from evaluate import aggregates, checked_id_map, score_rows

HASH = "c" * 64
EDITION = "b" * 64
QUERY = "d" * 64


def s(id, start, end):
    return Span(id, "p", EDITION, 1, HASH, start, end, end - start)


def row(id, arm, ranked, packed, chars, status="ok"):
    return {
        "id": id,
        "arm": arm,
        "method": "m",
        "query_sha256": QUERY,
        "status": status,
        "public_top5_excerpt_ids": ranked,
        "public_packed_excerpt_ids": packed,
        "public_packed_chars": chars,
        "public_search_calls": 1,
        "public_fetch_calls": len(packed),
        "public_search_ms": 2.5,
        "public_fetch_ms": 1.0,
    }


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.questions = {
            "author": [
                Question("q", True, (Group("G1", ((s("wanted", 0, 8),),)),)),
                Question("u", False, ()),
            ],
            "independent": [
                Question("q", True, (Group("G1", ((s("wanted", 0, 10),),)),)),
                Question("u", False, ()),
            ],
        }
        self.banks = {"A": (s("a", 0, 8),), "B": (s("b", 0, 10),)}
        self.maps = {
            "A": checked_id_map([{"public_id": "opa", "approved_id": "a"}], {"a"}),
            "B": checked_id_map([{"public_id": "opb", "approved_id": "b"}], {"b"}),
        }
        self.rows = [
            row("q", "A", ["opa"], ["opa"], 8),
            row("u", "A", [], [], 0),
            row("q", "B", ["opb"], ["opb"], 10),
            row("u", "B", ["opb"], ["opb"], 10),
        ]
        self.plan = [("A", "m"), ("B", "m")]

    def run_score(self, rows):
        return score_rows(
            self.questions,
            {"q": QUERY, "u": QUERY},
            self.banks,
            self.maps,
            rows,
            self.plan,
        )

    def test_reviewers_remain_separate_and_controls_not_errors(self):
        results = aggregates(self.run_score(self.rows))
        by = {(r["reviewer"], r["arm"]): r for r in results}
        self.assertEqual(by["author", "A"]["delivered_complete_questions"], 1)
        self.assertEqual(by["independent", "A"]["delivered_complete_questions"], 0)
        self.assertEqual(by["author", "B"]["controls_nonempty_delivery"], 1)
        self.assertEqual(by["author", "B"]["n_positive_planned"], 1)

    def test_missing_or_duplicate_rows_rejected(self):
        for rows in (self.rows[:-1], self.rows + [self.rows[0]]):
            with self.assertRaises(ValueError):
                self.run_score(rows)

    def test_wrong_wording_cost_or_id_rejected(self):
        for changes in (
            {"query_sha256": "e" * 64},
            {"public_packed_chars": 7},
            {"public_top5_excerpt_ids": ["unknown"]},
        ):
            bad = [dict(self.rows[0], **changes), *self.rows[1:]]
            with self.assertRaises(ValueError):
                self.run_score(bad)

    def test_explicit_operational_failure_not_empty_scored_result(self):
        rows = [dict(self.rows[0], status="unavailable"), *self.rows[1:]]
        out = aggregates(self.run_score(rows))
        a = next(x for x in out if x["reviewer"] == "author" and x["arm"] == "A")
        self.assertEqual(a["n_positive_execution_failed"], 1)
        self.assertEqual(a["n_positive_scored"], 0)
        self.assertIsNone(a["delivered_mean_unique_char_fraction"])

    def test_alias_manifest_must_be_bijective(self):
        with self.assertRaises(ValueError):
            checked_id_map(
                [
                    {"public_id": "x", "approved_id": "a"},
                    {"public_id": "y", "approved_id": "a"},
                ],
                {"a", "b"},
            )


if __name__ == "__main__":
    unittest.main()
