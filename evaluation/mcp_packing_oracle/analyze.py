"""Metadata-only post-hoc R1 evidence subset diagnostic. No models or PDFs."""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

QRELS_SHA = "98663843a0e5c882b745cc20a482ccf59cbb2fa8d8117150befe2c97a7ba941e"
META_SHA = "e94bce4aecc00c309fec6e881fb58b1000c493d20d16c65ca530e4c4d9f63906"
RECEIPT_SHA = "cdf9a85a09e617b2546b9141f109d0d2295739126cbbfa0fcb2bdf0fb3f041a8"
METHODS = ("bm25", "dense", "hybrid")
CONDITIONS = ("raw", "stripped")
CLASSES = (
    "pool_missing",
    "top5_missing",
    "top5_budget_impossible",
    "recoverable_pack_miss",
    "actual_complete",
)
ITEMS, CHARS = 3, 2400


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pinned(path, digest):
    data = Path(path).read_bytes()
    if sha(data) != digest:
        raise ValueError("Frozen input digest mismatch")
    return data


@dataclass(frozen=True)
class Item:
    alias: str
    evidence_id: str
    unicode_chars: int
    rank: int


def covers(groups, aliases):
    present = set(aliases)
    return tuple(
        any(set(alt) <= present for alt in alternatives) for alternatives in groups
    )


def oracle(top, groups, k, cap):
    """Exact feasible subset of frozen *actual* Top5, not deployable."""
    if len(top) > 5 or k < 0 or k > 5 or not groups:
        raise ValueError("Invalid bounded oracle input")
    ranked = None
    selected = None
    tested = 0
    feasible = 0
    possible = [False] * len(groups)
    for n in range(min(k, len(top)) + 1):
        for subset in itertools.combinations(top, n):
            tested += 1
            cost = sum(x.unicode_chars for x in subset)
            if cap is not None and cost > cap:
                continue
            feasible += 1
            hits = covers(groups, (x.alias for x in subset))
            possible = [old or new for old, new in zip(possible, hits, strict=True)]
            # Full objective then group count then real cost and canonical ID
            # tuple; stable regardless of rank iteration/ties.
            key = (
                -int(all(hits)),
                -sum(hits),
                cost,
                tuple(sorted(x.evidence_id for x in subset)),
            )
            if ranked is None or key < ranked:
                ranked = key
                selected = {
                    "complete": all(hits),
                    "group_count": sum(hits),
                    "groups": list(hits),
                    "unicode_chars": cost,
                    "ranks": [x.rank for x in subset],
                    "aliases": [x.alias for x in subset],
                    "evidence_ids": [x.evidence_id for x in subset],
                }
    assert selected is not None
    return dict(
        selected,
        subsets_enumerated=tested,
        subsets_feasible=feasible,
        individually_feasible=possible,
    )


def diagnose(top, packed, groups, pool):
    if not groups or not set(packed) <= {x.alias for x in top}:
        raise ValueError("Invalid group/packing input")
    pool_groups = covers(groups, pool)
    top_groups = covers(groups, (x.alias for x in top))
    actual_groups = covers(groups, packed)
    budget = oracle(top, groups, ITEMS, CHARS)
    curve = {
        str(k): {
            "cap2400": oracle(top, groups, k, CHARS),
            "uncapped": oracle(top, groups, k, None),
        }
        for k in range(1, 6)
    }
    assert curve[str(ITEMS)]["cap2400"] == budget
    top3 = oracle(top[:3], groups, ITEMS, CHARS)
    classification = (
        "pool_missing"
        if not all(pool_groups)
        else "top5_missing"
        if not all(top_groups)
        else "top5_budget_impossible"
        if not budget["complete"]
        else "recoverable_pack_miss"
        if not all(actual_groups)
        else "actual_complete"
    )
    rank_dependency = None
    if classification == "recoverable_pack_miss":
        rank_dependency = (
            "feasible_within_rank1to3" if top3["complete"] else "must_include_rank4or5"
        )
    cap_dependency = None
    if classification == "top5_budget_impossible":
        items3_uncapped = curve["3"]["uncapped"]["complete"]
        items5_capped = curve["5"]["cap2400"]["complete"]
        cap_dependency = (
            "either_cap_relaxation_suffices"
            if items3_uncapped and items5_capped
            else "char_cap_only_relaxation_suffices"
            if items3_uncapped
            else "item_cap_only_relaxation_suffices"
            if items5_capped
            else "need_relax_both_caps"
        )
    group_classifications = [
        "pool_missing"
        if not pool_ok
        else "top5_missing"
        if not top_ok
        else "top5_budget_impossible"
        if not feasible
        else "recoverable_pack_miss"
        if not actual
        else "actual_complete"
        for pool_ok, top_ok, feasible, actual in zip(
            pool_groups,
            top_groups,
            budget["individually_feasible"],
            actual_groups,
            strict=True,
        )
    ]
    assert not all(actual_groups) or budget["complete"]
    assert budget["group_count"] >= sum(actual_groups)
    return {
        "classification": classification,
        "group_classifications": group_classifications,
        "recoverable_rank_dependency": rank_dependency,
        "budget_dependency": cap_dependency,
        "pool_groups": list(pool_groups),
        "top5_groups": list(top_groups),
        "actual_groups": list(actual_groups),
        "oracle": budget,
        "top3_oracle": top3,
        "curve": curve,
    }


