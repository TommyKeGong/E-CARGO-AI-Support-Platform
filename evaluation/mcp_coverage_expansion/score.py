"""CE1 standard-library score of frozen independent judgments and exact wire metadata."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
BANK_SHA = "1467da3065ce76854cc5e5b526a3db7d67d21633a1013dd25f32cd3e0075009f"
AUTHOR_SHA = "7e7849aa1ecac17e038a172a14745114acb405a79d29817ac4bf80df4ebb21ba"
CROSSWALK_SHA = "3080d3c7b8be2905251ef172806d56e5cf17132a158d7f9fe4977e7218d0aaf8"
QUERY_SHA = "f1ba6a26a7e2ecd8a06d3644d3a2f5859de2aea83e54661e61cacc1e57d89d2f"


def check(value, message):
    if not value:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(path, digest):
    raw = path.read_bytes()
    check(sha(raw) == digest, "Frozen scoring input hash mismatch")
    return raw


def minimal(sets):
    result = []
    for s in sorted(set(map(frozenset, sets)), key=lambda t: (len(t), sorted(t))):
        if s and not any(o <= s for o in result):
            result.append(s)
    return result


def hit(alternatives, evidence):
    return any(s <= evidence for s in alternatives)


def covered(groups, evidence):
    return sum(hit(options, evidence) for options in groups)


def oracle(groups, eligible, sizes, cap, chars=None):
    # Enumerate only the nominated OR-of-AND sets; no all-corpus query/ranking.
    # With at most three groups this is finite and bounded. A valid alternative
    # for each covered group is a witness, not a new retrieval method.
    current = {frozenset()}
    for options in groups:
        nxt = set(current)  # skipping a group allows a partial optimum
        for base, add in itertools.product(current, options):
            chosen = base | add
            if (chosen <= eligible and len(chosen) <= cap and
                (chars is None or sum(sizes[k] for k in chosen) <= chars)):
                nxt.add(chosen)
        check(len(nxt) < 100_000, "Excessive frozen-label oracle combinations")
        current = nxt
    max_hits = max(covered(groups, e) for e in current)
    witnesses = [e for e in current if covered(groups, e) == max_hits]
    best = min(witnesses, key=lambda e: (len(e), sum(sizes[k] for k in e), sorted(e)))
    return {
        "groups": max_hits, "complete": max_hits == len(groups),
        "minimum_witness_items_for_max_groups": len(best),
        "witness_chars": sum(sizes[k] for k in best),
        "witness": sorted(best),
    }


def geometry(interval, metadata):
    source = interval["pdf_sha256"]
    pg = interval["physical_page"]
    r = interval["new_profile"]
    lo, hi = r["start"], r["end"]
    candidates = []
    for row in metadata.values():
        if row["edition"] != source or row["page"] != pg:
            continue
        match = row["locator"].split(":")[1].split("-")
        start, end = map(int, match)
        if start < hi and end > lo:
            candidates.append((start, end, row["evidence_id"]))
    # All entries in the admitted union are non-overlapping positions. Any gap
    # (including whitespace) means the strict nominated interval is uncovered.
    cursor = lo
    chosen = []
    for start, end, key in sorted(candidates):
        if start > cursor:
            return []
        if end > cursor:
            chosen.append(key)
            cursor = end
        if cursor >= hi:
            return [frozenset(chosen)]
    return []


def input_labels(author, crosswalk, metadata):
    result = {}
    controls = {}
    check(crosswalk["original_author_label_file_sha256"] == AUTHOR_SHA
          and crosswalk["query_file_sha256"] == QUERY_SHA
          and crosswalk["mapped_count"] == crosswalk["interval_count"] == 23
          and crosswalk["unmapped_count"] == 0, "Crosswalk provenance mismatch")
    records = crosswalk["records"]
    for q in author:
        key = q["id"]
        required = q["required_claim_groups"]
        if required:
            groups = []
            for i, g in enumerate(required):
                items = [
                    x for x in records if x["id"] == key and x["kind"] == "support"
                    and x["claim_group_index"] == i
                ]
                check(len(items) == len(g["supporting_intervals"]) == 1
                      and items[0]["status"] == "mapped", "Unexpected source interval")
                groups.append(geometry(items[0], metadata))
            result[key] = groups
        else:
            items = [x for x in records if x["id"] == key and x["kind"] != "support"]
            check(len(items) == 1 and items[0]["status"] == "mapped", "Missing control scope")
            controls[key] = {"direct": [], "scope": geometry(items[0], metadata)}
    return result, controls


def review(path, digest, name, bank, author, ids_by_alias):
    value = json.loads(pin(path, digest))
    check(value["reviewer"] == name and
          value["packet_sha256"] == bank["private_packet_sha256"] and
          value["task_sha256"] == bank["reviewer_task_sha256"],
          "Review provenance mismatch")
    counts = {"reviewed_passage_count": value["reviewed_passage_count"],
              "all_sources_reviewed": value["all_sources_reviewed"],
              "coverage_note": value["coverage_note"]}
    check(counts["reviewed_passage_count"] == 442 and
          counts["all_sources_reviewed"] is True,
          "Incomplete semantic review: do not interpret as full-bank coverage")
    qrows = {q["id"]: q for q in value["questions"]}
    check(len(value["questions"]) == len(qrows) == 12 and
          set(qrows) == {q["id"] for q in author}, "Review question coverage mismatch")
    def convert(options):
        check(isinstance(options, list) and len(options) <= 100, "Invalid alternatives")
        for opt in options:
            check(isinstance(opt, list) and 1 <= len(opt) <= 12
                  and len(set(opt)) == len(opt) and set(opt) <= set(ids_by_alias),
                  "Invalid supporting set")
        return minimal(frozenset(ids_by_alias[x] for x in opt) for opt in options)
    labels, controls = {}, {}
    for q in author:
        key = q["id"]
        rr = qrows[key]
        required = q["required_claim_groups"]
        rg = {g["id"]: g for g in rr["groups"]}
        check(len(rr["groups"]) == len(rg) == len(required) and
              set(rg) == {f"G{i+1}" for i in range(len(required))}, "Review group mismatch")
        if required:
            check(rr["control"] is None, "Positive marked as scope control")
            labels[key] = [convert(rg[f"G{i+1}"]["alternatives"]) for i in range(len(required))]
        else:
            con = rr["control"]
            controls[key] = {"direct": convert(con["direct_measurement_alternatives"]),
                             "scope": convert(con["scope_alternatives"])}
    return labels, controls, counts


def both(a, b):
    return minimal(x | y for x, y in itertools.product(a, b))


def wire(file, expected_order, metadata, queries, a_ids, b_ids, a_sha, b_sha):
    data = json.loads(file.read_bytes())
    check(data["order"] == expected_order and set(data["arms"]) == {"A", "B"},
          "Unexpected arm order/coverage")
    rows_by_arm = {}
    for arm, eligible in (("A", a_ids), ("B", b_ids)):
        run = data["arms"][arm]
        check(run["arm"] == arm and run["method"] == "bm25" and
              run["eligible_count"] == len(eligible) and
              run["eligible_ids_sha256"] ==
                  sha(json.dumps(sorted(eligible), separators=(",", ":")).encode()) and
              run["pins"]["frozen_review_a_sha_opaque"] == a_sha and
              run["pins"]["frozen_review_b_sha_opaque"] == b_sha and
              run["pins"]["bank_metadata_sha"] == BANK_SHA and
              run["pins"]["query_sha"] == QUERY_SHA and
              run["observed"]["new_fixture_cluster_and_service_closed"] is True
              and run["qrels_read"] is False and run["model_calls"] == 0,
              "Unexpected run provenance")
        indexed = {r["id"]: r for r in run["rows"]}
        check(len(run["rows"]) == len(indexed) == len(queries) == 12 and
              set(indexed) == set(queries), "Missing/duplicate actual results")
        for key, row in indexed.items():
            ids = row["top5"]
            check(row["query_sha256"] == sha(queries[key].encode()) and
                  row["search_calls"] == 1 and
                  len(ids) == len(set(ids)) == row["fetch_calls"] <= 5 and
                  set(ids) <= eligible and row["status"] == ("ok" if ids else "empty"),
                  "Incorrect wire call budget/scope")
            expected = [{"id": i, "edition": metadata[i]["edition"],
                         "page": metadata[i]["page"],
                         "text_sha256": metadata[i]["text_sha256"],
                         "unicode_chars": metadata[i]["unicode_chars"]} for i in ids]
            check(row["fetch_verification"] == expected, "Exact fetch verification mismatch")
            pack = []
            n = 0
            for i in ids:
                size = metadata[i]["unicode_chars"]
                if len(pack) < 3 and n + size <= 2400:
                    pack.append(i)
                    n += size
            check(row["packed"] == pack and row["packed_chars"] == n, "Packing mismatch")
        check(run["observed"]["search_calls"] == 12 and
              run["observed"]["fetch_calls"] == sum(r["fetch_calls"] for r in indexed.values()),
              "Actual counts mismatch")
        rows_by_arm[arm] = indexed
    return rows_by_arm


def metrics(labels, controls, rows_by_arm, a_ids, b_ids, metadata, author):
    sizes = {k: v["unicode_chars"] for k, v in metadata.items()}
    views = {}
    controls_out = []
    detail = []
    for arm, pool in (("A", a_ids), ("B", b_ids)):
        rows = []
        for q in author:
            key = q["id"]
            found = rows_by_arm[arm][key]
            ranked, packed = set(found["top5"]), set(found["packed"])
            if key in labels:
                groups = labels[key]
                m = len(groups)
                values = {
                    "pool": covered(groups, pool),
                    "top5": covered(groups, ranked),
                    "pack": covered(groups, packed),
                }
                check(m >= values["pool"] >= values["top5"] >= values["pack"],
                      "Nested support mismatch")
                or5 = oracle(groups, pool, sizes, 5)
                or3 = oracle(groups, pool, sizes, 3, 2400)
                row = {
                    "arm": arm, "id": key,
                    "stratum": "target_papers" if int(key[-2:]) <= 6 else "other_papers",
                    "required_groups": m, "groups": values,
                    "complete": {k: v == m for k, v in values.items()},
                    "hindsight_top5": or5, "hindsight_pack": or3,
                    "group_waterfall": [m-values["pool"], values["pool"]-values["top5"],
                                        values["top5"]-values["pack"], values["pack"]],
                }
                rows.append(row)
                detail.append(row)
            else:
                c = controls[key]
                controls_out.append({
                    "arm": arm, "id": key, "results": len(found["top5"]),
                    "packed": len(found["packed"]),
                    "direct_support": {n: hit(c["direct"], s) for n, s in
                                       (("pool",pool),("top5",ranked),("pack",packed))},
                    "scope_support": {n: hit(c["scope"], s) for n, s in
                                      (("pool",pool),("top5",ranked),("pack",packed))},
                })
        views[arm] = {}
        for name in ("all", "target_papers", "other_papers"):
            chosen = [r for r in rows if name == "all" or r["stratum"] == name]
            views[arm][name] = {
                "questions": len(chosen), "required_groups": sum(r["required_groups"] for r in chosen),
                "group_support": {k: sum(r["groups"][k] for r in chosen) for k in ("pool","top5","pack")},
                "complete_questions": {k: sum(r["complete"][k] for r in chosen) for k in ("pool","top5","pack")},
                "hindsight_complete_top5": sum(r["hindsight_top5"]["complete"] for r in chosen),
                "hindsight_complete_pack": sum(r["hindsight_pack"]["complete"] for r in chosen),
                "group_waterfall": [sum(r["group_waterfall"][i] for r in chosen) for i in range(4)],
            }
    by = {(r["arm"], r["id"]): r for r in detail}
    paired = {}
    for k in ("pool","top5","pack"):
        pairs = []
        for q in labels:
            x,y = (by[(arm,q)]["complete"][k] for arm in ("A","B"))
            pairs.append({"id":q,"A":x,"B":y,
                          "result":"improved" if y>x else "regressed" if y<x else "tie"})
        paired[k] = {"counts": dict(Counter(r["result"] for r in pairs)), "pairs": pairs}
    return {"summary": views, "paired_complete": paired, "detail": detail,
            "controls": controls_out}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("review-a", "review-b", "wire-ab", "wire-ba", "out"):
        p.add_argument("--"+name, type=Path, required=True)
    for name in ("review-a-sha", "review-b-sha"):
        p.add_argument("--"+name, required=True)
    args = p.parse_args()
    bank = json.loads(pin(HERE/"bank-metadata.json", BANK_SHA))
    metadata = {r["evidence_id"]:r for r in bank["rows"]}
    aliases = {r["alias"]:r["evidence_id"] for r in bank["rows"]}
    check(len(metadata)==len(aliases)==442, "Malformed corpus map")
    a = {i for i,r in metadata.items() if r["in_A"]}
    b = set(metadata)
    check(len(a)==384 and len(b)==442 and a <= b, "Wrong coverage arms")
    author = json.loads(pin(HERE/"author-labels.json", AUTHOR_SHA))["labels"]
    cross = json.loads(pin(HERE/"author-coordinate-crosswalk.json", CROSSWALK_SHA))
    queries = {r["id"]:r["question"] for r in map(json.loads,
                                               pin(HERE/"queries.jsonl",QUERY_SHA).splitlines())}
    strict, strict_controls = input_labels(author, cross, metadata)
    ra, ca, coverage_a = review(args.review_a,args.review_a_sha,"A",bank,author,aliases)
    rb, cb, coverage_b = review(args.review_b,args.review_b_sha,"B",bank,author,aliases)
    w1 = wire(args.wire_ab,"AB",metadata,queries,a,b,args.review_a_sha,args.review_b_sha)
    w2 = wire(args.wire_ba,"BA",metadata,queries,a,b,args.review_a_sha,args.review_b_sha)
    check(w1 == w2, "Independent AB/BA retrieval rows differ")
    joint = {key:[both(x,y) for x,y in zip(ra[key],rb[key],strict=True)] for key in ra}
    joint_controls = {key:{k:both(ca[key][k],cb[key][k]) for k in ("direct","scope")} for key in ca}
    output = {"scope":"fixed evidence coverage, no generated answers or human gold",
              "bank_sha256":BANK_SHA,"author_sha256":AUTHOR_SHA,
              "review_a_sha256":args.review_a_sha,"review_b_sha256":args.review_b_sha,
              "AB_wire_sha256":sha(args.wire_ab.read_bytes()),
              "BA_wire_sha256":sha(args.wire_ba.read_bytes()),
              "review_coverage":{"A":coverage_a,"B":coverage_b},
              "rank_rows_exactly_equal":True,
              "independent_families":12,"positive_families":10,"controls":2,
              "actual_search_calls":sum(r["search_calls"] for s in w1.values() for r in s.values())*2,
              "actual_fetch_calls":sum(r["fetch_calls"] for s in w1.values() for r in s.values())*2,
              "results":{
                  n:metrics(l,c,w1,a,b,metadata,author)
                  for n,l,c in (("strict_geometry",strict,strict_controls),
                                ("semantic_reader_A",ra,ca),
                                ("semantic_reader_B",rb,cb),
                                ("semantic_both",joint,joint_controls))}}
    with args.out.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(output,f,ensure_ascii=True,indent=2,sort_keys=True)
        f.write("\n")
    for n,r in output["results"].items():
        print(n,{arm:v["all"]["complete_questions"] for arm,v in r["summary"].items()})


if __name__ == "__main__":
    main()
