"""Frozen real owner-local retrieval diagnostic; no model or source export."""
from __future__ import annotations
import argparse,collections,json,math,re,statistics,sys,time,unicodedata
from pathlib import Path
from urllib.parse import quote
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/"backend"))
from app.evidence.owner_corpus import OwnerCorpusRepository
from app.evidence.owner_private_scope import excerpt as baseline_excerpt
from app.evidence.service import Evidence, EvidenceService
from app.evidence.identifiers import evidence_keys,validate_candidates

SIZE=520;STRIDE=260;TOP_K=5;FETCH_K=4
def tokens(s):return re.findall(r"[^\W_]+",s.casefold())
def norm(s):return "".join(c for c in unicodedata.normalize("NFKC",s).casefold() if c.isalnum())
def aligned(text,start):
    n=len(text)
    if n<=SIZE:return 0,n
    start=max(0,min(n-SIZE,start))
    while start>0 and not text[start-1].isspace():start-=1
    end=min(n,start+SIZE)
    if end<n and not text[end].isspace():
        j=end
        while j>start and not text[j-1].isspace():j-=1
        if j>start:end=j
    if end<=start:end=min(n,start+SIZE)
    return start,end
def slice_evidence(src,lo,hi):
    assert 0<=lo<hi<=len(src.text) and hi-lo<=SIZE
    m=re.fullmatch(r"(.*?p\d+:)(\d+)-(\d+)",src.locator);assert m and int(m[3])-int(m[2])==len(src.text)
    loc=f"{m[1]}{int(m[2])+lo}-{int(m[2])+hi}"
    url="https://doi.org/"+quote(src.doi,safe="/.:()-_") if src.doi else src.url
    return Evidence(src.source,src.edition,loc,src.title,src.text[lo:hi],url,src.page,src.doi,src.isbn)
