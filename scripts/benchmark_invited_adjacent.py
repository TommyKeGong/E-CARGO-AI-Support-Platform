"""Corpus expansion D vs B, fixed BM25, no generation."""
from __future__ import annotations
import argparse,json,time
from pathlib import Path
from statistics import median
from app.evidence.invited_cf_access import read_release
from app.evidence.owner_private_scope import sha
from app.evidence.service import EvidenceService,MemoryRepository,Release
from benchmark_invited_open_expansion import datasets
from benchmark_invited_open_retrieval import count_groups
ROOT=Path(__file__).resolve().parents[1]/"evaluation"
EXPECTED={"B":"62f586aec3334733a12563f7a54c2d4031f0264236dd08659d6dfc03abb9cb4c","D":"5b34ccc81ce74eb14e82410a1b33abe4fde310f887e58345a60b4cfb5348d5a8"}
PINS={"mcp_invited_adjacent/interface-queries.json":"7e7493e72fed7ccd2b66d25d37934aa299842ab1e95a70e7c98d54e18983d820","mcp_invited_semantic/queries.json":"9bca962a12d71aed2eb56b0a37f7e299b269f4cb1e962126a5f74a49858d3a8d","mcp_invited_semantic/qrels.json":"8055e0a0652a6a2c04935838b9cee50391078e2382e60045a2da5657bf177760"}
def read(n):
    b=(ROOT/n).read_bytes();assert sha(b)==PINS[n];return json.loads(b)
def benchmark(paths):
    data,_=datasets();data={k:v for k,v in data.items() if k in ("E2","E3")}
    keys=list(PINS);j=read(keys[0]);q={x["id"]:x["question"] for x in j["query_only"]}
    data["interface"]=[{"id":x["id"],"question":q[x["id"]],"positive":x["answerable"],"category":x["category"],"groups":x["evidence_groups"]} for x in j["labels"]]
    jj={x["id"]:x["question"] for x in read(keys[1])}
    vals=[{"id":x["id"],"question":jj[x["id"]],"positive":x["answerable"],"category":x["category"],"groups":x["evidence_groups"],"primary":x["primary"]} for x in read(keys[2])["labels"]]
    data["prospective-primary"]=[x for x in vals if x["primary"]];data["prospective-full"]=vals
    summary={};details=[]
    for arm,path in paths.items():
        metadata=json.loads((path/"release-receipt.json").read_bytes())
        assert metadata["release_sha256"]==EXPECTED[arm]
        rows=read_release(path/"release.json",EXPECTED[arm])
        byalias={x["id"]:x["alias"] for x in metadata["crosswalk"]};pool=set(byalias.values());allkeys=pool|set(rows)
        service=EvidenceService(MemoryRepository(tuple(Release(e,frozenset({"eval"}),True) for e in rows.values())),retrieval_mode="bm25")
        summary[arm]={}
        for stage,questions in data.items():
            times=[];seen=[]
            for q in questions:
                t=time.perf_counter_ns();ids=[x["id"] for x in service.search("eval",q["question"])["results"]];times.append((time.perf_counter_ns()-t)/1e6)
                pack=[];chars=0
                for i in ids:
                    if len(pack)<3 and chars+len(rows[i].text)<=1500:pack.append(i);chars+=len(rows[i].text)
                top=set(ids)|{byalias[i] for i in ids};p=set(pack)|{byalias[i] for i in pack};g=q["groups"]
                target=next((j+1 for j,i in enumerate(ids) if rows[i].doi=="10.3390/s25061760"),None)
                z={"set":stage,"arm":arm,"id":q["id"],"positive":q["positive"],"category":q["category"],"groups":len(g),"pool_groups":count_groups(g,allkeys),"top5_groups":count_groups(g,top),"pack_groups":count_groups(g,p),"ranked_ids":ids,"packed_ids":pack,"chars":chars,"target_source_rank":target}
                seen.append(z);details.append(z)
            positives=[z for z in seen if z["positive"]];controls=[z for z in seen if not z["positive"]]
            complete=lambda x,k:int(bool(x["groups"] and x["groups"]==x[k]))
            summary[arm][stage]={"positive":len(positives),"controls":len(controls),"all_groups":sum(x["groups"] for x in positives),"pool_complete":sum(complete(x,"pool_groups") for x in positives),"top5_complete":sum(complete(x,"top5_groups") for x in positives),"pack_complete":sum(complete(x,"pack_groups") for x in positives),"top5_groups":sum(x["top5_groups"] for x in positives),"pack_groups":sum(x["pack_groups"] for x in positives),"nonempty_controls":sum(bool(x["ranked_ids"]) for x in controls),"target_source_top5":sum(x["target_source_rank"] is not None for x in positives),"median_ms":round(median(times),3)}
    paired={}
    for stage in data:
        aa={r["id"]:r for r in details if r["set"]==stage and r["arm"]=="B" and r["positive"]}
        bb={r["id"]:r for r in details if r["set"]==stage and r["arm"]=="D" and r["positive"]}
        paired[stage]={}
        for k in ("top5_groups","pack_groups"):
            c=lambda r:int(bool(r["groups"] and r["groups"]==r[k]))
            paired[stage][k]={"wins":[i for i in aa if c(bb[i])>c(aa[i])],"losses":[i for i in aa if c(bb[i])<c(aa[i])],"group_delta":{i:bb[i][k]-aa[i][k] for i in aa if bb[i][k]!=aa[i][k]}}
    return {"release_sha256":EXPECTED,"summary":summary,"paired":paired,"details":details,"source_specific_labels_not_general_gold":True,"not_answer_accuracy":True,"actual_grants":0}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("b","d","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();r=benchmark({"B":a.b,"D":a.d})
    with a.out.open("x") as f:json.dump(r,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps({k:v for k,v in r.items() if k!="details"},sort_keys=True))
