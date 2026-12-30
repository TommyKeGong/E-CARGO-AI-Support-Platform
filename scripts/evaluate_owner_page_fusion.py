"""Exact page reconstruction + predeclared page/window equal-RRF retrieval, local only."""
from __future__ import annotations
import argparse,collections,hashlib,json,re,statistics,time
from dataclasses import dataclass
from contextlib import closing
from pathlib import Path
from evaluate_owner_excerpt_quality import aligned,slice_evidence,score,cases,norm,TOP_K,FETCH_K,SIZE,STRIDE,search,baseline_excerpt
from app.evidence.owner_corpus import OwnerCorpusRepository,open_readonly
from app.evidence.service import EvidenceService,lexical
from app.evidence.identifiers import occurrences,candidates,winner,evidence_keys

@dataclass(frozen=True)
class Page:
    id:str;source:str;edition:str;locator:str;title:str;text:str;url:str;page:int;doi:str|None;isbn:str|None

def reconstruct(repository,rows):
    grouped=collections.defaultdict(list)
    for r in rows:grouped[(r.source,r.page)].append(r)
    with closing(open_readonly(repository.path)) as db:
        page_meta=list(db.execute("SELECT doc_id,page,page_sha,chars FROM pages ORDER BY doc_id,page"))
    out=[];held=0;gaps=0
    for doc,page,digest,length in page_meta:
        rr=grouped[(doc,page)];buf=[" "]*length;seen=bytearray(length);prefix=None;ok=bool(rr)
        for r in rr:
            m=re.fullmatch(r"(.*?p\d+:)(\d+)-(\d+)",r.locator);assert m
            lo,hi=int(m[2]),int(m[3]);assert 0<=lo<hi<=length and hi-lo==len(r.text)
            if prefix is None:prefix=m[1]
            else:assert prefix==m[1]
            for pos,c in enumerate(r.text,lo):
                if seen[pos] and buf[pos]!=c:ok=False
                buf[pos]=c;seen[pos]=1
        text="".join(buf)
        if not ok or hashlib.sha256(text.encode()).hexdigest()!=digest:held+=1;continue
        gaps+=length-sum(seen)
        first=rr[0];out.append(Page(f"{doc}:{page}",doc,first.edition,prefix+f"0-{length}",first.title,text,first.url,page,first.doi,first.isbn))
    return out,held,gaps

def scoped_rank(query,rows):
    explicit=occurrences(query)
    if explicit:
        keys=candidates(explicit)
        authorized=[r for r in rows if set(keys)&evidence_keys(r.doi,r.isbn)]
        available=set().union(*(evidence_keys(r.doi,r.isbn) for r in authorized))
        selected=winner(explicit,available)
        rows=[r for r in authorized if selected in evidence_keys(r.doi,r.isbn)] if selected else []
    ordered=lexical(query,rows)
    if explicit and rows and not ordered:ordered=sorted(r.id for r in rows)
    return ordered

def page_windows(pages):
    out={}
    for r in pages:
        starts={0,max(0,len(r.text)-SIZE),*range(0,len(r.text),STRIDE)}
        for lo,hi in {aligned(r.text,x) for x in starts if x<=max(0,len(r.text)-SIZE)}:
            w=slice_evidence(r,lo,hi);out[w.id]=w
    return out

def rank_fused(q,pages,wins,by,pure=False):
    pr=scoped_rank(q,list(pages.values()));wr=scoped_rank(q,list(wins.values()))
    best={};wpage=[]
    for ident in wr:
        r=wins[ident];pid=f"{r.source}:{r.page}"
        if pid not in best:best[pid]=r;wpage.append(pid)
    if pure:result=[p for p in pr if p in best]
    else:
        totals=collections.defaultdict(float)
        for ranking in (pr,wpage):
            for k,p in enumerate(ranking,1):totals[p]+=1/(60+k)
        result=sorted((p for p in totals if p in best),key=lambda p:(-totals[p],p))
    return [best[p] for p in result[:TOP_K]]

