# ruff: noqa: I001
import unittest
from score import score_rows, summaries, convert_label

E = "a" * 64
H = "b" * 64


def fixture():
    parent = {
        "id": "parent",
        "paper": "p",
        "edition": E,
        "page": 1,
        "page_sha256": H,
        "start": 0,
        "end": 250,
    }
    children = []
    for arm, k in (("a", 125), ("b", 100)):
        for i, (lo, hi) in enumerate(((0, k), (k, 250)), 1):
            children.append(
                dict(
                    parent,
                    id=f"{arm}{i}",
                    parent_id="parent",
                    arm=arm,
                    ordinal=i,
                    start=lo,
                    end=hi,
                    len=hi - lo,
                )
            )
    ref = dict(parent, id="r", start=115, end=120, char_cost=5)
    point = {"alternatives": [[ref]]}
    labels = {
        "N1": {"status": "complete", "points": [point]},
        "N2": {"status": "partial", "points": [point]},
        "N3": {"status": "insufficient", "points": []},
        "N4": {"status": "uncertain", "points": [point]},
    }
    sources = {id: ("p", E) for id in labels}
    rows = []
    for arm in ("a", "b"):
        for id in labels:
            rows.append(
                {
                    "arm": arm,
                    "question": id,
                    "status": "ok",
                    "ranked_ids": [arm + "1"],
                    "packed_ids": [arm + "1"],
                    "packed_chars": 125 if arm == "a" else 100,
                    "search_calls": 1,
                    "fetch_calls": 1,
                    "search_ms": None,
                    "fetch_ms": None,
                }
            )
    return [parent], children, {"reviewer": labels}, sources, rows


class Tests(unittest.TestCase):
    def test_partial_does_not_get_full_question_credit(self):
        result = score_rows(*fixture(), formal=False)
        by = {(r["arm"], r["question"]): r for r in result}
        self.assertTrue(by["a", "N1"]["packed_full_all12"])
        self.assertFalse(by["a", "N2"]["packed_full_all12"])
        self.assertEqual(by["a", "N2"]["result"]["packed"]["complete_groups"], 1)
        self.assertIsNone(by["a", "N4"]["result"]["packed"]["complete_groups"])
        self.assertFalse(by["a", "N4"]["packed_full_all12"])

    def test_summary_denominators_and_leave_out(self):
        result = score_rows(*fixture(), formal=False)
        summary, _pairs, sensitivity = summaries(result)
        a = next(r for r in summary if r["stratum"] == "all" and r["arm"] == "a")
        self.assertEqual(
            (a["planned"], a["adjudicable_complete_scored"], a["packed_full_all12_n"]),
            (4, 1, 1),
        )
        self.assertEqual((a["packed_known_groups"], a["all_testable_points"]), (2, 2))
        self.assertEqual(a["uncertain_nonempty_packed"], 1)
        self.assertIsNone(a["search_ms"])
        self.assertEqual(
            next(r for r in sensitivity if r["stratum"] == "all")[
                "packed_full_all12_B_minus_A_negative"
            ],
            1,
        )
        self.assertEqual(
            next(r for r in sensitivity if r["stratum"] == "leave_out:p")[
                "paired_questions"
            ],
            0,
        )

    def test_fail_closed(self):
        p, c, r, s, rows = fixture()
        with self.assertRaises(ValueError):
            score_rows(p, c, r, s, rows[:-1], formal=False)
        with self.assertRaises(ValueError):
            convert_label("x", {"status": "complete", "points": []})
        result = score_rows(
            p, c, r, s, [dict(rows[0], status="fail"), *rows[1:]], formal=False
        )
        summary, _, _ = summaries(result)
        a = next(x for x in summary if x["stratum"] == "all" and x["arm"] == "a")
        self.assertEqual(a["failed"], 1)
        self.assertEqual(a["adjudicable_complete_scored"], 0)


if __name__ == "__main__":
    unittest.main()