def load_metadata(path):
    values = [json.loads(line) for line in pinned(path, META_SHA).splitlines() if line]
    by_alias = {row["id"]: row for row in values}
    if len(values) != 315 or len(by_alias) != 315 or any("text" in x for x in values):
        raise ValueError("Unexpected approved metadata inventory")
    for m in values:
        if not 0 <= m["start_char"] < m["end_char"] or not len(m["sha256"]) == 64:
            raise ValueError("Invalid metadata range")
    return by_alias


def load_qrels(path, metadata):
    qrels = json.loads(pinned(path, QRELS_SHA))
    if qrels["approved_metadata_sha256"] != META_SHA or qrels["budget"] != {
        "top5": 5,
        "pack_items": 3,
        "pack_unicode_chars": 2400,
    }:
        raise ValueError("Inconsistent qrels metadata/budget")
    result = {}
    for q in qrels["questions"]:
        family = q["id"]
        if family in result:
            raise ValueError("Duplicate family qrel")
        pool = {alias for alias, m in metadata.items() if m["doi"] == q["doi"]}
        groups = [g["alternatives"] for g in q["evidence_groups"]]
        if not groups or any(
            not alt or not set(alt) <= pool or len(alt) != len(set(alt))
            for group in groups
            for alt in group
        ):
            raise ValueError("Invalid frozen alternative or outside source scope")
        pool_available = covers(groups, pool)
        if (
            sum(pool_available) != q["oracle"]["pool_available_groups"]
            or len(groups) != q["oracle"]["required_groups"]
        ):
            raise ValueError("Qrel availability mismatch")
        result[family] = {
            "id": family,
            "doi": q["doi"],
            "source_status": q["source_status"],
            "pool_status": q["pool_status"],
            "groups": groups,
        }
    if set(result) != {f"R{i:02d}" for i in range(1, 17)}:
        raise ValueError("Wrong reviewed families")
    return result