def rank_nonoverlap(q,pages,wins):
    pr=scoped_rank(q,list(pages.values()));wr=scoped_rank(q,list(wins.values()))
    page_ranks={k:i for i,k in enumerate(pr,1)}
    scores={}
    for j,ident in enumerate(wr,1):
        r=wins[ident];pid=f"{r.source}:{r.page}"
        scores[ident]=1/(60+j)+(1/(60+page_ranks[pid]) if pid in page_ranks else 0)
    out=[];ranges=collections.defaultdict(list)
    for ident in sorted(scores,key=lambda k:(-scores[k],k)):
        x=wins[ident];m=re.fullmatch(r"(.*?p\d+:)(\d+)-(\d+)",x.locator);assert m
        lo,hi=int(m[2]),int(m[3]);key=(x.source,x.page)
        if any(max(0,min(hi,b)-max(lo,a))>min(hi-lo,b-a)/2 for a,b in ranges[key]):continue
        ranges[key].append((lo,hi));out.append(x)
        if len(out)>=TOP_K:break
    return out
def main(a):
    repo=OwnerCorpusRepository(a.index,a.index_sha)
    try:
        cap=repo.capability;all_rows=repo.visible(cap);by={r.id:r for r in all_rows}
        t=time.perf_counter();pages,held,gaps=reconstruct(repo,all_rows);assert len(pages)+held==714
        page_map={r.id:r for r in pages};wins=page_windows(pages);build=time.perf_counter()-t
        base=EvidenceService(repo,retrieval_mode="bm25")
        results=[]
        for c in cases(a,all_rows):
            target=set(c["targets"]);full=[norm(r.text) for r in all_rows if (r.source,r.page) in target]
            available=sum(any(norm(x) in v for v in full) for x in c["anchors"])
            for arm in ("baseline","page_rank_only","page_window_equal_rrf","page_window_nonoverlap_rrf"):
                t=time.perf_counter()
                items=[baseline_excerpt(x,c["q"]) for x in search(base,cap,c["q"],by)] if arm=="baseline" else (rank_nonoverlap(c["q"],page_map,wins) if arm=="page_window_nonoverlap_rrf" else rank_fused(c["q"],page_map,wins,by,pure=arm=="page_rank_only"))
                v=score(c,items,available);assert len(items)<=TOP_K and v["chars"]<=SIZE*FETCH_K
                results.append(dict(id=c["id"],group=c["group"],arm=arm,ms=round((time.perf_counter()-t)*1000,3),**v))
        for pure in (True,False):
            assert rank_fused("10.99999/no-page-found",page_map,wins,by,pure)==[]
            assert all(r.doi=="10.1002/9781119693123" for r in rank_fused("10.1002/9781119693123",page_map,wins,by,pure))
        assert rank_nonoverlap("10.99999/no-page-found",page_map,wins)==[]
        assert all(r.doi=="10.1002/9781119693123" for r in rank_nonoverlap("10.1002/9781119693123",page_map,wins))
        summary={}
        for group in sorted({r["group"] for r in results}):
            summary[group]={}
            for arm in ("baseline","page_rank_only","page_window_equal_rrf","page_window_nonoverlap_rrf"):
                rr=[r for r in results if r["group"]==group and r["arm"]==arm]
                summary[group][arm]=dict(n=len(rr),any_page=sum(r["any_page"] for r in rr),complete_pages=sum(r["complete_pages"] for r in rr),target_pages=sum(r["fetched_pages"] for r in rr),anchors=sum(r["anchors_fetched"] for r in rr),complete_anchors=sum(r["all_anchors"] for r in rr),median_ms=round(statistics.median(r["ms"] for r in rr),3))
        paired={}
        for arm in ("page_rank_only","page_window_equal_rrf","page_window_nonoverlap_rrf"):
            b={r["id"]:r for r in results if r["arm"]=="baseline"};v=[r for r in results if r["arm"]==arm]
            paired[arm]={k:{"wins":sum(r[k]>b[r["id"]][k] for r in v),"losses":sum(r[k]<b[r["id"]][k] for r in v)} for k in ("fetched_pages","anchors_fetched")}
        result=dict(exact_pages_reconstructed=len(pages),held_pages=held,space_gap_chars_verified_by_page_digest=gaps,derived_windows=len(wins),build_seconds=round(build,3),questions=len(results)//4,top_k=TOP_K,fetch_k=FETCH_K,max_chars=SIZE,summary=summary,paired=paired,external_article_transfer=0,model_calls=0,semantic_correctness=None)
        a.output.mkdir(parents=True,exist_ok=False)
        (a.output/"Question-Level.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
        (a.output/"Observed.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
        print(json.dumps(result))
    finally:repo.revoke()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--index",type=Path,required=True);p.add_argument("--index-sha",required=True)
    for k in ("book","paper","natural","natural-pages","natural-identity","output"):p.add_argument("--"+k,type=Path,required=True)
    main(p.parse_args())