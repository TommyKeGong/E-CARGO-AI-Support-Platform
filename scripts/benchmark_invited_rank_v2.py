"""Frozen E2 selection then E3 validation, public B corpus only."""
from __future__ import annotations
import argparse,json,math,re,time
from pathlib import Path
from statistics import median
from app.evidence.invited_cf_access import read_release
from app.evidence.invited_rank_experiment import field_bm25,char_tfidf,field_char_rrf,tokens
from app.evidence.service import EvidenceService,MemoryRepository,Release
from app.evidence.owner_private_scope import sha
from benchmark_invited_open_expansion import datasets,RELEASES,DOI
from benchmark_invited_open_retrieval import body_bm25,count_groups
from app.evidence.identifiers import occurrences
from app.evidence.service import lexical
ORDER=("current-bm25","body-bm25","field-bm25f","char-tfidf","field-char-rrf")

def norm(q):return " ".join(re.findall(r"[^\W_]+",q.casefold()))
def close(a,b):
    sa,sb=set(norm(a).split()),set(norm(b).split())
    return norm(a)==norm(b) or len(sa&sb)/max(1,len(sa|sb))>=.8

def summary(vals,times):
    p=[r for r in vals if r["positive"]];c=[r for r in vals if not r["positive"]]
    cp=lambda r,k:bool(r["groups"] and r["groups"]==r[k])
    eligible=[r for r in p if cp(r,"pool_groups")]
    return {"n":len(vals),"positive":len(p),"controls":len(c),"labeled_groups":sum(r["groups"] for r in p),"oracle_pool_groups":sum(r["pool_groups"] for r in p),
            "oracle_pool_complete":len(eligible),"top1_any":sum(r["first_rank"]==1 for r in p),"top5_any":sum(r["first_rank"] is not None for r in p),
            "top5_complete":sum(cp(r,"top5_groups") for r in p),"top5_groups":sum(r["top5_groups"] for r in p),
            "packed_complete":sum(cp(r,"pack_groups") for r in p),"packed_groups":sum(r["pack_groups"] for r in p),
            "oracle_eligible_top5_complete":sum(cp(r,"top5_groups") for r in eligible),"oracle_eligible_packed_complete":sum(cp(r,"pack_groups") for r in eligible),
            "mrr5":sum(1/r["first_rank"] for r in p if r["first_rank"])/max(1,len(p)),"nonempty_controls":sum(bool(r["ranked_ids"]) for r in c),
            "median_rank_ms":round(median(times),3),"p95_rank_ms":round(sorted(times)[math.ceil(.95*len(times))-1],3)}

