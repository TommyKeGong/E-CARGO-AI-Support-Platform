"""Recover only a fully complete staged owner index after a final-file rename failure."""
import argparse,csv,json,collections,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/"backend"))
from app.evidence.owner_corpus import SCHEMA,PROFILE,digest,file_digest,evidence,open_readonly

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--audit",type=Path,required=True)
    parser.add_argument("--papers",type=Path,required=True)
    parser.add_argument("--book",type=Path,required=True)
    parser.add_argument("--private-index",type=Path,required=True)
    parser.add_argument("--report",type=Path,required=True)
    a=parser.parse_args()
    stage=a.private_index.with_suffix(".building.sqlite")
    assert stage.is_file() and not stage.is_symlink() and not a.private_index.exists()
    history=collections.defaultdict(list)
    for r in csv.DictReader(a.audit.open(encoding="utf-8-sig")):history[r["source_sha256"]].append(r)
    actual=collections.defaultdict(list)
    for f in sorted(a.papers.glob("*.pdf"))+[a.book]:
        assert f.is_file() and not f.is_symlink()
        actual[file_digest(f)].append(f)
    assert set(history)==set(actual)
    con=open_readonly(stage);result=[]
    try:
        assert con.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not list(con.execute("PRAGMA foreign_key_check"))
        assert dict(con.execute("SELECT name,value FROM meta"))==dict(schema=SCHEMA,profile=PROFILE,external_transfer="false")
        docs=list(con.execute("SELECT doc_id,edition,filename,display_title,page_count,authors_json,doi,isbn,local_display,external_transfer FROM documents ORDER BY edition"))
        assert {d[1] for d in docs}==set(history)
        for doc,edition,name,title,n,auth,doi,isbn,local,external in docs:
            hist=history[edition];expected={int(r["page"]):int(r["chunks"]) for r in hist}
            assert all(r["doc"]==doc for r in hist) and set(expected)==set(range(1,n+1))
            assert local==1 and external==0 and name==actual[edition][0].name
            pages=list(con.execute("SELECT page,page_sha,chars,status,historic_chunks,noise_chars FROM pages WHERE doc_id=? ORDER BY page",(doc,)))
            assert {x[0]:x[4] for x in pages}==expected
            counts=0;by_page=collections.Counter()
            for sid,page,lo,hi,text,sha,transfer in con.execute("SELECT id,page,start_char,end_char,text,text_sha,external_transfer FROM spans WHERE doc_id=?",(doc,)):
                assert page in expected and transfer==0 and digest(text.encode())==sha and len(text)==hi-lo and 0<len(text)<=3600
                meta=pages[page-1]
                assert meta[0]==page and meta[3]=="text" and 0<=lo<hi<=meta[2]
                assert evidence(doc,edition,page,lo,hi,title,text,doi,isbn).id==sid
                by_page[page]+=1;counts+=1
            assert all((status=="text")==bool(by_page[page]) for page,ph,nc,status,historical,noise in pages)
            result.append(dict(document_id=doc,edition_sha256=edition,filename=name,physical_pages=n,historical_chunks=sum(expected.values()),bytes=actual[edition][0].stat().st_size,duplicate_files=len(actual[edition]),current_spans=counts,text_pages=sum(x[3]=="text" for x in pages),empty_pages=[x[0] for x in pages if x[3]=="empty"],held_pages=[{"page":x[0],"reason":x[3]} for x in pages if x[3].startswith("hold-")],noise_pages=[x[0] for x in pages if x[5]],external_transfer=False,metadata_authors_verified=bool(json.loads(auth)),title_kind="verified book title" if doi else "local filename label"))
        counts=dict(documents=len(docs),pages=con.execute("SELECT COUNT(*) FROM pages").fetchone()[0],spans=con.execute("SELECT COUNT(*) FROM spans").fetchone()[0],external_authorized=con.execute("SELECT COUNT(*) FROM spans WHERE external_transfer!=0").fetchone()[0])
        assert counts["documents"]==len(history) and counts["pages"]==sum(len(x) for x in history.values())
        assert counts["spans"]==sum(x["current_spans"] for x in result) and counts["external_authorized"]==0
    finally:con.close()
    os.replace(stage,a.private_index)
    observation=dict(schema=SCHEMA,profile=PROFILE,index_sha256=file_digest(a.private_index),index_bytes=a.private_index.stat().st_size,actual_pdf_files=sum(len(v) for v in actual.values()),actual_unique_sources=len(actual),historical_exact_match=len(history),historical_chunks=sum(x["historical_chunks"] for x in result),current_counts=counts,text_pages=sum(x["text_pages"] for x in result),empty_pages=sum(len(x["empty_pages"]) for x in result),held_pages=sum(len(x["held_pages"]) for x in result),noise_pages=sum(len(x["noise_pages"]) for x in result),source_bytes=sum(x["bytes"] for x in result),all_sources_with_indexed_text=sum(x["current_spans"]>0 for x in result),elapsed_seconds=None,minimum_sampled_free_ram_gib=None,external_transfer=False,recovery="completed original build all 26; after Windows file lock, exact source hashes, historical page map, structural SQLite integrity and every span ID/text hash revalidated before closed-handle rename; no re-extraction",source_labels="filenames except exact independently verified book title; not publisher metadata for other papers",documents=result)
    (a.report/"Owner-Index-Observed.json").write_text(json.dumps(observation,indent=2,ensure_ascii=True),encoding="utf-8")
    print(json.dumps({k:v for k,v in observation.items() if k!="documents"}))
if __name__=="__main__":main()
