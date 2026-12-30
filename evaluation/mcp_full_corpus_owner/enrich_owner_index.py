"""Local-only copy-on-write bibliography and OCR repair for an owner corpus.

Existing source bytes and v1 index are read-only. No broadening of external rights.
Windows OCR is optional, explicit, and only for an exact known source whose
current text failed extraction. Its offsets remain labeled OCR-derived.
"""
import argparse,asyncio,tempfile,hashlib,sqlite3,sys,json,os,re,time,unicodedata
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"backend"))
from app.evidence.owner_corpus import (SCHEMA,PROFILE,SCHEMA_V2,PROFILE_V2,OCR_PROFILE,
                                       evidence,digest,file_digest,span_ranges,open_readonly)

def norm(s):
    return "".join(c for ch in s for c in unicodedata.normalize("NFKC",ch).casefold() if c.isalnum())

def normalized(s):
    return " ".join(unicodedata.normalize("NFKC",re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])","",s)).split())

async def repair_ocr(source,record,target):
    # These are separately installed public packages; no runtime network call.
    sys.path.insert(0,str(target/"isolated-target"))
    sys.path.insert(0,str(target/"WinRT/target"))
    import pymupdf
    from winrt.windows.storage import StorageFile,FileAccessMode
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.globalization import Language
    import winrt.windows.storage.streams
    assert pymupdf.__version__=="2.3"
    assert file_digest(source)==record["local_source_sha"]
    engine=OcrEngine.try_create_from_language(Language("en-US"))
    assert engine is not None
    texts={};receipts=[]
    with tempfile.TemporaryDirectory(prefix="ecargo private serial OCR ") as tmp:
        image=Path(tmp)/"page.png"
        with pymupdf.open(source) as doc:
            for i,page in enumerate(doc):
                pix=page.get_pixmap(matrix=pymupdf.Matrix(3,3),alpha=False)
                pix.save(image);width,height=pix.width,pix.height;del pix
                file=await StorageFile.get_file_from_path_async(str(image))
                stream=await file.open_async(FileAccessMode.READ)
                try:
                    decoder=await BitmapDecoder.create_async(stream)
                    bitmap=await decoder.get_software_bitmap_async()
                    try:
                        result=await engine.recognize_async(bitmap)
                        raw=result.text;text=normalized(raw)
                    finally:bitmap.close()
                finally:stream.close()
                # Remove temporary image at each page; no raw source text output.
                image.unlink()
                alpha=sum(c.isalpha() for c in text)
                ratio=alpha/max(1,len(text))
                if alpha<100 or ratio<.5:
                    raise ValueError("OCR quality gate not met for every physical page")
                texts[i+1]=text
                receipts.append(dict(page=i+1,chars=len(text),alpha_ratio=round(ratio,4),sha256=digest(text.encode()),width=width,height=height,profile=OCR_PROFILE))
    assert norm(record["title"]) in norm(texts[1])
    assert all(norm(a["family"]) in norm(texts[1]) for a in record["authors"] if a["family"])
    return texts,receipts