def main(a):
    data,broad=datasets()
    excluded=[]
    fresh=[]
    for q in data["E3"]:
        hits=[r["id"] for r in data["E2"] if close(q["question"],r["question"])]
        if hits:excluded.append({"e3":q["id"],"e2":hits})
        else:fresh.append(q)
    data["E3"]=fresh
    # Frozen body corpus hash; no row source or group label expansion.
    meta=json.loads((a.release/"release-receipt.json").read_bytes())
    if meta["release_sha256"]!=RELEASES["B"]:raise ValueError("Frozen B required")
    evidence=read_release(a.release/"release.json",RELEASES["B"])
    aliases={x["id"]:x["alias"] for x in meta["crosswalk"]};pool=set(aliases.values())
    repo=MemoryRepository(tuple(Release(e,frozenset({"evaluation"}),True) for e in evidence.values()))
    def body(q,r):return lexical(q,r) if occurrences(q) else body_bm25(q,r)
    arms={"current-bm25":EvidenceService(repo,retrieval_mode="bm25")}
    for key,rank in zip(ORDER[1:],(body,field_bm25,char_tfidf,field_char_rrf)):
        arms[key]=EvidenceService(repo,dense=rank,retrieval_mode="dense")
    # Warm-up no answer labels or question text.
    for s in arms.values():s.search("evaluation","role assignment")
    out={"release_sha256":RELEASES["B"],"excluded_duplicates":excluded,"details":[],"summary":{},"paired":{},"broad":[],"no_generation":True,"actual_invitee_grants":0}
    def rank(s,q):
        at=time.perf_counter_ns();ids=[x["id"] for x in s.search("evaluation",q)["results"]]
        elapsed=(time.perf_counter_ns()-at)/1e6
        chars=0;pack=[]
        for i in ids:
            if len(pack)<3 and chars+len(evidence[i].text)<=1500:pack.append(i);chars+=len(evidence[i].text)
        return ids,pack,chars,elapsed
    # Run E2 and select before touching E3.
    for stage,qs in data.items():
        out["summary"][stage]={}
        for name,s in arms.items():
            vals=[];times=[]
            for q in qs:
                ids,packed,n,ms=rank(s,q["question"]);times.append(ms)
                top={aliases[i] for i in ids};pk={aliases[i] for i in packed};groups=q["groups"]
                support={x for g in groups for alt in g for x in alt}
                row={"set":stage,"arm":name,"id":q["id"],"positive":q["positive"],"category":q["category"],"groups":len(groups),
                     "pool_groups":count_groups(groups,pool),"top5_groups":count_groups(groups,top),"pack_groups":count_groups(groups,pk),"first_rank":next((j+1 for j,i in enumerate(ids) if aliases[i] in support),None),
                     "ranked_ids":ids,"packed_ids":packed,"packed_characters":n}
                if "scope_alternatives" in q:row["scope_pool"]=any(set(x)<=pool for x in q["scope_alternatives"]);row["scope_pack"]=any(set(x)<=pk for x in q["scope_alternatives"])
                vals.append(row);out["details"].append(row)
            out["summary"][stage][name]=summary(vals,times)
        if stage=="E2":
            def key(a):
                v=out["summary"]["E2"][a]
                return (v["packed_complete"],v["packed_groups"],v["top5_complete"],v["top5_groups"],-v["nonempty_controls"],-ORDER.index(a))
            out["e2_winner"]=max(ORDER,key=key)
            print("E2_FROZEN_WINNER",out["e2_winner"],flush=True)
    base=out["summary"]["E3"]["current-bm25"];best=out["summary"]["E3"][out["e2_winner"]]
    out["adopt_candidate"]=out["e2_winner"]!="current-bm25" and best["packed_complete"]>base["packed_complete"] and best["top5_complete"]>=base["top5_complete"] and best["nonempty_controls"]<=base["nonempty_controls"]
    for stage in data:
        out["paired"][stage]={}
        baseline={x["id"]:x for x in out["details"] if x["set"]==stage and x["arm"]==ORDER[0] and x["positive"]}
        def c(r,k):return int(bool(r["groups"] and r["groups"]==r[k]))
        for arm in ORDER[1:]:
            cand={x["id"]:x for x in out["details"] if x["set"]==stage and x["arm"]==arm and x["positive"]}
            d={}
            for k in ("top5_groups","pack_groups"):
                wins=[i for i in baseline if c(cand[i],k)>c(baseline[i],k)]
                losses=[i for i in baseline if c(cand[i],k)<c(baseline[i],k)]
                changed={i:cand[i][k]-baseline[i][k] for i in baseline if cand[i][k]!=baseline[i][k]}
                d[k]={"complete_wins":wins,"complete_losses":losses,"complete_ties":len(baseline)-len(wins)-len(losses),"group_delta":changed}
            out["paired"][stage][arm]=d
    for name,s in arms.items():
        for q in broad:
            ids,pack,_,_=rank(s,q["question"]);target=next((j+1 for j,i in enumerate(ids) if evidence[i].doi==DOI),None)
            out["broad"].append({"arm":name,"id":q["id"],"first_target_rank":target,"target_packed":any(evidence[i].doi==DOI for i in pack)})
    with a.out.open("x") as f:json.dump(out,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps({"e2_winner":out["e2_winner"],"adopt_candidate":out["adopt_candidate"],"excluded_duplicates":excluded,"summary":out["summary"]},sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser(allow_abbrev=False);p.add_argument("--release",type=Path,required=True);p.add_argument("--out",type=Path,required=True);main(p.parse_args())
