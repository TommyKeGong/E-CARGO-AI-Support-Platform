"""Separate label/corpus/scope/budget coverage from retrieval/packing deficits."""
from __future__ import annotations
import argparse,json
from pathlib import Path
from collections import Counter
from app.evidence.invited_cf_access import read_release
from app.evidence.identifiers import occurrences,candidates,evidence_keys,winner
from benchmark_invited_open_expansion import datasets,RELEASES
from benchmark_invited_open_retrieval import count_groups

def possible_unions(groups,allowed,max_n=None):
    # No answers inferred: union minimal alternative evidence sets only.
    feasible={frozenset()}
    for group in groups:
        alts={frozenset(a) for a in group if a and set(a)<=allowed}
        next_sets={x|a for x in feasible for a in alts if max_n is None or len(x|a)<=max_n}
        # Remove supersets, since they cannot improve item count or character cost.
        feasible=set()
        for s in sorted(next_sets,key=lambda x:(len(x),sorted(x))):
            if not any(x<=s for x in feasible):feasible.add(s)
        if not feasible:break
    return feasible

def main(a):
    data,_=datasets();baseline=json.loads(a.observed.read_bytes());rows=read_release(a.release/"release.json",RELEASES["B"])
    cross=json.loads((a.release/"release-receipt.json").read_bytes())["crosswalk"]
    aliases={x["id"]:x["alias"] for x in cross};lengths={aliases[i]:len(e.text) for i,e in rows.items()};pool=set(lengths)
    observed={(r["set"],r["id"]):r for r in baseline["details"] if r["arm"]=="current-bm25"}
    out={"release_sha256":RELEASES["B"],"details":[],"summary":{}}
    for stage,qs in data.items():
        vals=[]
        for q in qs:
            if not q["positive"] or (stage,q["id"]) not in observed:continue
            explicit=occurrences(q["question"])
            if explicit:
                keys=candidates(explicit)
                eligible={i:e for i,e in rows.items() if keys and (set(keys)&evidence_keys(e.doi,e.isbn))}
                choice=winner(explicit,set().union(*(evidence_keys(e.doi,e.isbn) for e in eligible.values()))) if eligible else None
                scope={aliases[i] for i,e in eligible.items() if choice and choice in evidence_keys(e.doi,e.isbn)}
            else:scope=pool
            groups=q["groups"];obs=observed[(stage,q["id"])]
            top={aliases[i] for i in obs["ranked_ids"]}
            pack={aliases[i] for i in obs["packed_ids"]}
            def feas(s,max_n=None,max_chars=None):
                u=possible_unions(groups,s,max_n)
                return bool(groups and u and (max_chars is None or any(sum(lengths[i] for i in x)<=max_chars for x in u)))
            full=feas(pool);scoped=feas(scope);top5_feasible=feas(scope,5);pack_feasible=feas(scope,3,1500);pack_from_top=feas(top,3,1500)
            complete=bool(groups and obs["pack_groups"]==len(groups))
            if complete:cause="complete"
            elif not full:cause="missing_released_evidence"
            elif not scoped:cause="explicit_identifier_scope"
            elif not top5_feasible:cause="top5_budget"
            elif not pack_feasible:cause="pack_budget"
            elif not pack_from_top:cause="rank_missing_packable_set"
            else:cause="packing_order"
            vals.append({"set":stage,"id":q["id"],"cause":cause,"groups":len(groups),"full_pool_groups":count_groups(groups,pool),"scoped_groups":count_groups(groups,scope),"pool_complete":full,"scope_complete":scoped,"top5_budget_feasible":top5_feasible,"pack_budget_feasible":pack_feasible,"actual_top5_contains_packable_set":pack_from_top,"actual_packed_complete":complete})
        out["details"].extend(vals);out["summary"][stage]=dict(Counter(x["cause"] for x in vals))
    with a.out.open("x") as f:json.dump(out,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps(out["summary"],sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("release","observed","out"):p.add_argument("--"+n,type=Path,required=True)
    main(p.parse_args())
