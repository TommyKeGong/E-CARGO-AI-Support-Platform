import pytest
from core import pack, rerank


def test_stable_pairs_and_ties():
    def predict(pairs):
        assert pairs == [
            (" exact?", "alpha"),
            (" exact?", "beta"),
            (" exact?", "gamma"),
        ]
        return [0.1, 0.9, 0.9]

    assert rerank(["a", "b", "c"], ["alpha", "beta", "gamma"], " exact?", predict) == [
        "b",
        "c",
        "a",
    ]


def test_empty_does_not_call_model():
    assert rerank([], [], "question", lambda _: pytest.fail("called")) == []


@pytest.mark.parametrize("scores", [[1.0], [1.0, float("nan")], [1.0, float("inf")]])
def test_bad_output(scores):
    with pytest.raises(ValueError):
        rerank(["a", "b"], ["alpha", "beta"], "q", lambda _: scores)


def test_reject_duplicate_and_over_depth():
    for ids in (["a", "a"], list(map(str, range(21)))):
        with pytest.raises(ValueError):
            rerank(ids, ["x"] * len(ids), "q", lambda _: [])


def test_budget_whole_passages_and_return_limit():
    assert pack(
        list("abcdef"), {"a": 2401, "b": 1000, "c": 1000, "d": 401, "e": 400, "f": 1}
    ) == (
        ["b", "c", "e"],
        2400,
    )
    assert pack(list("abcdef"), dict.fromkeys("abcdef", 1)) == (["a", "b", "c"], 3)


def test_original_not_modified():
    original = ["a", "b"]
    assert rerank(original, ["x", "y"], "q", lambda _: [0, 1]) == ["b", "a"]
    assert original == ["a", "b"]
