from quality import hit, oracle


def test_exact_group_and_or():
    groups = [[["a", "b"], ["c"]], [["d"]], []]
    assert hit(groups, ["a", "d"]) == {
        "groups_hit": 1,
        "groups_total": 3,
        "complete": False,
    }
    assert hit(groups, ["c", "d"]) == {
        "groups_hit": 2,
        "groups_total": 3,
        "complete": False,
    }


def test_budget_limit():
    groups = [[["a"]], [["b"]], [["c"]]]
    lengths = {"a": 1000, "b": 1000, "c": 1000, "junk": 10}
    assert oracle(groups, lengths, lengths)["groups_hit"] == 2
    assert oracle(groups, lengths, lengths)["witness"] == ["a", "b"]


def test_oracle_three_passages_max():
    groups = [[[x]] for x in "abcd"]
    lengths = dict.fromkeys("abcd", 1)
    assert oracle(groups, lengths, lengths)["groups_hit"] == 3
