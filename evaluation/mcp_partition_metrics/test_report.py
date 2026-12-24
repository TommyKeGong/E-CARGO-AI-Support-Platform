# ruff: noqa: I001
import unittest
from metrics import Question, Span  # pinned module loaded first
from bounds import Group
from report import evaluate, summarize


class ReportTest(unittest.TestCase):
    def test_paired_and_failure(self):
        e, h = "a" * 64, "b" * 64
        p = {
            "id": "P",
            "paper": "paper",
            "edition": e,
            "page": 1,
            "page_sha256": h,
            "start": 0,
            "end": 250,
        }
        children = []
        for arm, k in (("a", 125), ("b", 100)):
            for i, (lo, hi) in enumerate(((0, k), (k, 250)), 1):
                children.append(
                    dict(
                        p,
                        id=f"{arm}{i}",
                        parent_id="P",
                        arm=arm,
                        ordinal=i,
                        start=lo,
                        end=hi,
                        len=hi - lo,
                    )
                )
        q = Question(
            "q", True, (Group("g", ((Span("r", "paper", e, 1, h, 115, 120, 5),),)),)
        )
        rows = []
        for arm in ("a", "b"):
            rows.append(
                {
                    "arm": arm,
                    "method": "m",
                    "question": "q",
                    "status": "ok",
                    "search_calls": 1,
                    "fetch_calls": 1,
                    "search_ms": 1.0,
                    "fetch_ms": 1.0,
                    "ranked_ids": [arm + "1"],
                    "packed_ids": [arm + "1"],
                    "packed_chars": 125 if arm == "a" else 100,
                }
            )
        data, pairs = evaluate(
            [p],
            children,
            {"r": [q]},
            {"q": ("paper", e)},
            ["m"],
            rows,
            enforce_pins=False,
        )
        _, summary = summarize(data, pairs)
        self.assertEqual(summary[0]["packed_complete_delta_A_better"], 1)
        failed = [rows[0], dict(rows[1], status="failed")]
        data, pairs = evaluate(
            [p],
            children,
            {"r": [q]},
            {"q": ("paper", e)},
            ["m"],
            failed,
            enforce_pins=False,
        )
        self.assertIsNone(pairs[0]["delta"])


if __name__ == "__main__":
    unittest.main()
