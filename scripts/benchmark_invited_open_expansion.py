"""Matched corpus-only extension diagnostic, frozen independent prior labels."""
from __future__ import annotations
import argparse,json,time
from collections import Counter
from pathlib import Path
from statistics import mean,median

from benchmark_invited_open_retrieval import load_sets,count_groups
from app.evidence.invited_cf_access import read_release
from app.evidence.owner_private_scope import sha
from app.evidence.service import EvidenceService,MemoryRepository,Release

ROOT=Path(__file__).resolve().parents[1]
PINS={
 "evaluation/mcp_external_source_pairs/query-only.jsonl":"a8f14a08a3a7ebb62c8b809891839e93d2cf36084c896ae7d7c2e7cf9277a857",
 "evaluation/mcp_external_source_pairs/scoring/qrels.json":"31d4b8f5e20add4e517e8e93d915b646b4c94879ccf1536a28a25bb82cc32b68",
 "evaluation/mcp_coverage_expansion/queries.jsonl":"f1ba6a26a7e2ecd8a06d3644d3a2f5859de2aea83e54661e61cacc1e57d89d2f",
 "evaluation/mcp_coverage_expansion/reviews/a.json":"23e28029aaf707ae344e7538e3322879b83e09ab5e8ca16ca48bd0f966170f58",
 "evaluation/mcp_coverage_expansion/reviews/b.json":"c9fdb2e32227bae7007480c2db4c1291c768f5f37dd8566dbb23783964131dd6",
 "evaluation/mcp_coverage_expansion/bank-metadata.json":"1467da3065ce76854cc5e5b526a3db7d67d21633a1013dd25f32cd3e0075009f",
}
RELEASES={"A":"302ec99c0b72a8c3ab9e1b33db1d8cb904ae5aceece25cf7dbb5096a1e37dc63","B":"62f586aec3334733a12563f7a54c2d4031f0264236dd08659d6dfc03abb9cb4c","C":"963f5dc424ad96ddefc1f84a4ef1a689960d9db952f529081cfc942078a39c9f"}
DOI="10.26599/tst.2023.9010145"
def read(n):
    raw=(ROOT/n).read_bytes()
    if sha(raw)!=PINS[n]:raise ValueError("Unfrozen previous labels")
    return raw
def datasets():
    data=load_sets()
    keys=list(PINS)
    q={r["id"]:r for r in map(json.loads,read(keys[0]).splitlines())}
    data["P2-narrow"]=[{"id":r["id"],"question":q[r["id"]]["narrow_question"],"positive":r["source_status"]=="complete","category":r["family"],"groups":[c["alternatives"] for c in r.get("semantic_narrow_claims",[])]} for r in json.loads(read(keys[1]))["questions"]]
    broad=[{"id":r["id"],"question":r["broad_query"]} for r in q.values()]
    q2={r["id"]:r["question"] for r in map(json.loads,read(keys[2]).splitlines())}
    alias={r["alias"]:r["excerpt_id"] for r in json.loads(read(keys[5]))["rows"]}
    for i,tag in ((3,"CE1-review-A"),(4,"CE1-review-B")):
        reviews=json.loads(read(keys[i]))["questions"]
        data[tag]=[{"id":r["id"],"question":q2[r["id"]],"positive":r["control"] is None,"category":"control" if r["control"] is not None else "positive","groups":[[[alias[v] for v in alternative] for alternative in g["alternatives"]] for g in r["groups"]],"scope_alternatives":[[alias[v] for v in alt] for alt in (r["control"]["scope_alternatives"] if r["control"] else [])]} for r in reviews]
    return data,broad
def one(arm,path):
    meta=json.loads((path/"release-receipt.json").read_bytes())
    if meta["release_sha256"]!=RELEASES[arm]:raise ValueError("Exact frozen arm required")
    rows=read_release(path/"release.json",RELEASES[arm])
    aliases={x["id"]:x["alias"] for x in meta["crosswalk"]}
    repo=MemoryRepository(tuple(Release(e,frozenset({"eval"}),True) for e in rows.values()))
    s=EvidenceService(repo,retrieval_mode="bm25")
    return s,rows,aliases
