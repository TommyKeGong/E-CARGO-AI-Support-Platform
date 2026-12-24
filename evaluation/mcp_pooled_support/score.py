"""Unmask independently frozen P1S judgments; no passage text, network, model or DB."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def decode(path):
    return json.loads(path.read_bytes())


def main():
    p = argparse.ArgumentParser()
    for x in ("receipt", "mapping", "a", "b", "ranking", "qrels", "out"):
        p.add_argument("--" + x, type=Path, required=True)
    a = p.parse_args()
    receipt = decode(a.receipt)
    assert digest(a.mapping) == receipt["mask_map_sha256"]
    assert digest(a.qrels) == receipt["inputs"]["qrels"]
    assert digest(a.ranking) == receipt["inputs"]["ranking"]
    m = decode(a.mapping)
    gold = {q["id"]: q["evidence_groups"] for q in decode(a.qrels)["questions"]}
    assert set(m["A"]) == set(m["B"]) == set(gold)
    ratings, exclusions = {}, {}
    for who, path in [("A", a.a), ("B", a.b)]:
        r = decode(path)
        assert r["grader"] == who and r["packet_sha256"] == receipt["packet_sha256"][who]
        assert len(r["questions"]) == len(gold)
        decoded, checks = {}, {"nonempty_alternative_sets": 0, "rejected_ambiguous_panels": 0}
        for q in r["questions"]:
            qid = q["id"]
            assert qid not in decoded and qid in gold
            ids = m[who][qid]["ids"]
            groups = q["groups"]
            expected = [f"G{i + 1}" for i in range(len(gold[qid]) or 1)]
            assert sorted(z["id"] for z in groups) == sorted(expected)
            dec = {}
            for g in groups:
                assert isinstance(g.get("reason"), str) and g["reason"].strip()
                assert isinstance(g["alternatives"], list) and isinstance(g["partial"], list)
                assert all(x in ids for x in g["partial"])
                alts = []
                for alt in g["alternatives"]:
                    assert isinstance(alt, list) and alt and len(set(alt)) == len(alt)
                    alts.append(frozenset(ids[x] for x in alt))
                assert len(set(alts)) == len(alts)
                # Ignore supersets when a smaller alternative already suffices.
                reduced = [s for s in alts if not any(t < s for t in alts)]
                checks["nonempty_alternative_sets"] += len(reduced)
                dec[g["id"]] = reduced
            decoded[qid] = dec
        assert set(decoded) == set(gold)
        ratings[who], exclusions[who] = decoded, checks

    def evaluate(q, selected):
        groups = sorted(ratings["A"][q])
        verdict = {}
        for g in groups:
            bits = [any(set(s) <= selected for s in ratings[w][q][g]) for w in ("A", "B")]
            verdict[g] = {
                "A": bits[0], "B": bits[1], "both": all(bits), "either": any(bits)
            }
        return verdict

    def summarize(rows):
        answer, ctl = [], []
        for r in rows:
            (answer if gold[r["question"]] else ctl).append(r)
        metrics = {}
        for k in ("A", "B", "both", "either"):
            metrics[k] = {
                "complete_answerable_questions": sum(all(z[k] for z in r["groups"].values()) for r in answer),
                "complete_required_groups": sum(z[k] for r in answer for z in r["groups"].values()),
                "exact_control_claim_supported": sum(all(z[k] for z in r["groups"].values()) for r in ctl)
            }
        pairs = Counter((z["A"],z["B"]) for r in answer for z in r["groups"].values())
        return {"answerable_questions":len(answer), "required_groups":sum(len(r["groups"]) for r in answer),
                "controls":len(ctl),"metrics":metrics,
                "A_B_group_contingency":{"both_yes":pairs[True,True], "A_only":pairs[True,False],
                 "B_only":pairs[False,True], "both_no":pairs[False,False]}}

    observations = defaultdict(list)
    for row in decode(a.ranking)["rows"]:
        q = row["question_id"]
        for step, ids in (("top5", {x["excerpt_id"] for x in row["search_results"]}),
                          ("packed", set(row["packed_excerpt_ids"]))):
            observations[(row["method"],step)].append({
                "question":q,"selected_count":len(ids),"groups":evaluate(q,ids)})
    for q in gold:
        un = m["A"][q]
        for name, ids in (("retrieved_union", set(un["retrieved"])), ("comparators_only", set(un["comparators"])),
                          ("entire_panel", set(un["ids"].values()))):
            observations[("panel",name)].append({
                "question":q,"selected_count":len(ids),"groups":evaluate(q,ids)})
    out = {"evaluation":"P1S post-hoc independently masked local AI support review, not human answer gold",
           "input_sha256":{"qrels":digest(a.qrels),"ranking":digest(a.ranking),"receipt":digest(a.receipt),
              "mapping":digest(a.mapping),"A":digest(a.a),"B":digest(a.b)}, "rater_counts":exclusions,
           "summaries":{f"{k[0]}/{k[1]}":summarize(v) for k,v in observations.items()},
           "case_groups":{f"{k[0]}/{k[1]}":v for k,v in observations.items()}}
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(out,f,indent=2,sort_keys=True)
        f.write("\n")
if __name__ == "__main__":
    main()
