"""Build the exact previously audited local corpus into a separate owner-only SQLite index."""
import argparse,csv,io,json,logging,os,re,sqlite3,sys,time,unicodedata,collections,ctypes
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"backend"))
sys.path.insert(0,str(ROOT/"evaluation/mcp_local_paper_manual"))
import pypdf
import reviewed_manifest as profile
from app.evidence.owner_corpus import DDL,SCHEMA,PROFILE,digest,file_digest,evidence,span_ranges
logging.getLogger("pypdf").setLevel(logging.ERROR)

def ram():
    if os.name!="nt":return None
    class M(ctypes.Structure):
        _fields_=[("dwLength",ctypes.c_ulong),("dwMemoryLoad",ctypes.c_ulong)]+[(x,ctypes.c_ulonglong) for x in ("ullTotalPhys","ullAvailPhys","ullTotalPageFile","ullAvailPageFile","ullTotalVirtual","ullAvailVirtual","ullAvailExtendedVirtual")]
    v=M();v.dwLength=ctypes.sizeof(v)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(v)):return None
    return v.ullAvailPhys/2**30

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--audit",type=Path,required=True)
    p.add_argument("--papers",type=Path,required=True)
    p.add_argument("--book",type=Path,required=True)
    p.add_argument("--author-sidecar",type=Path,required=True)
    p.add_argument("--private-index",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True)
    a=p.parse_args();profile.require_runtime()
    assert a.private_index.is_absolute() and not a.private_index.exists()
    assert a.private_index.parent.is_dir() and a.report.is_dir()
    history=collections.defaultdict(list)
    for x in csv.DictReader(a.audit.open(encoding="utf-8-sig")):history[x["source_sha256"]].append(x)
    actual=collections.defaultdict(list)
    for f in sorted(a.papers.glob("*.pdf"))+[a.book]:
        if not f.is_file() or f.is_symlink():raise ValueError("Invalid approved local source")
        actual[file_digest(f)].append(f)
    if set(history)!=set(actual):raise ValueError("Source coverage differs from historical exact edition audit")
    authors=json.loads(a.author_sidecar.read_text(encoding="utf-8-sig"))
    result=[];starttime=time.perf_counter();min_ram=ram()
    completed=False
    stage=a.private_index.with_suffix(".building.sqlite")
    if stage.exists():raise ValueError("Previous incomplete index exists")
    try:
        with sqlite3.connect(stage) as con:
            con.execute("PRAGMA foreign_keys=ON")
            con.executescript(DDL)
            con.executemany("INSERT INTO meta VALUES (?,?)",[("schema",SCHEMA),("profile",PROFILE),("external_transfer","false")])
            for edition in sorted(history):
                free=ram()
                if free is not None:
                    min_ram=min(min_ram,free) if min_ram is not None else free
                    if free<3.5:raise MemoryError("Owner index RAM gate")
                hist=history[edition];doc=hist[0]["doc"];f=actual[edition][0]
                assert all(r["doc"]==doc for r in hist)
                expected_pages={int(r["page"]):int(r["chunks"]) for r in hist}
                raw=f.read_bytes();assert digest(raw)==edition
                pdf=pypdf.PdfReader(io.BytesIO(raw));n=len(pdf.pages)
                assert set(expected_pages)==set(range(1,n+1))
                am=authors.get(doc);verified_authors=am["authors"] if am and am["source_sha256"]==edition else []
                display=f.stem.replace("_"," ")[:240]
                doi=isbn=None
                if doc=="DOC-bf5f3ed8a4d9fed760e9":
                    assert edition=="bf5f3ed8a4d9fed760e9390183e635b8c33debf3c174266189dea0e05f8bde4d"
                    display="E-CARGO and Role-Based Collaboration"
                    doi="10.1002/9781119693123";isbn="9781119693062"
                con.execute("INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,1,0)",(doc,edition,f.name,display,n,json.dumps(verified_authors,ensure_ascii=True),doi,isbn))
                stats=dict(document_id=doc,edition_sha256=edition,filename=f.name,physical_pages=n,historical_chunks=sum(expected_pages.values()),bytes=len(raw),duplicate_files=len(actual[edition]),current_spans=0,text_pages=0,empty_pages=[],held_pages=[],noise_pages=[],external_transfer=False,metadata_authors_verified=bool(verified_authors),title_kind="verified book title" if doi else "local filename label")
                for page in range(1,n+1):
                    try:
                        text=profile.normalized_page(pdf,page)
                        noise=sum(c=="\ufffd" or unicodedata.category(c) in ("Cc","Co","Cs") for c in text)
                        status="text" if text.strip() else "empty"
                        con.execute("INSERT INTO pages VALUES (?,?,?,?,?,?,?)",(doc,page,digest(text.encode()),len(text),status,expected_pages[page],noise))
                        if status=="empty":
                            stats["empty_pages"].append(page);continue
                        stats["text_pages"]+=1
                        if noise:stats["noise_pages"].append(page)
                        for lo,hi in span_ranges(text):
                            span=text[lo:hi];ev=evidence(doc,edition,page,lo,hi,display,span,doi,isbn)
                            con.execute("INSERT INTO spans VALUES (?,?,?,?,?,?,?,0)",(ev.id,doc,page,lo,hi,span,digest(span.encode())))
                            stats["current_spans"]+=1
                    except (ValueError,UnicodeError,TypeError,IndexError) as ex:
                        # No raw parser exceptions or source text in receipts. Remove
                        # any partial page rows and mark the exact physical page HOLD.
                        prior=con.execute("SELECT COUNT(*) FROM spans WHERE doc_id=? AND page=?",(doc,page)).fetchone()[0]
                        con.execute("DELETE FROM spans WHERE doc_id=? AND page=?",(doc,page))
                        old=con.execute("SELECT status FROM pages WHERE doc_id=? AND page=?",(doc,page)).fetchone()
                        if old and old[0]=="text":stats["text_pages"]-=1
                        stats["current_spans"]-=prior
                        con.execute("DELETE FROM pages WHERE doc_id=? AND page=?",(doc,page))
                        con.execute("INSERT INTO pages VALUES (?,?,NULL,0,?,?,0)",(doc,page,"hold-"+type(ex).__name__,expected_pages[page]))
                        stats["held_pages"].append({"page":page,"reason":type(ex).__name__})
                con.commit();result.append(stats)
                print(f"owner local index {len(result)}/{len(history)} exact sources; {stats['physical_pages']} pages; {stats['current_spans']} current spans",flush=True)
                del pdf,raw
            assert con.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
            assert not list(con.execute("PRAGMA foreign_key_check"))
            counts=dict(documents=con.execute("SELECT COUNT(*) FROM documents").fetchone()[0],pages=con.execute("SELECT COUNT(*) FROM pages").fetchone()[0],spans=con.execute("SELECT COUNT(*) FROM spans").fetchone()[0],external_authorized=con.execute("SELECT COUNT(*) FROM spans WHERE external_transfer!=0").fetchone()[0])
            assert counts["documents"]==len(history) and counts["pages"]==sum(len(v) for v in history.values())
            assert counts["external_authorized"]==0
        completed=True
        con.close()
        os.replace(stage,a.private_index)
    except BaseException:
        # No broad delete; discard only own known temporary unfinished file.
        if "con" in locals():con.close()
        if not completed and stage.is_file():stage.unlink()
        raise
    observation=dict(schema=SCHEMA,profile=PROFILE,index_sha256=file_digest(a.private_index),index_bytes=a.private_index.stat().st_size,actual_pdf_files=sum(len(v) for v in actual.values()),actual_unique_sources=len(actual),historical_exact_match=len(history),historical_chunks=sum(x["historical_chunks"] for x in result),current_counts=counts,text_pages=sum(x["text_pages"] for x in result),empty_pages=sum(len(x["empty_pages"]) for x in result),held_pages=sum(len(x["held_pages"]) for x in result),noise_pages=sum(len(x["noise_pages"]) for x in result),source_bytes=sum(x["bytes"] for x in result),all_sources_with_indexed_text=sum(x["current_spans"]>0 for x in result),elapsed_seconds=round(time.perf_counter()-starttime,2),minimum_sampled_free_ram_gib=round(min_ram,3) if min_ram is not None else None,external_transfer=False,source_labels="filenames except exact independently verified book title; not publisher metadata for other papers",documents=result)
    (a.report/"Owner-Index-Observed.json").write_text(json.dumps(observation,indent=2,ensure_ascii=True),encoding="utf-8")
    print(json.dumps({k:v for k,v in observation.items() if k!="documents"}))
if __name__=="__main__":main()
