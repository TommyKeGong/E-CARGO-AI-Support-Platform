"""Fixed retrospective licensed release evidence-only diagnostic; no model."""
from __future__ import annotations
import argparse,json,math,re,time
from collections import Counter
from pathlib import Path
from statistics import median

from app.evidence.invited_cf_access import read_release
from app.evidence.owner_private_scope import sha
from app.evidence.service import EvidenceService,MemoryRepository,Release

ROOT=Path(__file__).resolve().parents[1]
PINS={
 "evaluation/mcp_licensed_retrieval/frozen/queries.jsonl":"ad220167f99e9dd9d2c56b6b533666e9ac094d25f9c9200625d65574e6697ac0",
 "evaluation/mcp_multisource_retrieval/frozen/queries.jsonl":"4f86bb04ab9dc28775280e49af6db31b4fb8d1fe467b9727bb2c99da73b39bfe",
 "evaluation/mcp_academic_scope/scoring/qrels.json":"cac0afe53d51fe2cc8a13ff8afcbedfb2d16c5594668e32d64001be9ab51ee6b",
 "evaluation/mcp_academic_scope/questions.jsonl":"2c189d4338fc6650ec9ba8d57694abd062c08c8fb7ffaafdd7cf1e54ff8aa617",
}
def read(rel):
    raw=(ROOT/rel).read_bytes()
    if sha(raw)!=PINS[rel]:raise ValueError("Fixed question/relevance file changed")
    return raw
def load_sets():
    sets={}
    for stage,path in (("E2",list(PINS)[0]),("E3",list(PINS)[1])):
        rows=[json.loads(x) for x in read(path).splitlines() if x]
        sets[stage]=[{"id":r["id"],"question":r["question"],"positive":r["answerable"],"groups":[[[a] for a in group] for group in r["groups"]],"category":r["category"]} for r in rows]
    questions={x["id"]:x["question"] for x in map(json.loads,read(list(PINS)[3]).splitlines())}
    labels=json.loads(read(list(PINS)[2]))["questions"]
    sets["P1"]=[{"id":r["id"],"question":questions[r["id"]],"positive":r["source_status"]=="complete","groups":[g["alternatives"] for g in r.get("evidence_groups",[])],"category":r["source_status"]} for r in labels]
    return sets
def tokens(s):return re.findall(r"[^\W_]+",s.casefold())
def body_bm25(query,rows):
    terms=sorted(set(tokens(query)));texts=[Counter(tokens(r.text)) for r in rows]
    avg=max(1.0,sum(sum(c.values()) for c in texts)/len(rows))
    weights={t:math.log1p((len(rows)-df+.5)/(df+.5)) for t in terms if (df:=sum(t in c for c in texts))}
    scores=[]
    for row,c in zip(rows,texts):
        n=sum(c.values())
        score=sum(w*2.2*c[t]/(c[t]+1.2*(.25+.75*n/avg)) for t,w in weights.items() if t in c)
        if score:scores.append((-score,row.id))
    return [i for _,i in sorted(scores)]
def count_groups(groups,ids):
    return sum(any(set(a)<=ids for a in group if a) for group in groups)
def run(directory):
    meta=json.loads((directory/"release-receipt.json").read_bytes())
    evidence=read_release(directory/"release.json",meta["release_sha256"])
    if meta["release_sha256"]!="302ec99c0b72a8c3ab9e1b33db1d8cb904ae5aceece25cf7dbb5096a1e37dc63":raise ValueError("Unfrozen release")
    byalias={x["alias"]:x["id"] for x in meta["crosswalk"]}
    inv={v:k for k,v in byalias.items()}
    repo=MemoryRepository(tuple(Release(e,frozenset({"evaluation"}),True) for e in evidence.values()))
    services={"current-bm25":EvidenceService(repo,retrieval_mode="bm25"),
              "body-bm25":EvidenceService(repo,dense=body_bm25,retrieval_mode="dense"),
              "rrf-current-body":EvidenceService(repo,dense=body_bm25,retrieval_mode="hybrid")}
    detail=[];summary={}
    for dataset,questions in load_sets().items():
        summary[dataset]={}
        for method,s in services.items():
            vals=[];times=[]
            for q in questions:
                start=time.perf_counter_ns();raw=s.search("evaluation",q["question"]);ms=(time.perf_counter_ns()-start)/1e6;times.append(ms)
                ids=[r["id"] for r in raw["results"]];aliases=[inv[i] for i in ids]
                char_count=0;packed=[]
                for i in ids:
                    if len(packed)<3 and char_count+len(evidence[i].text)<=1500:packed.append(inv[i]);char_count+=len(evidence[i].text)
                total=len(q["groups"])
                qrels={x for g in q["groups"] for alternative in g for x in alternative}
                available=count_groups(q["groups"],set(byalias))
                retrieved=count_groups(q["groups"],set(aliases));delivered=count_groups(q["groups"],set(packed))
                first=next((index+1 for index,x in enumerate(aliases) if x in qrels),None)
                row={"set":dataset,"arm":method,"id":q["id"],"positive":q["positive"],"category":q["category"],"groups":total,"pool_groups":available,"top5_groups":retrieved,"pack_groups":delivered,"top5_any":bool(first),"top1_any":first==1,"first_support_rank":first,"ranked_ids":ids,"packed_ids":[byalias[a] for a in packed],"packed_characters":char_count}
                vals.append(row);detail.append(row)
            p=[x for x in vals if x["positive"]];c=[x for x in vals if not x["positive"]]
            complete=lambda r,k:bool(r["groups"] and r[k]==r["groups"])
            summary[dataset][method]={"positive":len(p),"controls":len(c),"labeled_groups":sum(x["groups"] for x in p),"pool_groups":sum(x["pool_groups"] for x in p),"pool_complete":sum(complete(x,"pool_groups") for x in p),"top1_any":sum(x["top1_any"] for x in p),"top5_any":sum(x["top5_any"] for x in p),"top5_complete":sum(complete(x,"top5_groups") for x in p),"top5_groups":sum(x["top5_groups"] for x in p),"packed_complete":sum(complete(x,"pack_groups") for x in p),"packed_groups":sum(x["pack_groups"] for x in p),"mrr5":sum(1/x["first_support_rank"] for x in p if x["first_support_rank"])/max(1,len(p)),"nonempty_controls":sum(bool(x["ranked_ids"]) for x in c),"median_local_rank_ms":round(median(times),3)}
    return {"release_sha256":meta["release_sha256"],"rows":len(detail),"summary":summary,"detail":detail,"generation":False,"external_model":False,"retrospective":True}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--release-directory",required=True,type=Path);p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    result=run(a.release_directory)
    with a.out.open("x") as f:json.dump(result,f,indent=2,sort_keys=True);f.write("\n")
    print(json.dumps(result["summary"],sort_keys=True))
