"""Disposable synthetic-only native PG/MCP capacity benchmark."""
from __future__ import annotations
import argparse, asyncio, hashlib, json, math, multiprocessing as mp, os, resource, secrets, sys, time
from pathlib import Path
from statistics import median
from sqlalchemy import create_engine, insert, update, delete, text
from app.models import Base
from app.evidence.service import Evidence, EvidenceService, Release, MemoryRepository
from app.evidence.sql_repository import SQLRepository, manifest_metadata, exports, grants, chunks, papers
from mcp import Client
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_pgvector_smoke"))
from run import private_cluster, wire
from candidate import SQLCandidate, create_projection, index_principal, projection

PROTOCOL=json.loads(Path(__file__).with_name("protocol.json").read_text())
SIZES=PROTOCOL["sizes"]

def fill(owner):
    Base.metadata.create_all(owner)
    manifest_metadata.create_all(owner)
    create_projection(owner)
    all_items={}; p=[]; c=[]; x=[]; g=[]
    specs=[(f"row{i:04}",i,"allowed") for i in range(2001)]
    specs += [(f"special{i}",i,kind) for i,kind in enumerate(("other","withdrawn","stale","partial_denied"))]
    # Rows are deterministic but physically interleaved with denied rows.
    specs=sorted(specs,key=lambda v:hashlib.sha256(v[0].encode()).hexdigest())
    for key,i,kind in specs:
        digest=hashlib.sha256(key.encode()).hexdigest()
        if kind=="allowed":
            passage=("alpha beta " if i%3==0 else "delta " if i%3==1 else "common repeated ")
            passage+=("rare invariant " if i%101==0 else "")
            passage+=("Straße café 中文 " if i%29==0 else "")
            passage+=("common "*(i%13+1)) + f" row {i}." + (" synthetic neutral prose."*(i%12))
        else:
            passage="HIDDEN_SENTINEL alpha beta rare invariant "*10
        title=f"Invented fixture {i%23}"
        doi=f"10.5555/source{i%19}" if kind=="allowed" else "10.5555/hidden"
        isbn="9781234567890" if i%17==0 and kind=="allowed" else None
        item=Evidence(key,"synthetic-v1","p1",title,passage,f"https://example.invalid/{key}",1,doi,isbn,
                      "Invented synthetic fixture","https://example.invalid/license")
        all_items[key]=item
        p.append(dict(document_id=key,title=title,source_filename=key+".test",content_hash=digest,page_count=1))
        c.append(dict(chunk_id=key,document_id=key,chunk_index=0,chunk_text="HIDDEN_PREFIX "+passage+" HIDDEN_SUFFIX" if kind=="allowed" and i%23==0 else passage,pdf_page_index=0,pdf_page_number=1))
        x.append(dict(item_id=item.id,document_id=key,document_hash="f"*64 if kind=="stale" else digest,
                      chunk_id=key,start_char=14 if kind=="allowed" and i%23==0 else 0,char_count=len(passage),
                      source_key=key,edition=item.edition,locator=item.locator,title=title,canonical_url=item.url,
                      doi=doi,isbn=isbn,attribution=item.attribution,license_url=item.license_url,
                      external_transfer=kind not in ("withdrawn","partial_denied")))
        if kind=="allowed":
            g.extend(dict(principal=f"p{size}",item_id=item.id) for size in SIZES if i<size)
        elif kind=="other":
            g.append(dict(principal="other",item_id=item.id))
        else:
            g.extend(dict(principal=f"p{size}",item_id=item.id) for size in SIZES)
    with owner.begin() as conn:
        for table,rows in ((papers,p),(chunks,c),(exports,x),(grants,g)):
            conn.execute(insert(table),rows)
    index_principal(owner,"p2001")
    index_principal(owner,"other")
    return all_items

