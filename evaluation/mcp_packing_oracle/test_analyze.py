"""Synthetic deterministic OR/AND, cost, pool and rank diagnostic controls."""

from __future__ import annotations

import unittest

from analyze import Item, covers, diagnose, oracle


def items(costs):
    return [
        Item(alias, f"ev-{alias}", cost, idx + 1)
        for idx, (alias, cost) in enumerate(costs)
    ]


class PackingOracleTests(unittest.TestCase):
    def test_and_or_and_overlapping_group(self):
        group = [[["a", "b"], ["c"]], [["a"]]]
        self.assertEqual(covers(group, ["a"]), (False, True))
        self.assertEqual(covers(group, ["a", "b"]), (True, True))
        top = items([("a", 200), ("b", 300), ("c", 100)])
        result = oracle(top, group, 2, 2400)
        self.assertTrue(result["complete"])
        self.assertEqual(result["aliases"], ["a", "c"])
        self.assertEqual(result["group_count"], 2)
        self.assertEqual(result["unicode_chars"], 300)

    def test_single_excerpt_can_satisfy_two_groups(self):
        top = items([("a", 20), ("b", 500)])
        result = oracle(top, [[["a"]], [["a"], ["b"]]], 1, 2400)
        self.assertTrue(result["complete"])
        self.assertEqual(result["group_count"], 2)
        self.assertEqual(result["aliases"], ["a"])

    def test_no_alternatives_not_vacuous(self):
        top = items([("a", 10), ("b", 20)])
        result = diagnose(top, ["a"], [[], [["b"]]], {"a", "b"})
        self.assertEqual(result["classification"], "pool_missing")
        self.assertEqual(
            result["group_classifications"], ["pool_missing", "recoverable_pack_miss"]
        )
        self.assertFalse(result["oracle"]["complete"])
        self.assertEqual(result["oracle"]["group_count"], 1)

    def test_pool_has_alternative_but_top5_missing(self):
        top = items([("a", 10), ("b", 20)])
        result = diagnose(top, ["a"], [[["x"]]], {"a", "b", "x"})
        self.assertEqual(result["classification"], "top5_missing")

    def test_rank4_or5_miss_recoverable(self):
        top = items([(c, 10) for c in "abcde"])
        result = diagnose(top, ["a", "b", "c"], [[["a", "e"]]], set("abcde"))
        self.assertEqual(result["classification"], "recoverable_pack_miss")
        self.assertEqual(result["recoverable_rank_dependency"], "must_include_rank4or5")
        self.assertEqual(result["oracle"]["ranks"], [1, 5])
        self.assertEqual(result["oracle"]["subsets_enumerated"], 26)

    def test_rank1to3_exists_but_mechanical_different(self):
        top = items([(c, 10) for c in "abcde"])
        result = diagnose(top, ["b", "d", "e"], [[["a", "c"]]], set("abcde"))
        self.assertEqual(
            result["recoverable_rank_dependency"], "feasible_within_rank1to3"
        )

    def test_cost_cap_only(self):
        top = items([("a", 2000), ("b", 1800), ("c", 10)])
        result = diagnose(top, ["a", "c"], [[["a", "b"]]], {"a", "b", "c"})
        self.assertEqual(result["classification"], "top5_budget_impossible")
        self.assertEqual(
            result["budget_dependency"], "char_cap_only_relaxation_suffices"
        )
        self.assertTrue(result["curve"]["2"]["uncapped"]["complete"])
        self.assertFalse(result["curve"]["5"]["cap2400"]["complete"])

    def test_item_cap_only(self):
        top = items([(c, 100) for c in "abcd"])
        result = diagnose(top, ["a", "b", "c"], [[[c]] for c in "abcd"], set("abcd"))
        self.assertEqual(
            result["budget_dependency"], "item_cap_only_relaxation_suffices"
        )
        self.assertEqual(result["oracle"]["group_count"], 3)
        self.assertEqual(result["oracle"]["individually_feasible"], [True] * 4)
        self.assertFalse(result["curve"]["3"]["uncapped"]["complete"])
        self.assertTrue(result["curve"]["4"]["cap2400"]["complete"])

    def test_both_caps(self):
        top = items([(c, 800) for c in "abcd"])
        result = diagnose(top, ["a", "b", "c"], [[[c]] for c in "abcd"], set("abcd"))
        self.assertEqual(result["budget_dependency"], "need_relax_both_caps")
        self.assertTrue(result["curve"]["4"]["uncapped"]["complete"])

    def test_max_groups_first_then_cost_and_real_id(self):
        top = [Item("a", "z", 20, 1), Item("b", "a", 20, 2), Item("c", "b", 5, 3)]
        self.assertEqual(oracle(top, [[["a"], ["b"]]], 1, None)["aliases"], ["b"])
        self.assertEqual(oracle(top, [[["a"], ["c"]]], 1, None)["aliases"], ["c"])
        # All zero-hit choices tie; empty uses minimum characters.
        self.assertEqual(oracle(top, [[["outside"]]], 3, None)["aliases"], [])
        # One complete bigger subset must beat cheaper partial.
        self.assertEqual(
            oracle(top, [[["a"]], [["c"]]], 2, None)["aliases"], ["a", "c"]
        )

    def test_unbounded_curve_all_32_subsets(self):
        top = items([(c, 100) for c in "abcde"])
        self.assertEqual(oracle(top, [[["a"]]], 5, None)["subsets_enumerated"], 32)


if __name__ == "__main__":
    unittest.main()