def extract(receipt, qrels, metadata):
    if (
        receipt["methods"] != list(METHODS)
        or receipt["conditions"] != list(CONDITIONS)
        or receipt["budget"]
        != {
            "max_search_results": 5,
            "max_fetches": 5,
            "max_packed": 3,
            "max_packed_unicode_chars": 2400,
        }
        or receipt["eligible_count"] != 315
    ):
        raise ValueError("Receipt scope/budget mismatch")
    if (
        not receipt["protected_official_sdk"]
        or not receipt["reader_read_only"]
        or receipt["generation_calls"]
        or receipt["external_ai_hosts"]
        or receipt["qrels_access"]
        or receipt["scored"]
        or receipt["annotation_frozen_external_sha256"] != QRELS_SHA
    ):
        raise ValueError("Receipt provenance mismatch")
    expected = {
        (m, c, f"{family}-{form}")
        for m in METHODS
        for c in CONDITIONS
        for family in qrels
        for form in ("A", "B")
    }
    if len(receipt["query_rows"]) != len(expected):
        raise ValueError("Wrong receipt row count")
    seen = set()
    identity = {}
    reverse = {}
    result = []
    for row in receipt["query_rows"]:
        method, condition, query = row["method"], row["condition"], row["id"]
        key = (method, condition, query)
        if key not in expected or key in seen:
            raise ValueError("Unexpected row")
        seen.add(key)
        family = query.rsplit("-", 1)[0]
        q = qrels[family]
        pool = {alias for alias, m in metadata.items() if m["doi"] == q["doi"]}
        scoped_sources = {metadata[alias]["source_key"] for alias in pool}
        trace = row["scope_trace"]
        if (
            trace["selected_type"] != "doi"
            or trace["scope_count"] != len(pool)
            or set(trace["scope_sources"]) != scoped_sources
            or len(scoped_sources) != 1
        ):
            raise ValueError("Scope trace inconsistent")
        found, fetched = row["search_results"], row["fetch_results"]
        if (
            row["status"] != "ok"
            or row["error"] is not None
            or row["search_calls"] != 1
            or row["fetch_calls"] != len(fetched)
            or len(found) != len(fetched)
            or len(found) > 5
        ):
            raise ValueError("Unverified search/fetch row")
        items = []
        for pos, (s, f) in enumerate(zip(found, fetched, strict=True), 1):
            if (
                dict(f, status=s.get("status")) != {**s, "status": s.get("status")}
                or f["status"] != "verified"
            ):
                raise ValueError("Fetch differs from search result")
            alias = s["excerpt_id"]
            if alias not in pool:
                raise ValueError("Wrong authorized source")
            meta = metadata[alias]
            eid = s["evidence_id"]
            if (
                s["source"],
                s["paper"],
                s["edition"],
                s["physical_page"],
                s["excerpt_sha256"],
                s["unicode_chars"],
            ) != (
                meta["source_key"],
                meta["paper"],
                meta["edition"],
                meta["page"],
                meta["sha256"],
                meta["end_char"] - meta["start_char"],
            ):
                raise ValueError("Actual result metadata mismatch")
            if (
                not eid.startswith("ev1_")
                or len(eid) != 68
                or identity.setdefault(alias, eid) != eid
                or reverse.setdefault(eid, alias) != alias
            ):
                raise ValueError("Inconsistent actual ID")
            items.append(Item(alias, eid, s["unicode_chars"], pos))
        if len({x.alias for x in items}) != len(items):
            raise ValueError("Duplicate candidate")
        packed = row["packed_excerpt_ids"]
        if (
            len(packed) != len(set(packed))
            or len(packed) > 3
            or not set(packed) <= {x.alias for x in items}
        ):
            raise ValueError("Invalid actual pack")
        mapping = {x.alias: x for x in items}
        if (
            [mapping[x].evidence_id for x in packed] != row["packed_evidence_ids"]
            or sum(mapping[x].unicode_chars for x in packed)
            != row["packed_unicode_chars"]
            or row["packed_unicode_chars"] > CHARS
        ):
            raise ValueError("Packed identities/cost disagreement")
        diagnosis = diagnose(items, packed, q["groups"], pool)
        result.append(
            {
                "method": method,
                "condition": condition,
                "family": family,
                "wording": query[-1],
                "query": query,
                "required_groups": len(q["groups"]),
                "scope_pool_count": len(pool),
                "ranked": [
                    {
                        "alias": x.alias,
                        "evidence_id": x.evidence_id,
                        "chars": x.unicode_chars,
                        "rank": x.rank,
                    }
                    for x in items
                ],
                "actual_pack": packed,
                "actual_pack_ranks": [mapping[x].rank for x in packed],
                "actual_chars": row["packed_unicode_chars"],
                **diagnosis,
            }
        )
    if seen != expected:
        raise ValueError("Missing rows")
    return sorted(result, key=lambda r: (r["method"], r["condition"], r["query"]))


def group_total(rows, key):
    return sum(sum(row[key]) for row in rows)


def both_some_neither(rows, indicator):
    family_counts = Counter()
    for family in {r["family"] for r in rows}:
        group = [r for r in rows if r["family"] == family]
        assert len(group) == 2
        family_counts[sum(int(indicator(r)) for r in group)] += 1
    return {
        "both": family_counts[2],
        "one": family_counts[1],
        "neither": family_counts[0],
    }


