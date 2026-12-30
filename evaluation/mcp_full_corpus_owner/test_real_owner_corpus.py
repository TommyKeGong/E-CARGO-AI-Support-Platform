"""Actual owner-only full-corpus MCP diagnostic on already built local index."""
import argparse,asyncio,csv,json,statistics,sys,time,unicodedata
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"backend"))
from app.evidence.owner_corpus import OwnerCorpusRepository,open_readonly
from app.evidence.service import EvidenceService
from app.evidence.mcp_adapter import make_server
from mcp import Client

def norm(s):
    return "".join(c for ch in s for c in unicodedata.normalize("NFKC",ch).casefold() if c.isalnum())

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--private-index",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True)
    p.add_argument("--book-rubric",type=Path,required=True)
    p.add_argument("--lexical-rubric",type=Path,required=True)
    a=p.parse_args()
    observed=json.loads((a.report/"Owner-Index-Observed.json").read_bytes())
    repository=OwnerCorpusRepository(a.private_index,observed["index_sha256"])
    cap=repository.capability
    assert not repository.visible("any-external-principal")
    assert not repository.visible(None)
    sql=open_readonly(a.private_index)
    docs=list(sql.execute("SELECT doc_id,display_title,edition,page_count FROM documents ORDER BY doc_id"))
    ids=dict(sql.execute("SELECT doc_id,MIN(id) FROM spans GROUP BY doc_id"));sql.close()
    assert len(docs)==observed["current_counts"]["documents"]
    all_rows=repository.visible(cap)
    assert len(all_rows)==observed["current_counts"]["spans"]
    by_id={r.id:r for r in all_rows}
    by_page={}
    for r in all_rows:by_page.setdefault((r.source,r.page),[]).append(r)
    cases=[]
    rubric=json.loads(a.book_rubric.read_text(encoding="utf-8-sig"))
    for q in rubric["cases"]:
        assert q["verified"]
        targets={(t["document_id"],t["pdf_page"]) for t in q["targets"]}
        assert all(any(d[0]==t["document_id"] and d[2]==t["source_sha256"] for d in docs) for t in q["targets"])
        cases.append(dict(id=q["id"],text=q["q"],targets=targets,anchors=[]))
    for q in json.loads(a.lexical_rubric.read_text(encoding="utf-8-sig")):
        assert all(q["pdf_anchor_match"]) and all(q["db_anchor_match"])
        assert any(d[0]==q["doc"] and d[2]==q["source_sha"] for d in docs)
        cases.append(dict(id=q["id"],text=q["q"],targets={(q["doc"],q["page"])},anchors=q["anchors"]))
    async def run():
        service=EvidenceService(repository,retrieval_mode="bm25")
        server=make_server(service,lambda:cap)
        coverage=[];records=[];calls=0;search_ms=[];exact_fetches=0
        async with Client(server,cache=None,read_timeout_seconds=30) as cl:
            assert {t.name for t in (await cl.list_tools()).tools}=={"search","fetch"}
            for doc,title,edition,pages in docs:
                # Diagnostic of filename-labelled search (not an answer benchmark).
                rr=await cl.call_tool("search",{"query":title});calls+=1
                assert not rr.is_error
                rank=[x["id"] for x in rr.structured_content["results"]]
                hit=any(by_id[i].source==doc for i in rank)
                fetched=False
                if doc in ids:
                    fr=await cl.call_tool("fetch",{"id":ids[doc]});calls+=1;assert not fr.is_error
                    expected=by_id[ids[doc]]
                    assert fr.structured_content==expected.document() and expected.source==doc and expected.edition==edition
                    exact_fetches+=1;fetched=True
                coverage.append(dict(document_id=doc,edition_sha256=edition,filename_label_search_top5=hit,direct_exact_fetch=fetched,physical_pages=pages))
            for q in cases:
                start=time.perf_counter();rr=await cl.call_tool("search",{"query":q["text"]});calls+=1
                search_ms.append((time.perf_counter()-start)*1000);assert not rr.is_error
                rank=[x["id"] for x in rr.structured_content["results"]]
                found=[]
                for i in rank:
                    f=await cl.call_tool("fetch",{"id":i});calls+=1
                    assert not f.is_error and f.structured_content==by_id[i].document()
                    exact_fetches+=1;found.append(by_id[i])
                pages={(r.source,r.page) for r in found}
                targets=q["targets"];got=pages&targets
                available=[r for p in targets for r in by_page.get(p,[])]
                def has_anchor(anchor,rows):
                    key=norm(anchor)
                    return bool(key and any(key in norm(r.text) for r in rows if (r.source,r.page) in targets))
                anchors=q["anchors"]
                anchor_available=sum(has_anchor(anchor,available) for anchor in anchors)
                anchor_found=sum(has_anchor(anchor,found) for anchor in anchors)
                records.append(dict(question_id=q["id"],target_pages=sorted([f"{d}:{p}" for d,p in targets]),returned_pages=[f"{r.source}:{r.page}" for r in found],returned_ids=rank,any_target_page=bool(got),all_target_pages=got==targets,source_hit=bool({d for d,p in targets}&{r.source for r in found}),page_groups_found=len(got),page_groups_total=len(targets),anchors_total=len(anchors),anchors_available_in_current_index=anchor_available,anchors_retrieved=anchor_found,all_anchors_retrieved=bool(anchors and anchor_found==len(anchors))))
            absent=await cl.call_tool("search",{"query":"10.99999/ecargo-owner-absent-20261230"});calls+=1;assert absent.structured_content=={"results":[]}
            repository.revoke()
            denied=await cl.call_tool("fetch",{"id":next(iter(by_id))});calls+=1;assert denied.is_error
            empty=await cl.call_tool("search",{"query":"E-CARGO"});calls+=1;assert empty.structured_content=={"results":[]}
        return coverage,records,calls,exact_fetches,search_ms
    coverage,records,calls,fetches,times=asyncio.run(run())
    book=[q for q in records if q["question_id"].startswith("BQ")]
    lex=[q for q in records if q["question_id"].startswith("LX")]
    def summarize(rows):
        return {k:sum(q[k] for q in rows) for k in ("any_target_page","all_target_pages","source_hit","page_groups_found","page_groups_total","anchors_total","anchors_available_in_current_index","anchors_retrieved","all_anchors_retrieved")}
    result=dict(actual_mcp_calls=calls,exact_fetches=fetches,documents=len(docs),source_label_search_hits=sum(x["filename_label_search_top5"] for x in coverage),documents_direct_exact_fetch=sum(x["direct_exact_fetch"] for x in coverage),frozen_book_questions=len(book),frozen_lexical_questions=len(lex),book=summarize(book),lexical=summarize(lex),median_question_search_ms=statistics.median(times),absent_identifier_empty=True,external_principal_refused=True,owner_scope_revoked_same_session=True,actual_model_calls=0,external_transfer=False)
    (a.report/"Owner-Retrieval-Observed.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    for name,rows in [("Source-Coverage",coverage),("Question-Level",records)]:
        (a.report/(name+".json")).write_text(json.dumps(rows,indent=2),encoding="utf-8")
        with (a.report/(name+".csv")).open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print(json.dumps(result))
if __name__=="__main__":main()
