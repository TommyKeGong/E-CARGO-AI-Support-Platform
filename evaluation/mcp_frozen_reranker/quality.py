"""Pure metadata scorer. The runner never imports this module or judgment files."""

from __future__ import annotations

from itertools import combinations

from core import pack


def hit(groups, ids):
    have = set(ids)
    mask = [any(set(alt) <= have for alt in group) for group in groups]
    return {
        "groups_hit": sum(mask),
        "groups_total": len(mask),
        "complete": bool(mask) and all(mask),
    }


def oracle(groups, ids, lengths):
    # Drop irrelevant items only; they cannot improve this monotone predicate.
    relevant = sorted(set(ids) & {x for g in groups for alt in g for x in alt})
    if len(relevant) > 64:
        raise ValueError("Unexpected label candidate scope")
    best = None
    for size in range(min(3, len(relevant)) + 1):
        for selected in combinations(relevant, size):
            chars = sum(lengths[x] for x in selected)
            if chars <= 2400:
                score = hit(groups, selected)
                key = (-score["groups_hit"], size, chars, selected)
                if best is None or key < best[0]:
                    best = key, score, list(selected)
    return {**best[1], "witness": best[2]}


def validate_groups(groups, bank):
    if not isinstance(groups, list):
        raise TypeError("Expected OR-of-AND groups")
    for group in groups:
        if not isinstance(group, list):
            raise TypeError("Each required group is a list of alternatives")
        for alt in group:
            if (
                not isinstance(alt, list)
                or not alt
                or len(set(alt)) != len(alt)
                or not set(alt) <= bank.keys()
            ):
                raise ValueError("Unknown or malformed alternative")


def score_row(row, groups, bank):
    """Arguments use exact evidence IDs, not prose or semantic annotations."""
    validate_groups(groups, bank)
    lengths = {i: x["chars"] for i, x in bank.items()}
    if any(type(x) is not int or x <= 0 for x in lengths.values()):
        raise ValueError("Invalid bank length")
    base = row["depth_ids"]["20"]
    cross = row["cross_order_ids"]
    if (
        len(base) != len(set(base))
        or len(cross) != len(set(cross))
        or len(base) > 20
        or set(base) != set(cross)
        or not set(base) <= bank.keys()
        or base[:5] != row["public_top5_ids"]
        or cross[:5] != row["cross_top5_ids"]
        or row["cross_model_pairs"] != len(base)
        or row["cross_authority_rechecks"] != len(base)
        or row["cross_model_batches"] != (len(base) + 3) // 4
    ):
        raise ValueError("Pool/rerank invariant failed")
    result = {}
    for name, ids, prefix in (
        ("original", base, "public"),
        ("reranked", cross, "cross"),
    ):
        packed, chars = pack(ids, lengths)
        if (
            packed != row[prefix + "_packed_ids"]
            or chars != row[prefix + "_packed_chars"]
            or row[prefix + "_fetch_calls"] != min(5, len(ids))
        ):
            raise ValueError("Packing or fetch budget mismatch")
        result[name] = {"top5": hit(groups, ids[:5]), "pack": hit(groups, packed)}
    result["pool20"] = hit(groups, base)
    result["oracle20"] = oracle(groups, base, lengths)
    result["approved_pool"] = hit(groups, bank)
    result["approved_oracle"] = oracle(groups, bank, lengths)
    return result