def run(paths):
    data,broad=datasets();results=[];source_results=[];summary={}
    for arm,path in paths.items():
        s,rows,aliases=one(arm,path);pool=set(aliases.values());summary[arm]={}
        def rank(q):
            at=time.perf_counter_ns();ids=[x["id"] for x in s.search("eval",q)["results"]];elapsed=(time.perf_counter_ns()-at)/1e6
            payload=[];chars=0
            for i in ids:
                if len(payload)<3 and chars+len(rows[i].text)<=1500:payload.append(i);chars+=len(rows[i].text)
            return ids,payload,chars,elapsed
        for stage,questions in data.items():
            vals=[];times=[]
            for q in questions:
                ids,packed,chars,ms=rank(q["question"]);times.append(ms)
                top={aliases[i] for i in ids};pack={aliases[i] for i in packed}
                groups=q["groups"];support={x for g in groups for alt in g for x in alt}
                first=next((j+1 for j,i in enumerate(ids) if aliases[i] in support),None)
                row={"arm":arm,"set":stage,"id":q["id"],"positive":q["positive"],"category":q["category"],"groups":len(groups),"pool_groups":count_groups(groups,pool),"top5_groups":count_groups(groups,top),"pack_groups":count_groups(groups,pack),"top5_any":first is not None,"top1_any":first==1,"first_support_rank":first,"ranked_ids":ids,"packed_ids":packed,"packed_chars":chars}
                if "scope_alternatives" in q:
                    alt=q["scope_alternatives"];row["scope_pool"]=any(set(a)<=pool for a in alt);row["scope_pack"]=any(set(a)<=pack for a in alt)
                vals.append(row);results.append(row)
            p=[r for r in vals if r["positive"]];c=[r for r in vals if not r["positive"]]
            complete=lambda r,k:int(bool(r["groups"] and r[k]==r["groups"]))
            sr={"positive":len(p),"controls":len(c),"groups":sum(r["groups"] for r in p),"pool_groups":sum(r["pool_groups"] for r in p),"pool_complete":sum(complete(r,"pool_groups") for r in p),"top1_any":sum(r["top1_any"] for r in p),"top5_any":sum(r["top5_any"] for r in p),"top5_groups":sum(r["top5_groups"] for r in p),"top5_complete":sum(complete(r,"top5_groups") for r in p),"packed_groups":sum(r["pack_groups"] for r in p),"packed_complete":sum(complete(r,"pack_groups") for r in p),"nonempty_controls":sum(bool(r["ranked_ids"]) for r in c),"median_local_rank_ms":round(median(times),3)}
            if stage=="P2-narrow":
                families={r["category"] for r in p};sr["positive_families"]=len(families)
                for metric in ("pool_groups","top5_groups","pack_groups"):
                    sr["family_weighted_"+metric]=sum(mean(r[metric] for r in p if r["category"]==f) for f in families)
                for metric in ("pool_groups","top5_groups","pack_groups"):
                    sr["family_weighted_complete_"+metric]=sum(mean(complete(r,metric) for r in p if r["category"]==f) for f in families)
            if stage.startswith("CE1"):
                sr["control_scope_pool"]=sum(r["scope_pool"] for r in c);sr["control_scope_packed"]=sum(r["scope_pack"] for r in c)
            summary[arm][stage]=sr
        b=[]
        for q in broad:
            ids,pack,_,_=rank(q["question"])
            target=next((i+1 for i,x in enumerate(ids) if rows[x].doi==DOI),None)
            r={"arm":arm,"id":q["id"],"first_target_rank":target,"target_packed":any(rows[x].doi==DOI for x in pack),"ranked_ids":ids,"packed_ids":pack}
            b.append(r);source_results.append(r)
        summary[arm]["P2-broad-source-only"]={"queries":len(b),"target_top1":sum(r["first_target_rank"]==1 for r in b),"target_top5":sum(r["first_target_rank"] is not None for r in b),"target_packed":sum(r["target_packed"] for r in b)}
    delta={}
    for a,b in (("A","B"),("B","C")):
        delta[a+"-"+b]={}
        for stage in data:
            pairs={r["id"]:r for r in results if r["arm"]==a and r["set"]==stage and r["positive"]}
            compared={r["id"]:r for r in results if r["arm"]==b and r["set"]==stage and r["positive"]}
            def v(r,k):return int(bool(r["groups"] and r[k]==r["groups"]))
            delta[a+"-"+b][stage]={k:{"wins":sum(v(compared[i],k)>v(pairs[i],k) for i in pairs),"losses":sum(v(compared[i],k)<v(pairs[i],k) for i in pairs),"ties":sum(v(compared[i],k)==v(pairs[i],k) for i in pairs)} for k in ("pool_groups","top5_groups","pack_groups")}
    return {"release_sha256":RELEASES,"summary":summary,"paired_complete":delta,"rank_pack_rows":len(results),"broad_source_location_rows":len(source_results),"details":results,"source_details":source_results,"not_answer_accuracy":True,"model_calls":0,"actual_recipient_grants":0}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for key in ("a","b","c","out"):p.add_argument("--"+key,type=Path,required=True)
    a=p.parse_args();x=run({"A":a.a,"B":a.b,"C":a.c})
    with a.out.open("x") as f:json.dump(x,f,indent=2,sort_keys=True);f.write("\n")
    print(json.dumps({k:v for k,v in x.items() if k not in ("details","source_details")},sort_keys=True))
