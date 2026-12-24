# ruff: noqa: I001
import unittest

from metrics import exhaustive, paired, score_one, validate_equal_banks
from bounds import CoordinateMetric, Group, Question, Span

E = "a" * 64
H = "b" * 64


def s(id, start, end, *, paper="p", edition=E, page=1):
    return Span(id, paper, edition, page, H, start, end, end - start)


def q(*alts):
    return Question("q", True, tuple(Group(str(i), a) for i, a in enumerate(alts)))


class Tests(unittest.TestCase):
    def test_exact_contiguous_and_gap(self):
        wanted = q(((s("r", 10, 90),),))
        bank = [s("x", 0, 50), s("y", 50, 100)]
        r = score_one(wanted, bank, ("p", E), ["x", "y"], ["x", "y"])
        self.assertTrue(r["packed"]["complete_question"])
        self.assertEqual(r["pool_budget_oracle"]["status"], "YES")
        b = [s("x", 0, 50), s("y", 51, 100)]
        r = score_one(wanted, b, ("p", E), ["x", "y"], ["x", "y"])
        self.assertFalse(r["packed"]["complete_question"])
        self.assertEqual(r["pool_budget_oracle"]["status"], "NO")

    def test_wrong_source_page_version(self):
        wanted = q(((s("r", 10, 90),),))
        bank = [
            s("x", 0, 100, paper="other"),
            s("y", 0, 100, edition="c" * 64),
            s("z", 0, 100, page=2),
        ]
        r = score_one(wanted, bank, ("p", E), ["x", "y", "z"], ["x", "y", "z"])
        self.assertTrue(r["source_version_hit_top5"])
        self.assertFalse(r["ranked"]["complete_question"])

    def test_or_and_budget(self):
        wanted = q(
            ((s("a", 10, 20), s("b", 30, 40)), (s("c", 50, 60),)), ((s("d", 70, 80),),)
        )
        bank = [s("x", 10, 20), s("y", 30, 40), s("z", 50, 60), s("w", 70, 80)]
        m = CoordinateMetric(wanted, bank)
        r = exhaustive(m, m.bank)
        self.assertEqual(r["status"], "YES")
        self.assertEqual(r["examined"], 15)
        self.assertEqual(r["witness"], ["w", "z"])

    def test_budget_four_distinct_required_intervals(self):
        refs = tuple(s(f"r{i}", i * 100, i * 100 + 50) for i in range(4))
        bank = [s(f"b{i}", i * 100, i * 100 + 50) for i in range(4)]
        m = CoordinateMetric(q((refs,)), bank)
        self.assertTrue(m.coverage(m.mask_for_ids(m.bank))["complete_question"])
        self.assertEqual(exhaustive(m, m.bank)["status"], "NO")

    def test_char_budget_keeps_overlap_cost(self):
        refs = (s("r", 0, 2500),)
        bank = [s("a", 0, 800), s("b", 800, 1700), s("c", 1700, 2500)]
        m = CoordinateMetric(q((refs,)), bank)
        self.assertEqual(exhaustive(m, m.bank)["status"], "NO")

    def test_control_and_paired(self):
        control = Question("u", False, ())
        bank = [s("a", 0, 100)]
        a = score_one(control, bank, ("p", E), [], [])
        b = score_one(control, bank, ("p", E), ["a"], ["a"])
        self.assertIsNone(paired(a, b)["packed_complete_delta"])
        self.assertEqual(b["pool_budget_oracle"]["status"], "NOT_APPLICABLE")

    def test_geometry(self):
        p = {
            "id": "p0",
            "paper": "p",
            "edition": E,
            "page": 1,
            "page_sha256": H,
            "start": 0,
            "end": 250,
        }
        rows = []
        for arm, k in (("a", 125), ("b", 100)):
            for i, (lo, hi) in enumerate(((0, k), (k, 250)), 1):
                rows.append(
                    dict(
                        p,
                        id=f"{arm}{i}",
                        parent_id="p0",
                        arm=arm,
                        ordinal=i,
                        start=lo,
                        end=hi,
                        len=hi - lo,
                    )
                )
        result = validate_equal_banks([p], rows)
        self.assertEqual(len(result["a"]), 2)
        self.assertEqual(sum(s.char_cost for s in result["a"]), 250)
        bad = [dict(rows[0], end=124, len=124), *rows[1:]]
        with self.assertRaises(ValueError):
            validate_equal_banks([p], bad)


if __name__ == "__main__":
    unittest.main()
