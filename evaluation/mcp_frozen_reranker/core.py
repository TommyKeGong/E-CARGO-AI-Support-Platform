"""Blind, evaluation-only utilities; no access to labels or corpus files."""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable, Sequence

LIMIT = 20
RETURN = 5
PACK = 3
CHARS = 2400


def sha_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def checked_order(ids: Sequence[str]) -> list[str]:
    result = list(ids)
    if len(result) > LIMIT or len(result) != len(set(result)):
        raise ValueError("Invalid candidate pool")
    if any(not isinstance(i, str) or not i for i in result):
        raise ValueError("Invalid candidate ID")
    return result


def rerank(
    ids: Sequence[str],
    bodies: Sequence[str],
    query: str,
    predict: Callable[[list[tuple[str, str]]], Sequence[float]],
) -> list[str]:
    original = checked_order(ids)
    if (
        len(bodies) != len(original)
        or not isinstance(query, str)
        or not 1 <= len(query) <= 512
        or any(not isinstance(x, str) or not x for x in bodies)
    ):
        raise ValueError("Invalid query/passage pair")
    if not original:
        return []
    scores = list(predict([(query, body) for body in bodies]))
    if len(scores) != len(original) or any(not math.isfinite(s) for s in scores):
        raise ValueError("Invalid model scores")
    return [original[i] for i in sorted(range(len(original)), key=lambda i: -scores[i])]


def pack(ids: Sequence[str], lengths: dict[str, int]) -> tuple[list[str], int]:
    result = []
    total = 0
    for item in checked_order(ids)[:RETURN]:
        length = lengths[item]
        if type(length) is not int or length <= 0:
            raise ValueError("Invalid whole passage length")
        if len(result) < PACK and total + length <= CHARS:
            result.append(item)
            total += length
    return result, total