def summaries(rows):
    breakdown = []
    budgets = []
    pairs = []
    for method in METHODS:
        for condition in CONDITIONS:
            group = [
                r for r in rows if r["method"] == method and r["condition"] == condition
            ]
            classes = Counter(r["classification"] for r in group)
            group_classes = Counter(
                category for r in group for category in r["group_classifications"]
            )
            ranks = Counter(r["recoverable_rank_dependency"] for r in group)
            budget_dep = Counter(r["budget_dependency"] for r in group)
            family_actual = both_some_neither(group, lambda r: all(r["actual_groups"]))
            family_oracle = both_some_neither(group, lambda r: r["oracle"]["complete"])
            breakdown.append(
                {
                    "method": method,
                    "condition": condition,
                    "rows": len(group),
                    "families": len({r["family"] for r in group}),
                    "required_groups": sum(r["required_groups"] for r in group),
                    "pool_available_groups": group_total(group, "pool_groups"),
                    "top5_groups": group_total(group, "top5_groups"),
                    "actual_groups": group_total(group, "actual_groups"),
                    "oracle_groups": sum(r["oracle"]["group_count"] for r in group),
                    **{name: classes[name] for name in CLASSES},
                    **{"group_" + name: group_classes[name] for name in CLASSES},
                    "recoverable_within_top3": ranks["feasible_within_rank1to3"],
                    "recoverable_needs_rank4or5": ranks["must_include_rank4or5"],
                    **{
                        name: budget_dep[name]
                        for name in (
                            "either_cap_relaxation_suffices",
                            "char_cap_only_relaxation_suffices",
                            "item_cap_only_relaxation_suffices",
                            "need_relax_both_caps",
                        )
                    },
                    **{
                        "actual_family_" + key: val
                        for key, val in family_actual.items()
                    },
                    **{
                        "oracle_family_" + key: val
                        for key, val in family_oracle.items()
                    },
                }
            )
            for k in range(1, 6):
                for cap in ("cap2400", "uncapped"):
                    values = [r["curve"][str(k)][cap] for r in group]
                    fam = both_some_neither(
                        group,
                        lambda r, k=k, cap=cap: r["curve"][str(k)][cap]["complete"],
                    )
                    budgets.append(
                        {
                            "method": method,
                            "condition": condition,
                            "budget_items": k,
                            "char_budget": cap,
                            "complete_rows": sum(r["complete"] for r in values),
                            "total_groups": sum(r["group_count"] for r in values),
                            "summed_selected_chars": sum(
                                r["unicode_chars"] for r in values
                            ),
                            "families_both": fam["both"],
                            "families_one": fam["one"],
                            "families_neither": fam["neither"],
                        }
                    )
        raw = {
            r["query"]: r
            for r in rows
            if r["method"] == method and r["condition"] == "raw"
        }
        stripped = {
            r["query"]: r
            for r in rows
            if r["method"] == method and r["condition"] == "stripped"
        }
        assert set(raw) == set(stripped)
        for level, fn in (
            ("actual", lambda r: all(r["actual_groups"])),
            ("oracle", lambda r: r["oracle"]["complete"]),
        ):
            outcomes = Counter((bool(fn(raw[q])), bool(fn(stripped[q]))) for q in raw)
            pairs.append(
                {
                    "method": method,
                    "level": level,
                    "paired_rows": len(raw),
                    "both_complete": outcomes[(True, True)],
                    "raw_only": outcomes[(True, False)],
                    "stripped_only": outcomes[(False, True)],
                    "neither": outcomes[(False, False)],
                }
            )
    return breakdown, budgets, pairs


