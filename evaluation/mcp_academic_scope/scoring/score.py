"""Frozen P1 evaluation: semantic-group evidence coverage, not answer accuracy."""
import argparse
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

QRELS_SHA = "cac0afe53d51fe2cc8a13ff8afcbedfb2d16c5594668e32d64001be9ab51ee6b"
META_SHA = "e94bce4aecc00c309fec6e881fb58b1000c493d20d16c65ca530e4c4d9f63906"
QUESTIONS_SHA = "2c189d4338fc6650ec9ba8d57694abd062c08c8fb7ffaafdd7cf1e54ff8aa617"
TOP_K = 5
PACK_K = 3
CHAR_LIMIT = 2400
EXACT_DOI = {
    "P03": "10.3390/electronics13020313",
    "P04": "10.3390/electronics13020313",
    "P07": "10.3390/math10101675",
    "P08": "10.3390/electronics13020313",
    "P10": "10.3390/electronics13020313",
    "P11": "10.1109/msmc.2024.3377181",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def jsonlines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def covers(group, ids):
    """Alternatives OR; IDs within each alternative AND."""
    return any(set(alt) <= ids for alt in group["alternatives"])


def costs(ids, lengths):
    return len(ids), sum(lengths[i] for i in ids)


def oracle(groups, universe, lengths):
    """Exact union enumeration; reuse one ID across multiple necessary groups."""
    options = [[frozenset(alt) for alt in g["alternatives"] if set(alt) <= universe]
               for g in groups]
    reachable = [i for i, opts in enumerate(options) if opts]
    if not groups:
        return None
    unions = {frozenset().union(*combo) for combo in itertools.product(
        *(options[i] for i in reachable)
    )}
    minimum = min(unions, key=lambda s: (*costs(s, lengths), sorted(s)))
    feasible_pack = [s for s in unions
                     if costs(s, lengths)[0] <= PACK_K and costs(s, lengths)[1] <= CHAR_LIMIT]
    best = min(feasible_pack, key=lambda s: (*costs(s, lengths), sorted(s))) if feasible_pack else None
    return {
        "group_count": len(groups),
        "coverable_group_count": len(reachable),
        "all_groups_available": len(reachable) == len(groups),
        "minimum_ids_for_coverable_groups": len(minimum),
        "chars_at_minimum_ids": costs(minimum, lengths)[1],
        "top5_can_cover_all_available_groups": len(minimum) <= TOP_K,
        "pack_can_cover_all_available_groups": best is not None,
        "minimum_pack_ids": sorted(best) if best is not None else None,
        "minimum_pack_unicode_chars": costs(best, lengths)[1] if best is not None else None,
        "all_groups_coverable_in_top5": len(reachable) == len(groups) and len(minimum) <= TOP_K,
        "all_groups_coverable_in_pack": len(reachable) == len(groups) and best is not None,
    }


def unpack_wire(row, metadata):
    results = row["search_results"]
    top = [r["excerpt_id"] for r in results]
    pack = row["packed_excerpt_ids"]
    if len(top) != len(set(top)) or len(pack) != len(set(pack)):
        raise ValueError("Duplicate alias in wire")
    if len(top) > TOP_K or len(pack) > PACK_K or not set(pack) <= set(top):
        raise ValueError("Top/pack cardinality or subset invalid")
    if not set(top) <= metadata.keys():
        raise ValueError("Unknown alias in wire")
    opaque = {}
    for r in results:
        m = metadata[r["excerpt_id"]]
        if (r["edition"], r["physical_page"], r["excerpt_sha256"], r["unicode_chars"]) != (
            m["edition"], m["page"], m["sha256"], m["length"]
        ):
            raise ValueError("Wire source/hash/length mismatch")
        opaque[r["excerpt_id"]] = r["evidence_id"]
    if len(set(opaque.values())) != len(opaque):
        raise ValueError("Duplicate opaque source ID")
    if [opaque[p] for p in pack] != row["packed_evidence_ids"]:
        raise ValueError("Opaque packed ID mismatch")
    chars = sum(metadata[i]["length"] for i in pack)
    if chars != row["packed_unicode_chars"] or chars > CHAR_LIMIT:
        raise ValueError("Packed char budget mismatch")
    # A result is verified only if the fetched record passes integrity checks.
    fetched = {r["excerpt_id"]: r for r in row.get("fetch_results", [])
               if r.get("status") == "verified"}
    for alias in pack:
        if alias not in fetched:
            raise ValueError("Packed item not verified")
        r, m = fetched[alias], metadata[alias]
        if (r["evidence_id"], r["edition"], r["physical_page"], r["excerpt_sha256"],
            r["unicode_chars"]) != (opaque[alias], m["edition"], m["page"], m["sha256"], m["length"]):
            raise ValueError("Fetch integrity mismatch")
    return top, pack


def score_row(row, q, metadata):
    top, pack = unpack_wire(row, metadata)
    groups = q["evidence_groups"]
    top_ids, pack_ids = set(top), set(pack)
    lengths = {key: val["length"] for key, val in metadata.items()}
    universe = set(metadata)
    group_results = []
    for g in groups:
        supported = covers(g, universe)
        t, p = covers(g, top_ids), covers(g, pack_ids)
        reason = ("pool_gap" if not supported else
                  "top5_miss" if not t else
                  "packing_miss" if not p else "packed")
        group_results.append({"name": g["name"], "pool_available": supported,
                              "top5_covered": t, "pack_covered": p,
                              "attribution": reason})
    row_ok = row["status"] in {"ok", "empty"}
    if row["status"] == "empty" and (top or pack):
        raise ValueError("Nonempty output declared empty")
    global_oracle = oracle(groups, universe, lengths)
    top_oracle = oracle(groups, top_ids, lengths)
    available = [g for g in group_results if g["pool_available"]]
    exact = EXACT_DOI.get(q["id"])
    leakage = [alias for alias in top
               if exact and metadata[alias]["doi"].casefold() != exact]
    out = {
        "method": row["method"], "question_id": q["id"], "wire_status": row["status"],
        "source_status": q["source_status"], "pool_status": q["pool_status"],
        "top5": top, "pack": pack, "pack_unicode_chars": row["packed_unicode_chars"],
        "groups": group_results, "required_groups": len(groups),
        "pool_available_groups": len(available),
        "top5_covered_groups": sum(g["top5_covered"] for g in group_results),
        "pack_covered_groups": sum(g["pack_covered"] for g in group_results),
        "all_required_top5": bool(groups) and row_ok and all(g["top5_covered"] for g in group_results),
        "all_required_pack": bool(groups) and row_ok and all(g["pack_covered"] for g in group_results),
        "all_pool_available_top5": bool(available) and row_ok and all(g["top5_covered"] for g in available),
        "all_pool_available_pack": bool(available) and row_ok and all(g["pack_covered"] for g in available),
        "pool_oracle": global_oracle,
        "top5_oracle": top_oracle,
        "packing_ceiling_from_top5": bool(groups) and top_oracle["all_groups_coverable_in_pack"]
             if top_oracle else False,
        "exact_source_doi": exact,
        "outside_exact_source_aliases": leakage,
    }
    if not groups:
        out["control_nonempty_top5"] = bool(top)
        out["control_nonempty_pack"] = bool(pack)
        out["control_interpretation"] = (
            "explicit unavailable DOI should yield empty search and pack"
            if q["id"] == "P11" else "returned candidates do not prove an answer or a model hallucination"
        )
    return out


def summarize(rows):
    by_method = {}
    for method in sorted({r["method"] for r in rows}):
        part = [r for r in rows if r["method"] == method]
        answerable = [r for r in part if r["source_status"] == "complete"]
        complete = [r for r in answerable if r["pool_status"] == "complete"]
        partial = [r for r in answerable if r["pool_status"] == "partial"]
        control = [r for r in part if r["source_status"] != "complete"]
        pack_oracle = [r for r in complete if r["pool_oracle"]["all_groups_coverable_in_pack"]]
        top_oracle = [r for r in complete if r["pool_oracle"]["all_groups_coverable_in_top5"]]

        def tally(subset, key):
            return {"passed": sum(bool(x[key]) for x in subset), "denominator": len(subset)}

        by_method[method] = {
            "source_answerable_complete_top5": tally(answerable, "all_required_top5"),
            "source_answerable_complete_pack": tally(answerable, "all_required_pack"),
            "pool_complete_top5": tally(complete, "all_required_top5"),
            "pool_complete_pack": tally(complete, "all_required_pack"),
            "pool_complete_global_top5_oracle_feasible_top5": tally(top_oracle, "all_required_top5"),
            "pool_complete_global_pack_oracle_feasible_pack": tally(pack_oracle, "all_required_pack"),
            "partial_pool_all_available_top5": tally(partial, "all_pool_available_top5"),
            "partial_pool_all_available_pack": tally(partial, "all_pool_available_pack"),
            "partial_group_recall": {
                "denominator_available_groups": sum(x["pool_available_groups"] for x in partial),
                "top5": sum(x["top5_covered_groups"] for x in partial),
                "pack": sum(x["pack_covered_groups"] for x in partial),
            },
            "all_source_group_coverage": {
                "denominator_required_groups": sum(x["required_groups"] for x in answerable),
                "denominator_available_groups": sum(x["pool_available_groups"] for x in answerable),
                "top5": sum(x["top5_covered_groups"] for x in answerable),
                "pack": sum(x["pack_covered_groups"] for x in answerable),
                "attribution": dict(Counter(g["attribution"] for x in answerable for g in x["groups"])),
            },
            "controls": [{"question": x["question_id"], "nonempty_search": bool(x["top5"]),
                          "nonempty_pack": bool(x["pack"])} for x in control],
            "explicit_out_of_scope_doi_empty": all(
                not x["top5"] and not x["pack"] and x["wire_status"] in {"ok", "empty"}
                for x in control if x["question_id"] == "P11"
            ),
            "explicit_doi_misrouting_rows": [x["question_id"] for x in part if x["outside_exact_source_aliases"]],
            "wire_non_ok": [x["question_id"] for x in part if x["wire_status"] not in {"ok", "empty"}],
        }
    return by_method


def selftest():
    def g(*alternatives):
        return {"alternatives": alternatives}
    lens = {"a": 1000, "b": 1000, "c": 1000, "d": 400}
    assert covers(g(["a", "b"], ["c"]), {"c"})
    assert not covers(g(["a", "b"]), {"a"})
    # Four groups all satisfied using shared evidence in just two items.
    groups = [g(["a"]), g(["a", "b"]), g(["b"]), g(["a"], ["c"])]
    o = oracle(groups, set(lens), lens)
    assert o["all_groups_coverable_in_pack"] and o["minimum_ids_for_coverable_groups"] == 2
    # Three unique items exceed 2400 chars; alternative d makes three feasible.
    o = oracle([g(["a"]), g(["b"]), g(["c"], ["d"])], set(lens), lens)
    assert o["all_groups_coverable_in_pack"] and o["minimum_pack_unicode_chars"] == 2400
    o = oracle([g(["a"]), g(["b"]), g(["c"])], set(lens), lens)
    assert o["all_groups_coverable_in_top5"] and not o["all_groups_coverable_in_pack"]
    o = oracle([g(["a"]), g()], set(lens), lens)
    assert o["coverable_group_count"] == 1 and not o["all_groups_available"]
    assert o["pack_can_cover_all_available_groups"] and not o["all_groups_coverable_in_pack"]
    assert not covers(g(), set(lens))
    assert oracle([], set(lens), lens) is None
    # Exercise complete wire shape, one retrieval miss and one packing miss.
    meta = {key: {"length": value, "edition": "ed", "page": 1,
                  "sha256": key + "-hash", "doi": "10.5555/mock"} for key, value in lens.items()}
    def wire_item(alias):
        return {"excerpt_id": alias, "evidence_id": alias + "-opaque", "edition": "ed",
                "physical_page": 1, "excerpt_sha256": alias + "-hash",
                "unicode_chars": lens[alias], "status": "verified"}
    row = {"method": "invented", "search_results": [wire_item("a"), wire_item("b")],
           "fetch_results": [wire_item("a")], "packed_excerpt_ids": ["a"],
           "packed_evidence_ids": ["a-opaque"], "packed_unicode_chars": 1000, "status": "ok"}
    q = {"id": "SYN", "source_status": "complete", "pool_status": "partial",
         "evidence_groups": [{"name": name, **group} for name, group in [
             ("packed", g(["a"])), ("packing", g(["b"])),
             ("retrieval", g(["c"])), ("pool", g())]]}
    out = score_row(row, q, meta)
    assert [x["attribution"] for x in out["groups"]] == ["packed", "packing_miss", "top5_miss", "pool_gap"]
    try:
        unpack_wire({**row, "packed_unicode_chars": 999}, meta)
    except ValueError:
        pass
    else:
        raise AssertionError("Expected invalid char-budget receipt refusal")
    print("synthetic semantic group, wire attribution and oracle selftest passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--qrels", type=Path)
    parser.add_argument("--metadata", type=Path)
    parser.add_argument("--questions", type=Path)
    parser.add_argument("--wire", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.selftest:
        selftest()
        return
    if any(x is None for x in (args.qrels, args.metadata, args.questions, args.wire, args.output)):
        parser.error("all five paths required")
    for path, expected in ((args.qrels, QRELS_SHA), (args.metadata, META_SHA),
                           (args.questions, QUESTIONS_SHA)):
        if sha(path) != expected:
            raise ValueError("Frozen input digest mismatch")
    qs = {q["id"]: q for q in json.load(args.qrels.open())["questions"]}
    prompts = {q["id"]: q["question"] for q in jsonlines(args.questions)}
    metadata = {}
    for m in jsonlines(args.metadata):
        if m["id"] in metadata:
            raise ValueError("Duplicate frozen alias")
        metadata[m["id"]] = {**m, "length": m["end_char"] - m["start_char"]}
    if len(metadata) != 315 or len(qs) != 12 or qs.keys() != prompts.keys():
        raise ValueError("Unexpected frozen scope")
    wire = json.load(args.wire.open())
    if wire.get("generation_calls") != 0 or wire.get("question_set_sha256") != QUESTIONS_SHA:
        raise ValueError("Wire generation or question digest mismatch")
    scored = []
    seen = set()
    for row in wire["rows"]:
        key = row["method"], row["question_id"]
        if key in seen or row["question_id"] not in qs:
            raise ValueError("Duplicate or unknown evaluation row")
        seen.add(key)
        if row["question_sha256"] != hashlib.sha256(prompts[row["question_id"]].encode()).hexdigest():
            raise ValueError("Wire prompt hash mismatch")
        scored.append(score_row(row, qs[row["question_id"]], metadata))
    methods = set(wire["methods"])
    if seen != set(itertools.product(methods, qs)):
        raise ValueError("Incomplete strategy x question grid")
    result = {
        "scope": "small frozen retrieval/evidence-packing diagnostic only; not answer accuracy or human/expert review",
        "qrels_sha256": QRELS_SHA, "metadata_sha256": META_SHA, "questions_sha256": QUESTIONS_SHA,
        "wire_sha256": sha(args.wire), "top5": TOP_K, "pack_max_passages": PACK_K,
        "pack_max_unicode_chars": CHAR_LIMIT,
        "method_summaries": summarize(scored), "rows": scored,
    }
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    print(json.dumps(result["method_summaries"], indent=2))


if __name__ == "__main__":
    main()
