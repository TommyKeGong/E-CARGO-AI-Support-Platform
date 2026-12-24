"""Read only archived scored metadata. Do not read raw questions, qrels, PDFs or ranks."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

PINS={
 "T2":("evaluation/mcp_candidate_depth/scoring/observed.json","0e6166115a05357689648ee56e058057da50e6df95f1c27c21b4c85b62abe3fc"),
 "P1":("evaluation/mcp_academic_scope/scoring/observed.json","d28e6c7ae5d3650623e3b0dc9828e9b8fde6dcc22f314a0cacc4b80edee19fdf"),
 "P1S":("evaluation/mcp_pooled_support/observed.json","367aa29f219765ffaea34a77bf63c8f045009163248872f41803d51c743a311a"),
 "P2":("evaluation/mcp_external_source_pairs/scoring/observed.json","72bafc800bafeb13b121eaaaf0e56a754392364d99c7cedca117622824960d27"),
 "R1":("evaluation/mcp_scoped_query_pairs/scoring/observed.json","b172a29884663d74169d21f62b46fd9d12e7032ef41c3f520465c94eda61959f"),
 "bank":("evaluation/mcp_external_source_pairs/bank-verified.json","075aaad17052f6392a07280a38ff028afbaa5c20bdfc78e1149aefbe843c307c"),
 "scopes":("evaluation/mcp_academic_scope/scopes.json","ee19dec9ea745bdd83749e74f24c3bd731766316ed8e6e02efa0545e1ee6de3c"),
}
METHODS=("bm25","dense","hybrid")


def load(root,k):
    file,digest=PINS[k]
    raw=(root/file).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==digest
    return json.loads(raw)


def waterfall(required,pool,top5,pack,*,panel=False):
    assert required>=pool>=top5>=pack>=0,(required,pool,top5,pack)
    return {"required":required,"pool_available":pool,"actual_top5":top5,"actual_pack":pack,
      "not_credited_in_reviewed_panel" if panel else "pool_miss":required-pool,
      "rank_miss_from_reviewed_panel" if panel else "rank_miss":pool-top5,
      "pack_miss":top5-pack,"served":pack}


def record(study,method,scheme,unit,w,**extras):
    return dict(study=study,method=method,scheme=scheme,unit=unit,**w,**extras)


def audit(root):
    out=[]
    t=load(root,"T2")
    for reviewer,d in t["reviewers"].items():
        for method in METHODS:
            rows=[r for r in d["rows"] if r["method"]==method and not r["control"]]
            assert len(rows)==12
            for unit,k in (("family","complete"),("group","groups_hit")):
                required=len(rows) if unit=="family" else sum(r["pool_available"]["groups_n"] for r in rows)
                values=[sum(r[s][k] for r in rows) for s in ("pool_available","actual_top5","actual_served_pack")]
                deep={str(depth):{
                    "available":sum(r["depth"][str(depth)]["availability"][k] for r in rows),
                    "hindsight_pack":sum(r["depth"][str(depth)]["three_pack_upper_bound"][k] for r in rows),
                } for depth in (5,10,20)}
                assert deep["5"]["available"]==values[1]
                out.append(record("T2",method,reviewer,unit,waterfall(required,*values),
                      full_pool_pack_oracle=sum(r["pool_budget_oracle"][k] for r in rows),depth_diagnostic=deep))
    p=load(root,"P1")
    for method in METHODS:
        rows=[r for r in p["rows"] if r["method"]==method and r["source_status"]=="complete"]
        assert len(rows)==9
        out.append(record("P1",method,"frozen_exact","family",
          waterfall(9,sum(r["pool_status"]=="complete" for r in rows),sum(r["all_required_top5"] for r in rows),sum(r["all_required_pack"] for r in rows)),
          full_pool_top5_oracle=sum(r["pool_oracle"]["all_groups_coverable_in_top5"] for r in rows),
          full_pool_pack_oracle=sum(r["pool_oracle"]["all_groups_coverable_in_pack"] for r in rows)))
        out.append(record("P1",method,"frozen_exact","group",
          waterfall(*(sum(r[k] for r in rows) for k in ("required_groups","pool_available_groups","top5_covered_groups","pack_covered_groups")))))
    s=load(root,"P1S")["case_groups"]
    def panelset(key,who,unit):
        rows=[r for r in s[key] if int(r["question"][1:])<=9]
        assert len(rows)==9
        return {(r["question"],g) for r in rows for g,v in r["groups"].items() if v[who]} if unit=="group" else {r["question"] for r in rows if all(v[who] for v in r["groups"].values())}
    for who in ("A","B","both","either"):
        for method in METHODS:
            for unit,required in (("family",9),("group",24)):
                sets=[panelset(k,who,unit) for k in ("panel/entire_panel","panel/retrieved_union",method+"/top5",method+"/packed")]
                assert sets[3]<=sets[2]<=sets[1]<=sets[0]
                out.append(record("P1S",method,who,unit,waterfall(required,len(sets[0]),len(sets[2]),len(sets[3]),panel=True),
                  retrieved_union=len(sets[1]),panel_only_decomposition=True))
    p2=load(root,"P2")
    for method in METHODS:
        for label in ("strict_geometry","secondary_whitespace","semantic"):
            metrics=p2["method_summaries"][method]["narrow_metrics"][label]
            for arm in ("N0","N1"):
                top=metrics["top5"][arm];pack=metrics["pack"][arm]
                assert top["all_valid_families"]==pack["all_valid_families"]==5
                # Family-weighted group count exactly as original, no duplicate same-family prompt.
                out.append(record("P2",method,label+"/"+arm,"group",waterfall(top["family_weighted_required_groups"],top["family_weighted_pool_available_groups"],top["family_weighted_group_hits"],pack["family_weighted_group_hits"])))
                if label=="semantic":
                    family_details=top["family_details"]
                    full=sum(x["mean_required_groups"]==x["mean_pool_available_groups"] for x in family_details)
                    def oracle(field):
                        return sum(all(p2["oracle_reference_and_pool"][q["id"]]["semantic_narrow_oracle"][field] for q in f["per_prompt"]) for f in family_details)
                    out.append(record("P2",method,label+"/"+arm,"family",waterfall(5,full,top["all_presentations_complete_families"],pack["all_presentations_complete_families"]),full_pool_top5_oracle=oracle("top5_complete_possible"),full_pool_pack_oracle=oracle("pack_complete_possible")))
    r1=load(root,"R1")
    for method in METHODS:
        for cond,rows in r1["method_results"][method]["family_rows"].items():
            assert len(rows)==16 and all(r["valid_both"] for r in rows)
            out.append(record("R1",method,cond+"/both_wrappers","family",
              waterfall(16,sum(r["pool_status"]=="complete" for r in rows),sum(r["top5_both_complete"] for r in rows),sum(r["pack_both_complete"] for r in rows))))
            groups=[g for r in rows for g in r["groups"]]
            out.append(record("R1",method,cond+"/both_wrappers","group",
              waterfall(len(groups),sum(g["available"] for g in groups),sum(g["top5_both"] for g in groups),sum(g["pack_both"] for g in groups))))
            out.append(record("R1",method,cond+"/wrapper_mean","group",
              waterfall(len(groups),sum(g["available"] for g in groups),sum(g["top5_count"] for g in groups)/2,sum(g["pack_count"] for g in groups)/2)))
    bank=load(root,"bank")
    scopes=load(root,"scopes")
    assert len(bank["bank"])==384 and not bank["external_transfer_authorization"]
    return {"source":"archived scored metadata only; no question labels, PDFs or ranking rerun","pins":PINS,"source_counts":bank["source_counts"],"bank_ids_sha256":bank["all_ids_sha256"],
     "sources":[{k:r[k] for k in ("key","title","doi","publisher","edition","pages","version","license_url")} for r in scopes["sources"]],
     "metrics":out,"warning":"Different question sets, scopes, reviewer labels and panels are not pooled or independent samples. Panel gap is not corpus miss. Structural oracle budget ceiling separate from observed nested waterfall. Controls not answer quality."}


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--repo",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=audit(a.repo)
    with a.out.open("x") as f: json.dump(result,f,indent=2);f.write("\n")
