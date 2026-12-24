"""Offline stage 2: only metadata and independently frozen qrels, never text/DB."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from hashlib import sha256
from fractions import Fraction
from statistics import mean, median

MODES = ("single_original", "whole_repeat", "holistic", "decomposed")
LIMITS = {"3/2400": (3,2400), "5/4000": (5,4000)}
METADATA_SHA = "757e7ff5158016ed678fe01f21f51c40359ca534f14d69bb22af11b059dbd6c8"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def check_rows(receipt, qids, corpus):
    items = receipt["approved_metadata"]
    assert len(items) == len(corpus) == 265
    assert {a["id"] for a in items.values()} == set(corpus)
    for m in items.values():
        raw = corpus[m["id"]]
        assert (m["source"],m["edition"],m["sha256"],m["page"],m["chars"],m["doi"]) == (
            raw["paper"],raw["edition"],raw["sha256"],raw["page"],
            raw["end_char"]-raw["start_char"],raw["doi"])
        assert m["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
        assert m["url"] == raw["publisher"] + f"/pdf#page={m['page']}"
    assert receipt["private_cluster_stopped"] and receipt["revocation_and_restore_verified"]
    assert receipt["generation_calls"] == receipt["provider_calls"] == receipt["external_ai_hosts"] == 0
    assert receipt["rights_check_calls"] == 4
    rows = receipt["rows"]
    assert len(rows) == len(qids)*len(MODES)
    assert {(r["id"],r["method"]) for r in rows} == {(q,m) for q in qids for m in MODES}
    assert receipt["method_calls"] == sum(len(r["searches"])+len(r["fetched"]) for r in rows)
    for r in rows:
        ranks = r["searches"]
        assert len(ranks) == len(r["search_ms"]) == (1 if r["method"] == "single_original" else 2)
        assert all(len(x) == len(set(x)) <= 5 and set(x) <= items.keys() for x in ranks)
        if r["method"] == "whole_repeat":
            assert ranks[0] == ranks[1]
        union = list(dict.fromkeys(i for rank in ranks for i in rank))
        def key(x):
            at = [a.index(x)+1 for a in ranks if x in a]
            return (-sum(Fraction(1,60+i) for i in at), min(at), union.index(x), x)
        assert r["fused"] == sorted(union,key=key)
        assert r["fetched"] == r["fused"][:5]
        assert len(r["fetched"]) == len(r["fetch_ms"])
        assert r["fetched_chars"] == sum(items[i]["chars"] for i in r["fetched"])
        assert r["listing_verified"] and r["exact_fresh_fetch_verified"]
        for label,(n,budget) in LIMITS.items():
            found, used = [], 0
            for x in r["fetched"]:
                size = items[x]["chars"]
                if len(found)<n and used+size<=budget:
                    found.append(x)
                    used += size
            assert r["packs"][label] == {"ids":found,"chars":used}
    single = {r["id"]:r for r in rows if r["method"] == "single_original"}
    for r in rows:
        if r["method"] == "whole_repeat":
            assert r["searches"] == single[r["id"]]["searches"] * 2
            assert all(r[k] == single[r["id"]][k] for k in ("fetched","fused","packs"))
    return rows, items


def metrics(rows):
    yes = [r for r in rows if r["answerable"]]
    no = [r for r in rows if not r["answerable"]]
    out = {"answerable":len(yes), "controls":len(no),
           "search_calls":sum(r["search_calls"] for r in rows),
           "fetch_calls":sum(r["fetch_calls"] for r in rows),
           "fetch_chars_total":sum(r["fetch_chars"] for r in rows),
           "duplicate_search_hits":sum(r["duplicate_search_hits"] for r in rows),
           "unique_source_candidates_mean":mean(r["candidate_source_count"] for r in rows),
           "mean_wall_ms":round(mean(r["wall_ms"] for r in rows),3),
           "median_wall_ms":round(median(r["wall_ms"] for r in rows),3),
           "mean_search_ms":round(mean(t for r in rows for t in r["search_ms"]),3),
           "mean_fetch_ms":round(mean([t for r in rows for t in r["fetch_ms"]] or [0]),3),
           "empty_control_count":sum(r["fetch_calls"] == 0 for r in no)}
    for name in ("fetched", *LIMITS):
        g = [r["scores"][name] for r in yes]
        out[name] = {k:sum(x[k] for x in g) for k in
                     ("complete","groups_found","groups_n","source_found","sources_n","hit")}
        denom = out[name]["groups_n"]
        out[name]["group_recall"] = out[name]["groups_found"]/denom if denom else None
        denom = out[name]["sources_n"]
        out[name]["source_recall"] = out[name]["source_found"]/denom if denom else None
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for s in ("receipt", "questions", "strategies", "qrels", "metadata", "out"):
        p.add_argument("--"+s,type=Path,required=True)
    p.add_argument("--replay", type=Path, required=True)
    a = p.parse_args()
    receipt = json.loads(a.receipt.read_text())
    assert receipt["question_sha256"] == digest(a.questions)
    assert receipt["strategy_sha256"] == digest(a.strategies)
    assert receipt["runner_sha256"] == digest(Path(__file__).with_name("run.py"))
    assert receipt["protocol_sha256"] == digest(Path(__file__).with_name("README.md"))
    assert digest(a.metadata) == METADATA_SHA
    corpus = {r["id"]:r for r in jsonl(a.metadata)}
    qs = jsonl(a.questions)
    qids = {q["id"] for q in qs}
    rows,items = check_rows(receipt,qids,corpus)
    replay = json.loads(a.replay.read_text())
    assert {k:v for k,v in receipt.items() if k != "rows"} == {k:v for k,v in replay.items() if k != "rows"}
    replay_rows, replay_items = check_rows(replay,qids,corpus)
    def signature(row):
        return {k:v for k,v in row.items() if k not in ("wall_ms", "search_ms", "fetch_ms")}
    assert [signature(r) for r in rows] == [signature(r) for r in replay_rows]
    # Only stage 2 reads relevance judgments, after confirming both full retrieval receipts.
    labels = jsonl(a.qrels)
    qrels = {q["id"]:q for q in labels}
    assert qids == qrels.keys() and len(labels)==len(qids)
    all_rows=[]
    for r in rows:
        q=qrels[r["id"]]
        assert isinstance(q["answerable"],bool)
        groups=[set(x) for x in q["groups"]]
        assert bool(groups)==q["answerable"] and all(g and g<=corpus.keys() for g in groups)
        golden_sources={corpus[i]["paper"] for g in groups for i in g}
        def score(ids):
            short={items[i]["id"] for i in ids}
            hits=sum(bool(short&g) for g in groups)
            sources={items[i]["source"] for i in ids}&golden_sources
            return {"complete":bool(groups) and hits==len(groups), "hit":bool(hits),
                    "groups_found":hits,"groups_n":len(groups),"source_found":len(sources),
                    "sources_n":len(golden_sources)}
        all_rows.append({
            "id":r["id"],"method":r["method"],"category":q.get("category","unspecified"),
            "answerable":q["answerable"],"scores":{"fetched":score(r["fetched"]),
                         **{k:score(v["ids"]) for k,v in r["packs"].items()}},
            "fetched_short_ids":[items[i]["id"] for i in r["fetched"]],
            "packed_short_ids":{k:[items[i]["id"] for i in v["ids"]] for k,v in r["packs"].items()},
            "search_calls":len(r["searches"]),"fetch_calls":len(r["fetched"]),"fetch_chars":r["fetched_chars"],
            "packed_chars":{k:v["chars"] for k,v in r["packs"].items()},
            "duplicate_search_hits":sum(map(len,r["searches"]))-len(r["fused"]),
            "candidate_source_count":len({items[i]["source"] for i in r["fetched"]}),
            "wall_ms":r["wall_ms"],"search_ms":r["search_ms"],"fetch_ms":r["fetch_ms"]})
    summary={}
    for m in MODES:
        selected=[r for r in all_rows if r["method"]==m]
        summary[m]={"all":metrics(selected),
                    "by_category":{k:metrics([r for r in selected if r["category"]==k])
                                   for k in sorted({r["category"] for r in selected})}}
    output={"receipt_sha256":digest(a.receipt),"qrels_sha256":digest(a.qrels),
            "replay_sha256":digest(a.replay),"rank_and_pack_replay_identical":True,
            "aggregator_sha256":digest(Path(__file__)),
            "summary":summary,"rows":all_rows}
    with a.out.open("x") as f:
        json.dump(output,f,indent=2)
        f.write("\n")
    print(json.dumps({k:v["all"] for k,v in summary.items()},indent=2))


if __name__ == "__main__":
    main()