def weighted_excerpt(src,query,dfs,n):
    """Generic IDF-weighted unique-query-term coverage, aligned exact window."""
    text=src.text;terms={t for t in tokens(query) if len(t)>=3}
    idf={t:math.log1p((n-dfs.get(t,0)+.5)/(dfs.get(t,0)+.5)) for t in terms}
    hits=[m.start() for m in re.finditer(r"[^\W_]+",text) if m.group().casefold() in terms]
    starts={0,max(0,len(text)-SIZE),*[i-SIZE//3 for i in hits]}
    starts.update(m.end() for m in re.finditer(r"[.!?][ \t\n]+",text))
    options={aligned(text,x) for x in starts}
    def score(pair):
        lo,hi=pair;freq=collections.Counter(tokens(text[lo:hi]));covered=set(freq)&terms
        return (sum(idf[t] for t in covered),sum(idf[t]*min(2,freq[t]) for t in covered),-(hi-lo),-lo)
    return slice_evidence(src,*max(options,key=score))

class WindowRepository:
    """Private in-memory exact windows. No grants or service exposure."""
    def __init__(self,rows,cap):self.rows=rows;self.cap=cap
    def visible(self,principal,*,doi=None,isbn=None,item_id=None,identifiers=None):
        if principal is not self.cap:return ()
        validate_candidates(identifiers)
        if identifiers is not None and any(x is not None for x in (doi,isbn,item_id)):raise ValueError("Mixed scope")
        return tuple(r for r in self.rows if (item_id is None or r.id==item_id) and (doi is None or r.doi==doi) and (isbn is None or r.isbn==isbn) and (identifiers is None or bool(set(identifiers)&evidence_keys(r.doi,r.isbn))))

def all_windows(rows):
    out={}
    for r in rows:
        starts={0,max(0,len(r.text)-SIZE),*range(0,len(r.text),STRIDE)}
        for lo,hi in {aligned(r.text,x) for x in starts if x<=max(0,len(r.text)-SIZE)}:
            w=slice_evidence(r,lo,hi);out[w.id]=w
    return out

def cases(a,rows):
    editions={(r.source,r.edition) for r in rows}
    book=json.loads(a.book.read_text(encoding="utf-8-sig"))["cases"]
    paper=json.loads(a.paper.read_text(encoding="utf-8-sig"))
    cases=[]
    for b in book:
        assert b["verified"] and all((r["document_id"],r["source_sha256"]) in editions for r in b["targets"])
        cases.append(dict(id=b["id"],group="book_frozen",q=b["q"],targets=[(r["document_id"],r["pdf_page"]) for r in b["targets"]],anchors=[]))
    for x in paper:
        assert all(x["pdf_anchor_match"]) and all(x["db_anchor_match"]) and (x["doc"],x["source_sha"]) in editions
        cases.append(dict(id=x["id"],group="paper_anchor_frozen",q=x["q"],targets=[(x["doc"],x["page"])],anchors=x["anchors"]))
    locked=json.loads(a.natural.read_text(encoding="utf-8-sig"))
    pages=json.loads(a.natural_pages.read_text(encoding="utf-8-sig"))
    identity=json.loads(a.natural_identity.read_text(encoding="utf-8-sig"))
    assert len(identity)==1
    doc,meta=next(iter(identity.items()));assert (doc,meta["sha"]) in editions
    for x in locked:
        if not pages.get(x["id"]):continue
        cases.append(dict(id=x["id"],group="other_frozen_book_page",q=x["q"],targets=[(doc,p) for p in pages[x["id"]]],anchors=[]))
    assert len({x["id"] for x in cases})==len(cases)
    return cases

def score(case,items,available):
    targets=set(case["targets"]);pages={(r.source,r.page) for r in items[:FETCH_K]}
    relevant=[norm(r.text) for r in items[:FETCH_K] if (r.source,r.page) in targets]
    anchors=[norm(x) for x in case["anchors"]]
    anchor_count=sum(any(x in s for s in relevant) for x in anchors)
    return dict(target_pages=len(targets),fetched_pages=len(targets&pages),any_page=bool(targets&pages),complete_pages=targets<=pages,
                anchor_total=len(anchors),anchor_available=available,anchors_fetched=anchor_count,
                all_anchors=bool(anchors) and anchor_count==len(anchors),chars=sum(len(r.text) for r in items[:FETCH_K]))
def search(service,cap,q,by):
    ids=[x["id"] for x in service.search(cap,q)["results"]]
    assert len(ids)<=TOP_K
    return [by[i] for i in ids]
def main(a):
    repo=OwnerCorpusRepository(a.index,a.index_sha)
    try:
        cap=repo.capability;rows=repo.visible(cap);by={x.id:x for x in rows}
        assert len(rows)==1650
        assert len({x.source for x in rows})==26
        start=time.perf_counter();dfs=collections.Counter(t for r in rows for t in set(tokens(r.text)))
        windows=all_windows(rows);build=time.perf_counter()-start
        winrepo=WindowRepository(tuple(windows.values()),cap)
        base=EvidenceService(repo,retrieval_mode="bm25");direct=EvidenceService(winrepo,retrieval_mode="bm25")
        qcases=cases(a,rows)
        results=[]
        for c in qcases:
            target=set(c["targets"])
            full=[norm(r.text) for r in rows if (r.source,r.page) in target]
            available=sum(any(norm(x) in v for v in full) for x in c["anchors"])
            t=time.perf_counter();rank=search(base,cap,c["q"],by);common=(time.perf_counter()-t)*1000
            for arm in ("baseline","weighted_clip","window_first"):
                t=time.perf_counter()
                if arm=="baseline":items=[baseline_excerpt(x,c["q"]) for x in rank]
                elif arm=="weighted_clip":items=[weighted_excerpt(x,c["q"],dfs,len(rows)) for x in rank]
                else:items=search(direct,cap,c["q"],windows)
                assert len(items)<=TOP_K and all(len(x.text)<=SIZE for x in items)
                v=score(c,items,available)
                assert v["chars"]<=SIZE*FETCH_K
                ms=(time.perf_counter()-t)*1000+(common if arm!="window_first" else 0)
                results.append(dict(id=c["id"],group=c["group"],arm=arm,ms=round(ms,3),**v))
        controls={}
        for name,service,allowed in [("baseline",base,by),("window_first",direct,windows)]:
            no=search(service,cap,"10.99999/nonexistent-fixture",allowed)
            book=search(service,cap,"10.1002/9781119693123",allowed)
            assert no==[] and book and all(x.doi=="10.1002/9781119693123" for x in book)
            assert service.search(None,"role assignment")=={"results":[]}
            controls[name]=True
        summary={}
        for group in sorted({r["group"] for r in results}):
            summary[group]={}
            for arm in ("baseline","weighted_clip","window_first"):
                rr=[r for r in results if r["group"]==group and r["arm"]==arm]
                summary[group][arm]=dict(n=len(rr),any_page=sum(r["any_page"] for r in rr),complete_pages=sum(r["complete_pages"] for r in rr),
                    target_pages=sum(r["fetched_pages"] for r in rr),anchors=sum(r["anchors_fetched"] for r in rr),
                    complete_anchors=sum(r["all_anchors"] for r in rr),available_anchors=sum(r["anchor_available"] for r in rr),
                    median_ms=round(statistics.median(r["ms"] for r in rr),3))
        paired={}
        for arm in ("weighted_clip","window_first"):
            b={r["id"]:r for r in results if r["arm"]=="baseline"};v=[r for r in results if r["arm"]==arm]
            paired[arm]={k:{"wins":sum(r[k]>b[r["id"]][k] for r in v),"losses":sum(r[k]<b[r["id"]][k] for r in v)} for k in ("fetched_pages","anchors_fetched")}
        out=dict(corpus_sources=26,spans=len(rows),derived_windows=len(windows),build_seconds=round(build,3),questions=len(qcases),fixed_k=TOP_K,fixed_fetch_k=FETCH_K,window_chars=SIZE,summary=summary,paired=paired,controls=controls,model_calls=0,external_article_transfer=0,semantic_correctness=None)
        a.output.mkdir(parents=True,exist_ok=False)
        (a.output/"Question-Level.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
        (a.output/"Observed.json").write_text(json.dumps(out,indent=2),encoding="utf-8")
        print(json.dumps(out))
    finally:repo.revoke()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--index",type=Path,required=True);p.add_argument("--index-sha",required=True)
    for k in ("book","paper","natural","natural-pages","natural-identity","output"):p.add_argument("--"+k,type=Path,required=True)
    main(p.parse_args())