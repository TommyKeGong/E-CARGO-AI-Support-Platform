"""Freeze independent agent-reviewed P1 benchmark-only spans; no qrels input."""
from __future__ import annotations
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from pypdf import PdfReader
from build_candidates import normalize

ROOT=Path(__file__).resolve().parents[2]
EVAL=Path(__file__).resolve().parent
EXPECT={
    "scopes.json":"ee19dec9ea745bdd83749e74f24c3bd731766316ed8e6e02efa0545e1ee6de3c",
    "candidate-metadata-v2.jsonl":"b3d823d2d518c40e27f091e095805eb215026f7070b003554c9bb6e4a8d4a348",
    "offload-span-review.json":"fca95804580da250cbd9e23cce4157307b9de16dbea8a41d1fa0d3a52e1b5a22",
    "questions.jsonl":"2c189d4338fc6650ec9ba8d57694abd062c08c8fb7ffaafdd7cf1e54ff8aa617",
}
CANDIDATES=ROOT.parent/"p1-approved/p1-candidates-v2.jsonl"
HISTORIC=ROOT.parent/"e3-frozen/corpus.jsonl"
EXPECTED_PRIVATE="2301aa5a04231ac99ce1c570f920b63a8d6cefb29c69b108a8c4922e87e058a0"
EXPECTED_OLD="f2d76d51c5d316a3963674c008bb12312d8d15f749f8c0c7c67c98ecbb5ad3c6"

def h(b):return sha256(b).hexdigest()
def digest(p): return h(p.read_bytes())
def read_jsonl(p): return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
def metadata(row): return {k:v for k,v in row.items() if k!="text"}
def write_jsonl(p,rows):
    with p.open("x",encoding="utf-8") as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+"\n")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("metadata","manifest","private"):
        p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args()
    assert a.private.resolve().is_relative_to((ROOT.parent/"p1-approved").resolve())
    assert all(digest(EVAL/k)==v for k,v in EXPECT.items())
    assert digest(CANDIDATES)==EXPECTED_PRIVATE and digest(HISTORIC)==EXPECTED_OLD
    scope=json.loads((EVAL/"scopes.json").read_text())
    review=json.loads((EVAL/"offload-span-review.json").read_text())
    candidates=read_jsonl(CANDIDATES); old=read_jsonl(HISTORIC)
    meta=read_jsonl(EVAL/"candidate-metadata-v2.jsonl")
    assert len(candidates)==len(meta)==len({r["id"] for r in candidates})==332
    assert [metadata(r) for r in candidates]==meta
    assert [x for x in candidates if x["paper"]!="offload"]==old
    assert len(old)==265
    sources={r["key"]:r for r in scope["sources"]}
    assert len(sources)==5
    page_text={}
    for k,s in sources.items():
        f=(ROOT/s["pdf_path"]).resolve()
        assert digest(f)==s["edition"]
        pdf=PdfReader(f); assert len(pdf.pages)==s["pages"]
        page_text[k]=[normalize(p.extract_text()) for p in pdf.pages]
    new=[r for r in candidates if r["paper"]=="offload"]
    decisions={r["id"]:r for r in review["decisions"]}
    assert len(new)==len(decisions)==review["review_count"]==67
    assert set(decisions)=={r["id"] for r in new}
    assert review["candidate_manifest_sha256"]==EXPECT["candidate-metadata-v2.jsonl"]
    assert review["private_candidate_sha256"]==EXPECTED_PRIVATE
    assert review["source_sha256"]==sources["offload"]["edition"]
    for r in new:
        decision=decisions[r["id"]]
        assert all(decision[k]==r[k] for k in ("id","page","start_char","end_char","sha256"))
        assert r["edition"]==review["source_sha256"]
        assert r["page"] not in {7,*range(22,32)}
    accepted={k for k,r in decisions.items() if r["status"]=="approved-local-benchmark"}
    assert len(accepted)==review["accepted_count"]==50
    assert len(decisions)-len(accepted)==review["held_count"]==17
    final=[r for r in candidates if r["paper"]!="offload" or r["id"] in accepted]
    counts=dict(Counter(r["paper"] for r in final))
    assert counts=={"privacy":48,"maintenance":64,"training":46,"agra":107,"offload":50}
    assert len(final)==315
    groups={}
    for r in final:
        s=sources[r["paper"]]
        assert (r["edition"],r["doi"],r["license_url"])==(s["edition"],s["doi"],s["license_url"])
        assert 1<=r["page"]<=s["pages"]
        assert 0<=r["start_char"]<r["end_char"]
        assert page_text[r["paper"]][r["page"]-1][r["start_char"]:r["end_char"]]==r["text"]
        assert h(r["text"].encode())==r["sha256"]
        groups.setdefault((r["paper"],r["page"]),[]).append((r["start_char"],r["end_char"]))
    assert all(all(a[1]<=b[0] for a,b in zip(sorted(x),sorted(x)[1:])) for x in groups.values())
    write_jsonl(a.private,final)
    write_jsonl(a.metadata,[metadata(r) for r in final])
    manifest={
        "purpose":"isolated local benchmark-to-self only; no actual host or production authorization",
        "independent_review":"AI agent span review only, not human or expert review",
        "scope":scope["scope_version"],"source_counts":counts,"final_spans":len(final),
        "new_held":17,"prior_pool_unchanged":True,
        "source_pdf_sha256":{k:s["edition"] for k,s in sources.items()},
        "frozen_inputs":EXPECT,
        "candidate_private_sha256":EXPECTED_PRIVATE,"historic_private_sha256":EXPECTED_OLD,
        "final_metadata_sha256":digest(a.metadata),"final_private_sha256":digest(a.private),
        "review_verified":"matched all 67 id/page/start/end/sha256; exactly 50 accepted",
        "fresh_pdf_slice_verification":"all 315 exact normalized offsets and SHA256; nonoverlap",
        "reader_suggestion":"p1-local-benchmark-reader; grant only 315 approved IDs in disposable loopback fixtures, no cross-user/real-host privileges",
        "external_transfer_authorization":False,"production_permissions_changed":False,
        "ranking_calls":0,"provider_calls":0,"qrels_access":False,
        "prepare_sha256":digest(Path(__file__)),
    }
    with a.manifest.open("x") as f:
        json.dump(manifest,f,indent=2);f.write("\n")
    print(json.dumps(manifest,indent=2))

if __name__=="__main__":main()
