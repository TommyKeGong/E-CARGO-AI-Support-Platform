"""Verify formal DOI routing for the actual metadata-enriched owner snapshot."""
import argparse,asyncio,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"backend"))
from app.evidence.owner_corpus import OwnerCorpusRepository,open_readonly,OCR_PROFILE
from app.evidence.service import EvidenceService
from app.evidence.mcp_adapter import make_server
from mcp import Client

def main():
    p=argparse.ArgumentParser();p.add_argument("--private-index",type=Path,required=True);p.add_argument("--report",type=Path,required=True);a=p.parse_args()
    obs=json.loads((a.report/"Owner-Index-Observed.json").read_bytes())
    repo=OwnerCorpusRepository(a.private_index,obs["index_sha256"]);cap=repo.capability
    con=open_readonly(a.private_index)
    docs=list(con.execute("SELECT doc_id,edition,doi,bibliography_status FROM documents ORDER BY doi"));con.close()
    assert len(docs)==26 and all(x[2] for x in docs)
    rows={x.id:x for x in repo.visible(cap)}
    async def run():
        calls=0;records=[]
        async with Client(make_server(EvidenceService(repo,retrieval_mode="bm25"),lambda:cap),read_timeout_seconds=30) as cl:
            for doc,edition,doi,status in docs:
                r=await cl.call_tool("search",{"query":doi});calls+=1
                assert not r.is_error
                ids=[x["id"] for x in r.structured_content["results"]]
                assert ids and all(rows[i].source==doc and rows[i].edition==edition and rows[i].doi==doi for i in ids)
                f=await cl.call_tool("fetch",{"id":ids[0]});calls+=1
                assert f.structured_content==rows[ids[0]].document()
                e=rows[ids[0]]
                ocr=status.startswith("ocr-")
                if ocr:
                    assert e.locator.startswith(OCR_PROFILE+"/p")
                    assert sum(c.isalpha() for c in e.text)/len(e.text)>.5
                records.append(dict(document_id=doc,doi=doi,source_scoped_all_results=True,exact_fetch=True,ocr_derived_locator=ocr,physical_page=e.page))
            r=await cl.call_tool("search",{"query":"10.99999/ecargo-owner-source-absent-20261230"});calls+=1
            assert r.structured_content=={"results":[]}
            repo.revoke();r=await cl.call_tool("fetch",{"id":next(iter(rows))});calls+=1;assert r.is_error
        return records,calls
    records,calls=asyncio.run(run())
    result=dict(source_doi_total=len(records),all_results_scoped=sum(x["source_scoped_all_results"] for x in records),exact_fetches=sum(x["exact_fetch"] for x in records),actual_mcp_calls=calls,ocr_derived_source_work_match=sum(x["ocr_derived_locator"] for x in records),absent_doi_empty=True,revocation_denied=True,external_transfer=False,actual_model_calls=0)
    (a.report/"DOI-Scope-Question-Level.json").write_text(json.dumps(records,indent=2),encoding="utf-8")
    (a.report/"DOI-Scope-Observed.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result))
if __name__=="__main__":main()