def metadata_identity(row,doc):
    assert row["local_source_sha"]==doc[1] and row["metadata_verified"]
    return bool(row.get("local_title_exact_normalized") or (row.get("local_doi_visible") and row.get("local_title_token_fraction")==1.0 and row.get("local_author_family_present")==row.get("local_author_family_total")>0))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--base-index",type=Path,required=True);p.add_argument("--base-report",type=Path,required=True)
    p.add_argument("--bibliography",type=Path,required=True);p.add_argument("--ocr-source",type=Path,required=True)
    p.add_argument("--ocr-doc-id",required=True);p.add_argument("--alternate-parser-directory",type=Path,required=True)
    p.add_argument("--new-index",type=Path,required=True);p.add_argument("--report",type=Path,required=True)
    a=p.parse_args();assert not a.new_index.exists()
    base=json.loads((a.base_report/"Owner-Index-Observed.json").read_bytes());assert file_digest(a.base_index)==base["index_sha256"]
    review={r["document_id"]:r for r in json.loads(a.bibliography.read_bytes())}
    ocr_record=review[a.ocr_doc_id];assert ocr_record["metadata_verified"] and file_digest(a.ocr_source)==ocr_record["local_source_sha"]
    start=time.perf_counter()
    texts,ocr_receipts=asyncio.run(repair_ocr(a.ocr_source,ocr_record,a.alternate_parser_directory))
    stage=a.new_index.with_suffix(".building.sqlite");assert not stage.exists()
    source=open_readonly(a.base_index);dest=sqlite3.connect(stage)
    source.backup(dest);source.close()
    result=[]
    try:
        dest.execute("PRAGMA foreign_keys=ON")
        assert dict(dest.execute("SELECT name,value FROM meta"))==dict(schema=SCHEMA,profile=PROFILE,external_transfer="false")
        dest.execute("UPDATE meta SET value=? WHERE name='schema'",(SCHEMA_V2,))
        dest.execute("UPDATE meta SET value=? WHERE name='profile'",(PROFILE_V2,))
        dest.execute("ALTER TABLE documents ADD COLUMN bibliography_status TEXT NOT NULL DEFAULT 'unverified'")
        dest.execute("ALTER TABLE documents ADD COLUMN publication_url TEXT")
        dest.execute("ALTER TABLE documents ADD COLUMN rights_review TEXT NOT NULL DEFAULT 'HOLD'")
        dest.execute(f"ALTER TABLE pages ADD COLUMN extraction_profile TEXT NOT NULL DEFAULT '{PROFILE}'")
        dest.execute(f"ALTER TABLE spans ADD COLUMN extraction_profile TEXT NOT NULL DEFAULT '{PROFILE}'")
        docs=list(dest.execute("SELECT doc_id,edition,display_title,doi,isbn,page_count FROM documents ORDER BY doc_id"))
        assert {r[0] for r in docs}==set(review)
        for doc in docs:
            did,edition,old_title,old_doi,isbn,n=doc;row=review[did]
            accepted=metadata_identity(row,doc) or did==a.ocr_doc_id
            if not accepted:raise ValueError("Bibliographic work identity still unverified")
            title=row["title"][:240];doi=row["doi"]
            assert title and doi and edition==row["local_source_sha"]
            status="ocr-title-authors-work-match-version-unknown" if did==a.ocr_doc_id else "verified-work-metadata"
            dest.execute("UPDATE documents SET display_title=?,doi=?,authors_json=?,bibliography_status=?,publication_url=?,rights_review=? WHERE doc_id=?",(title,doi,json.dumps(row["authors"]),status,row["public_doi_url"],row["review_status"],did))
            old=list(dest.execute("SELECT id,page,start_char,end_char,text,text_sha FROM spans WHERE doc_id=?",(did,)))
            if did==a.ocr_doc_id:
                assert len(texts)==n
                dest.execute("DELETE FROM spans WHERE doc_id=?",(did,))
                new_count=0
                for page,text in texts.items():
                    noise=sum(c=="\ufffd" or unicodedata.category(c) in ("Cc","Co","Cs") for c in text)
                    dest.execute("UPDATE pages SET page_sha=?,chars=?,status='text',noise_chars=?,extraction_profile=? WHERE doc_id=? AND page=?",(digest(text.encode()),len(text),noise,OCR_PROFILE,did,page))
                    for lo,hi in span_ranges(text):
                        span=text[lo:hi];ev=evidence(did,edition,page,lo,hi,title,span,doi,isbn,OCR_PROFILE)
                        dest.execute("INSERT INTO spans VALUES (?,?,?,?,?,?,?,0,?)",(ev.id,did,page,lo,hi,span,digest(span.encode()),OCR_PROFILE));new_count+=1
                result.append(dict(document_id=did,work_doi=doi,bibliography_status=status,old_spans=len(old),new_spans=new_count,unchanged_text_spans=0,extraction_profile=OCR_PROFILE))
            else:
                for sid,page,lo,hi,text,sha in old:
                    assert digest(text.encode())==sha
                    ev=evidence(did,edition,page,lo,hi,title,text,doi,isbn,PROFILE)
                    dest.execute("UPDATE spans SET id=? WHERE id=?",(ev.id,sid))
                result.append(dict(document_id=did,work_doi=doi,bibliography_status=status,old_spans=len(old),new_spans=len(old),unchanged_text_spans=len(old),extraction_profile=PROFILE))
        dest.commit()
        assert dest.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and not list(dest.execute("PRAGMA foreign_key_check"))
        counts=dict(documents=dest.execute("SELECT COUNT(*) FROM documents").fetchone()[0],pages=dest.execute("SELECT COUNT(*) FROM pages").fetchone()[0],spans=dest.execute("SELECT COUNT(*) FROM spans").fetchone()[0],external_authorized=dest.execute("SELECT COUNT(*) FROM spans WHERE external_transfer!=0").fetchone()[0])
        assert counts["documents"]==26 and counts["pages"]==714 and counts["external_authorized"]==0
    finally:dest.close()
    os.replace(stage,a.new_index)
    # New snapshot only. Do not overwrite base, external grants or original docs.
    assert file_digest(a.base_index)==base["index_sha256"]
    observed=dict(schema=SCHEMA_V2,profile=PROFILE_V2,index_sha256=file_digest(a.new_index),index_bytes=a.new_index.stat().st_size,base_index_sha256=base["index_sha256"],actual_unique_sources=26,current_counts=counts,external_transfer=False,work_metadata_verified=26,ocr_pages=len(ocr_receipts),old_unusable_spans_removed=next(x["old_spans"] for x in result if x["document_id"]==a.ocr_doc_id),new_ocr_spans=next(x["new_spans"] for x in result if x["document_id"]==a.ocr_doc_id),unchanged_text_spans=sum(x["unchanged_text_spans"] for x in result),ocr_title_and_authors_exact=True,elapsed_seconds=round(time.perf_counter()-start,2),limitations="OCR-derived text is noisy and formula/layout fidelity unverified; work DOI does not prove VOR or external rights",documents=result,ocr_page_receipts=ocr_receipts)
    (a.report/"Owner-Index-Observed.json").write_text(json.dumps(observed,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in observed.items() if k not in ("documents","ocr_page_receipts")}))
if __name__=="__main__":main()
