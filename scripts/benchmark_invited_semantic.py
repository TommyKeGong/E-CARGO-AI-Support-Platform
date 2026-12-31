"""Prospective public B semantic comparison, official local encoder only."""
from __future__ import annotations
import argparse,hashlib,json,math,time,resource
from pathlib import Path
from statistics import median
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer
from app.evidence.service import Evidence,EvidenceService,MemoryRepository,Release
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"evaluation/mcp_invited_semantic"
PINS={"queries.json":"9bca962a12d71aed2eb56b0a37f7e299b269f4cb1e962126a5f74a49858d3a8d","qrels.json":"8055e0a0652a6a2c04935838b9cee50391078e2382e60045a2da5657bf177760","model-assets.json":"0728b001cac56eaf76e786255c0c1e43f666cac62b088c635535153b65ff2cc9"}
B="62f586aec3334733a12563f7a54c2d4031f0264236dd08659d6dfc03abb9cb4c"
MODEL="onnx/model_quint8_avx2.onnx"
def sha(x):return hashlib.sha256(x).hexdigest()
def pinned(name):
    b=(BASE/name).read_bytes()
    if sha(b)!=PINS[name]:raise ValueError("Frozen artifact altered")
    return json.loads(b)

class Encoder:
    def __init__(self,path):
        if ort.__version__!="1.24.2" or np.__version__!="2.2.6":raise ValueError("Pinned runtime required")
        self.asset_path=path
        for f in pinned("model-assets.json")["files"]:
            p=path/f["path"]
            if p.is_symlink() or p.stat().st_size!=f["bytes"] or sha(p.read_bytes())!=f["sha256"]:raise ValueError("Exact official model assets required")
        self.tokenizer=Tokenizer.from_file(str(path/"tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(direction="right",pad_id=self.tokenizer.token_to_id("[PAD]"),pad_token="[PAD]")
        so=ort.SessionOptions();so.intra_op_num_threads=2;so.inter_op_num_threads=1
        so.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
        so.graph_optimization_level=ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        self.session=ort.InferenceSession(str(path/MODEL),sess_options=so,providers=["CPUExecutionProvider"])
        if self.session.get_providers()!=["CPUExecutionProvider"] or set(x.name for x in self.session.get_inputs())!={"input_ids","attention_mask","token_type_ids"} or "last_hidden_state" not in [x.name for x in self.session.get_outputs()]:raise ValueError("Unexpected encoder graph")
    def encode(self,values):
        outputs=[]
        for s in range(0,len(values),8):
            batch=self.tokenizer.encode_batch([v.strip() for v in values[s:s+8]])
            feeds={name:np.asarray([getattr(v,attr) for v in batch],dtype=np.int64) for name,attr in (("input_ids","ids"),("attention_mask","attention_mask"),("token_type_ids","type_ids"))}
            h=self.session.run(["last_hidden_state"],feeds)[0]
            mask=feeds["attention_mask"][...,None].astype(np.float32)
            v=(h*mask).sum(axis=1)/np.maximum(mask.sum(axis=1),1.)
            v/=np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1.e-12)
            if v.shape!=(len(batch),384) or not np.isfinite(v).all() or not np.allclose(np.linalg.norm(v,axis=1),1.,atol=1.e-5):raise ValueError("Invalid normalized embedding")
            outputs.append(v)
        return np.concatenate(outputs) if outputs else np.empty((0,384),np.float32)

class ScopedDense:
    def __init__(self,encoder,rows):
        self.encoder=encoder
        self.ids=tuple(sorted(rows))
        self.vectors=encoder.encode([rows[i].text for i in self.ids])
        self.positions={x:i for i,x in enumerate(self.ids)}
    def __call__(self,query,rows):
        if not rows:return []
        ids=tuple(sorted(r.id for r in rows))
        if len(ids)!=len(set(ids)) or not all(x in self.positions for x in ids):raise ValueError("Unknown or duplicate scoped item")
        q=self.encoder.encode([query])[0]
        # Index and dot-product only for the caller's authorized IDs.
        index=self.vectors[[self.positions[i] for i in ids]]
        scores=index@q
        if not np.isfinite(scores).all():raise ValueError("Invalid dense scores")
        return [i for _,i in sorted((-float(s),i) for s,i in zip(scores,ids))]

def groups_count(gs,ids):return sum(any(set(a)<=ids for a in g if a) for g in gs)
def stats(vals,times):
    p=[x for x in vals if x["positive"]];n=[x for x in vals if not x["positive"]]
    c=lambda x,k:bool(x["groups"] and x["groups"]==x[k])
    return {"n":len(vals),"positive":len(p),"controls":len(n),"pool_complete":sum(c(x,"pool_groups") for x in p),"labeled_groups":sum(x["groups"] for x in p),"top1_any":sum(x["first_rank"]==1 for x in p),"top5_any":sum(x["first_rank"] is not None for x in p),"top5_groups":sum(x["top5_groups"] for x in p),"top5_complete":sum(c(x,"top5_groups") for x in p),"packed_groups":sum(x["pack_groups"] for x in p),"packed_complete":sum(c(x,"pack_groups") for x in p),"mrr5":sum(1/x["first_rank"] for x in p if x["first_rank"])/len(p),"nonempty_controls":sum(bool(x["ranked_ids"]) for x in n),"median_warm_query_rank_ms":round(median(times),3),"p95_warm_query_rank_ms":round(sorted(times)[math.ceil(.95*len(times))-1],3)}
def main(a):
    raw=(a.release/"release.json").read_bytes()
    if sha(raw)!=B:raise ValueError("Exact B release required")
    data=json.loads(raw);rows={}
    for x in data["excerpts"]:
        assert x["transfer_approved"] is True
        e=Evidence(**x["evidence"]);rows[e.id]=e
    if len(rows)!=284:raise ValueError("Wrong B pack")
    labels={x["id"]:x for x in pinned("qrels.json")["labels"]};queries=pinned("queries.json")
    assert len(labels)==len(queries)==27 and all(x["id"] in labels for x in queries)
    # Model init and complete index cost independently reported.
    t=time.perf_counter();encoder=Encoder(a.assets);loaded=time.perf_counter();initial_seconds=loaded-t
    dense=ScopedDense(encoder,rows);indexed=time.perf_counter()
    vectors_sha=sha(dense.vectors.astype("<f4").tobytes(order="C"))
    repo=MemoryRepository(tuple(Release(e,frozenset({"evaluation"}),True) for e in rows.values()))
    arms={"current-bm25":EvidenceService(repo,retrieval_mode="bm25"),"dense-minilm":EvidenceService(repo,dense=dense,retrieval_mode="dense"),"hybrid-rrf":EvidenceService(repo,dense=dense,retrieval_mode="hybrid")}
    for s in arms.values():s.search("evaluation","role assignment")
    records=[];runtime={}
    for q in queries:
        label=labels[q["id"]];gs=label["evidence_groups"]
        support={i for g in gs for alt in g for i in alt}
        assert support<=set(rows) and bool(gs)==label["answerable"]
        for arm,s in arms.items():
            t=time.perf_counter_ns();ids=[i["id"] for i in s.search("evaluation",q["question"])["results"]];ms=(time.perf_counter_ns()-t)/1e6
            if len(ids)>5:raise ValueError("Budget exceeded")
            pack=[];chars=0
            for i in ids:
                if len(pack)<3 and chars+len(rows[i].text)<=1500:pack.append(i);chars+=len(rows[i].text)
            d={"id":q["id"],"arm":arm,"positive":label["answerable"],"primary":label["primary"],"category":label["category"],"groups":len(gs),"pool_groups":groups_count(gs,set(rows)),"top5_groups":groups_count(gs,set(ids)),"pack_groups":groups_count(gs,set(pack)),"first_rank":next((j+1 for j,i in enumerate(ids) if i in support),None),"ranked_ids":ids,"packed_ids":pack,"packed_characters":chars}
            records.append(d);runtime[arm,q["id"]]=ms
    report={}
    for label in ("primary","full"):
        report[label]={}
        for arm in arms:
            v=[x for x in records if x["arm"]==arm and (label=="full" or x["primary"])]
            report[label][arm]=stats(v,[runtime[arm,x["id"]] for x in v])
    p=report["primary"];b=p["current-bm25"];h=p["hybrid-rrf"]
    gate=h["packed_complete"]>b["packed_complete"] and h["top5_complete"]>=b["top5_complete"] and h["nonempty_controls"]<=b["nonempty_controls"]
    paired={}
    for arm in ("dense-minilm","hybrid-rrf"):
        paired[arm]={}
        v={x["id"]:x for x in records if x["primary"] and x["positive"] and x["arm"]=="current-bm25"}
        w={x["id"]:x for x in records if x["primary"] and x["positive"] and x["arm"]==arm}
        for k in ("top5_groups","pack_groups"):
            c=lambda x:int(bool(x["groups"] and x["groups"]==x[k]))
            paired[arm][k]={"complete_wins":[i for i in v if c(w[i])>c(v[i])],"complete_losses":[i for i in v if c(w[i])<c(v[i])],"group_delta":{i:w[i][k]-v[i][k] for i in v if w[i][k]!=v[i][k]}}
    # Real-vector strict rights controls; an all-B precomputed cache cannot add
    # hidden eligible rows to the current request's candidate set.
    ids=list(rows);allowed=ids[:3];other=ids[3:6]
    scoped=MemoryRepository(tuple(Release(e,frozenset({"A"}) if e.id in allowed else frozenset({"B"}) if e.id in other else frozenset(),True) for e in rows.values()))
    only_a=MemoryRepository(tuple(Release(rows[i],frozenset({"A"}),True) for i in allowed))
    scope_checks=0
    for mode in ("dense","hybrid"):
        svc=EvidenceService(scoped,dense=dense,retrieval_mode=mode)
        narrow=EvidenceService(only_a,dense=dense,retrieval_mode=mode)
        q="role collaboration optimization"
        r=svc.search("A",q)
        assert r==narrow.search("A",q) and set(x["id"] for x in r["results"])<=set(allowed);scope_checks+=1
        assert set(x["id"] for x in svc.search("B",q)["results"])<=set(other);scope_checks+=1
        assert svc.search("C",q)=={"results":[]};scope_checks+=1
        assert svc.search("A","10.9999/missing")=={"results":[]};scope_checks+=1
        try:svc.fetch("A",other[0]);raise AssertionError("Hidden evidence fetched")
        except LookupError:scope_checks+=1
        scoped.replace(tuple(Release(e,frozenset({"B"}),True) for e in rows.values()));assert svc.search("A",q)=={"results":[]};scope_checks+=1
        scoped.replace(tuple(Release(e,frozenset({"A"}) if e.id in allowed else frozenset({"B"}) if e.id in other else frozenset(),True) for e in rows.values()))
    out={"release_sha256":B,"model_asset_manifest_sha256":PINS["model-assets.json"],"release_vectors_sha256":vectors_sha,"semantic_gate_passed":gate,"adopted":False,"scope_checks":scope_checks,"rows":records,"summary":report,"paired_primary":paired,"performance":{"encoder_init_s":round(initial_seconds,3),"index_s":round(indexed-loaded,3),"max_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"vector_bytes":dense.vectors.nbytes},"generation_calls":0,"actual_invitee_grants":0}
    with a.out.open("x") as f:json.dump(out,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps({k:v for k,v in out.items() if k!="rows"},sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("release","assets","out"):p.add_argument("--"+n,type=Path,required=True)
    main(p.parse_args())