def worker(url,mode,principal,pipe):
    eng=create_engine(url,pool_size=2,max_overflow=0)
    try:
        with eng.connect() as conn:
            role=conn.execute(text("SELECT current_user, rolsuper,rolcreatedb,rolcreaterole FROM pg_roles WHERE rolname=current_user")).one()
            assert tuple(role)==("capacity_reader",False,False,False)
            assert not conn.scalar(text("SELECT has_table_privilege(current_user,'capacity_terms','INSERT')"))
        service=SQLCandidate(eng) if mode=="sql3000" else EvidenceService(SQLRepository(eng,max_visible=int(mode[3:])),retrieval_mode="bm25")
        with wire(service,principal) as endpoint:
            pipe.send(("ready",endpoint))
            assert pipe.recv()=="stop"
        pipe.send(("rss_kib",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
    finally:
        eng.dispose()

def percentile(xs,p):
    return round(sorted(xs)[math.ceil(len(xs)*p)-1],3) if xs else None

async def measure(url,mode,principal,oracle,owner,items,quick=False):
    ctx=mp.get_context("spawn")
    parent,child=ctx.Pipe()
    proc=ctx.Process(target=worker,args=(url,mode,principal,child))
    proc.start(); child.close()
    if not parent.poll(25): proc.terminate(); proc.join(); raise RuntimeError("worker startup")
    _,endpoint=parent.recv()
    rows=[]; checks={}
    try:
        async with Client(endpoint,read_timeout_seconds=15) as client:
            async def invoke(method,args):
                start=time.perf_counter()
                try:
                    result=await client.call_tool(method,args)
                    status="error" if result.is_error else "ok"
                    content=result.structured_content if status=="ok" else None
                    # Never persist result text or error content.
                    assert "HIDDEN_SENTINEL" not in str(content) and "HIDDEN_PREFIX" not in str(content) and "HIDDEN_SUFFIX" not in str(content)
                    return status,content,1000*(time.perf_counter()-start)
                except TimeoutError:
                    return "timeout",None,1000*(time.perf_counter()-start)
            passes=1 if quick else 6
            for iteration in range(passes):
                for query in PROTOCOL["queries"]:
                    status,content,ms=await invoke("search",{"query":query})
                    expected=oracle.search(principal,query)
                    equal=status=="ok" and expected==content
                    if iteration or quick: rows.append(dict(query=query,status=status,ms=round(ms,3),exact=equal))
            async def check(name,method,args,expected=None,status_expected="ok"):
                status,content,_=await invoke(method,args)
                checks[name]=status==status_expected and (status_expected!="ok" or expected is None or content==expected)
            await check("unknown_doi","search",{"query":"10.5555/hidden"}, {"results":[]})
            await check("unknown_id","fetch",{"id":"ev1_"+"f"*64},status_expected="error")
            for key in ("special0","special1","special2","special3"):
                await check("deny_"+key,"fetch",{"id":items[key].id},status_expected="error")
            await check("partial_exact","fetch",{"id":items["row0000"].id},items["row0000"].document())
            await check("overlong","search",{"query":"a"*513},status_expected="error")
            await check("whitespace","search",{"query":" "},status_expected="error")
            await check("no_hit","search",{"query":"unmatchedxyz"}, {"results":[]},
                        status_expected="error" if mode!="sql3000" and int(principal[1:])>int(mode[3:]) else "ok")
            with owner.begin() as conn:
                conn.execute(update(exports).where(exports.c.item_id==items["row0000"].id).values(external_transfer=False))
            try:
                await check("revoked","fetch",{"id":items["row0000"].id},status_expected="error")
                status,content,_=await invoke("search",{"query":"10.5555/source0"})
                checks["revoked_search"]=status=="ok" and items["row0000"].id not in [r["id"] for r in content["results"]]
            finally:
                with owner.begin() as conn:
                    conn.execute(update(exports).where(exports.c.item_id==items["row0000"].id).values(external_transfer=True))
            if mode=="sql3000":
                with owner.begin() as conn:
                    conn.execute(update(chunks).where(chunks.c.chunk_id=="row0000").values(chunk_text="x" * (len(items["row0000"].text)+28)))
                try:
                    await check("modified_slice_fetch","fetch",{"id":items["row0000"].id},status_expected="error")
                    await check("modified_slice_search","search",{"query":"10.5555/source0"},status_expected="error")
                finally:
                    with owner.begin() as conn:
                        conn.execute(update(chunks).where(chunks.c.chunk_id=="row0000").values(chunk_text="HIDDEN_PREFIX "+items["row0000"].text+" HIDDEN_SUFFIX"))
                await check("id_scope","search",{"query":items["row0000"].id},{"results":[items["row0000"].listing()]})
                await check("unknown_id_scope","search",{"query":"ev1_"+"f"*64},{"results":[]})
    finally:
        parent.send("stop")
        rss=parent.recv()[1] if parent.poll(20) else None
        proc.join(20)
        if proc.is_alive(): proc.terminate();proc.join()
    good=[r["ms"] for r in rows if r["status"]=="ok"]; failed=[r["ms"] for r in rows if r["status"]!="ok"]
    return dict(size=int(principal[1:]),mode=mode,measured=len(rows),success=len(good),failures=len(failed),
                timeouts=sum(r["status"]=="timeout" for r in rows), exact=sum(r["exact"] for r in rows),worker_peak_rss_kib=rss,
                successful_ms=dict(p50=round(median(good),3) if good else None,p95=percentile(good,.95)),
                failed_ms=dict(p50=round(median(failed),3) if failed else None,p95=percentile(failed,.95)),checks=checks,rows=rows)

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--pg-bin",type=Path,required=True);ap.add_argument("--scratch",type=Path,required=True);ap.add_argument("--output",type=Path,required=True);ap.add_argument("--quick",action="store_true")
    args=ap.parse_args()
    assert os.environ.get("PYTHONHASHSEED")=="0"
    with private_cluster(args.pg_bin,args.scratch) as owner:
        items=fill(owner)
        pw=secrets.token_hex(24)
        with owner.begin() as conn:
            conn.exec_driver_sql(f"CREATE ROLE capacity_reader LOGIN PASSWORD '{pw}' NOSUPERUSER NOCREATEDB NOCREATEROLE")
            conn.exec_driver_sql("GRANT SELECT ON papers,paper_chunks,mcp_evidence_releases,mcp_evidence_grants,capacity_terms TO capacity_reader")
            info=dict(pg=conn.scalar(text("SHOW server_version")),pgvector=conn.scalar(text("SELECT extversion FROM pg_extension WHERE extname='vector'")))
        url=owner.url.set(username="capacity_reader",password=pw)
        results=[]
        for size in SIZES[:1] if args.quick else SIZES:
            principal=f"p{size}"
            oracle=EvidenceService(MemoryRepository(tuple(Release(items[f"row{i:04}"],frozenset([principal]),True) for i in range(size))),retrieval_mode="bm25")
            for mode in ("cap500","cap2000","sql3000"):
                result=asyncio.run(measure(url,mode,principal,oracle,owner,items,args.quick))
                results.append(result)
                print({k:v for k,v in result.items() if k!="rows"},flush=True)
        # Empty grants and no login are direct checks with actual restricted-role SQL.
        reader=create_engine(url)
        svc=SQLCandidate(reader)
        empty=svc.search("nobody","alpha")=={"results":[]} and svc.search(None,"alpha")=={"results":[]}
        reader.dispose()
        args.output.write_text(json.dumps(dict(info=info,synthetic=True,empty_grants_and_principal=empty,results=results),indent=2))
if __name__=="__main__": main()