def csv_out(path, rows):
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def svg_chart(path, breakdown):
    # Metadata-only stacked categories, no artwork/model. Fixed common axis.
    colors = ("#697687", "#d46f4a", "#d4ac47", "#6ca5cb", "#3a9d76")
    body = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="920" height="390" viewBox="0 0 920 390">',
        '<rect width="920" height="390" fill="#fff"/>',
        '<g font-family="Arial, sans-serif" font-size="14" fill="#182233">',
        '<text x="24" y="28" font-size="20" font-weight="bold">R1 evidence packaging diagnostic (not answer accuracy)</text>',
        '<text x="24" y="49" font-size="12">Each bar: 32 query variants / 16 paired semantic families. Same Top5, 3 items / 2400 characters.</text>',
    ]
    x0 = 155
    for idx, row in enumerate(breakdown):
        y = 75 + idx * 39
        body.append(
            f'<text x="24" y="{y + 16}">{row["method"]} / {row["condition"]}</text>'
        )
        x = x0
        for name, col in zip(CLASSES, colors, strict=True):
            count = row[name]
            if count:
                w = count * 20
                body.extend(
                    [
                        f'<rect x="{x}" y="{y}" width="{w}" height="24" fill="{col}"/>',
                        f'<text x="{x + w / 2}" y="{y + 17}" text-anchor="middle" font-weight="bold">{count}</text>',
                    ]
                )
                x += w
    body.append('<g font-size="12">')
    for idx, (label, col) in enumerate(
        zip(
            (
                "Pool missing",
                "Top5 missing",
                "Top5 budget impossible",
                "Recoverable by hindsight",
                "Actual complete",
            ),
            colors,
            strict=True,
        )
    ):
        x = 25 + (idx % 3) * 290
        y = 325 + (idx // 3) * 25
        body.extend(
            [
                f'<rect x="{x}" y="{y - 12}" width="16" height="12" fill="{col}"/>',
                f'<text x="{x + 21}" y="{y - 2}">{label}</text>',
            ]
        )
    body.append("</g></g></svg>")
    path.write_text("\n".join(body) + "\n")


def run(args):
    metadata = load_metadata(args.metadata)
    qrels = load_qrels(args.qrels, metadata)
    first = pinned(args.first, RECEIPT_SHA)
    replay = pinned(args.replay, RECEIPT_SHA)
    if first != replay:
        raise ValueError("Repeated actual receipt differs")
    rows = extract(json.loads(first), qrels, metadata)
    replay_rows = extract(json.loads(replay), qrels, metadata)
    if rows != replay_rows:
        raise ValueError("Repeated derived analysis differs")
    breakdown, budgets, pairs = summaries(rows)
    args.out.mkdir(parents=True, exist_ok=True)
    payload = {
        "receipt_sha": RECEIPT_SHA,
        "qrels_sha": QRELS_SHA,
        "metadata_sha": META_SHA,
        "matching_query_rows": len(rows),
        "identical_receipt_bytes": True,
        "derived_rows_match": True,
        "rank_or_model_calls_new": 0,
        "rows": rows,
        "summary": breakdown,
        "budget_curve": budgets,
        "condition_pairs": pairs,
    }
    (args.out / "observed.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    )
    csv_out(args.out / "summary.csv", breakdown)
    csv_out(args.out / "budget-curve.csv", budgets)
    csv_out(args.out / "condition-pairs.csv", pairs)
    csv_out(
        args.out / "per-query.csv",
        [
            {
                "method": r["method"],
                "condition": r["condition"],
                "family": r["family"],
                "wording": r["wording"],
                "classification": r["classification"],
                "recoverable_rank_dependency": r["recoverable_rank_dependency"],
                "budget_dependency": r["budget_dependency"],
                "required_groups": r["required_groups"],
                "pool_available": sum(r["pool_groups"]),
                "top5_groups": sum(r["top5_groups"]),
                "actual_groups": sum(r["actual_groups"]),
                "oracle_groups": r["oracle"]["group_count"],
                "actual_complete": all(r["actual_groups"]),
                "oracle_complete": r["oracle"]["complete"],
                "actual_ranks": ";".join(map(str, r["actual_pack_ranks"])),
                "oracle_ranks": ";".join(map(str, r["oracle"]["ranks"])),
                "actual_chars": r["actual_chars"],
                "oracle_chars": r["oracle"]["unicode_chars"],
            }
            for r in rows
        ],
    )
    svg_chart(args.out / "decomposition.svg", breakdown)
    print(
        json.dumps(
            {
                "matching_query_rows": len(rows),
                "breakdown": breakdown,
                "condition_pairs": pairs,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("metadata", "qrels", "first", "replay", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    run(parser.parse_args())
