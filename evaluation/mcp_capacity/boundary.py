"""Separate preregistered functional checks, not part of timed comparison."""
import argparse, asyncio, hashlib, importlib.util, json, secrets
from pathlib import Path
from sqlalchemy import create_engine, insert, update, text
from app.evidence.service import Evidence
from app.evidence.sql_repository import exports, grants, chunks,papers
from candidate import SQLCandidate,index_principal
from mcp import Client
spec=importlib.util.spec_from_file_location("cap_fixture",Path(__file__).with_name("run.py"))
f=importlib.util.module_from_spec(spec); spec.loader.exec_module(f)

async def checks(owner,reader,items):
    svc=SQLCandidate(reader)
    principal="p2001"
    async def call(client,method,args):
        r=await client.call_tool(method,args)
        if r.is_error:
            return None
        assert "HIDDEN_SENTINEL" not in str(r.structured_content)
        return r.structured_content
    checks={}
    with f.wire(svc, principal) as url:
        async with Client(url,read_timeout_seconds=15) as client:
            q={"query":"alpha beta rare invariant"}
            initial=await call(client,"search",q)
            checks["top5_clamp"]=len(initial["results"])==5
            with owner.begin() as conn:
                conn.execute(update(chunks).where(chunks.c.chunk_id.in_(["special0","special1","special2","special3"])).values(chunk_text="HIDDEN_SENTINEL alpha beta "*120))
            checks["denied_content_perturbation_no_rank_change"]=initial==await call(client,"search",q)
            # Valid-looking forged evidence ID: manifest record cannot be decoded as that identity.
            fake="ev1_"+"a"*64
            with owner.begin() as conn:
                conn.execute(update(exports).where(exports.c.item_id==items["row0000"].id).values(item_id=fake))
                conn.execute(insert(grants),dict(principal=principal,item_id=fake))
            try:
                checks["forged_id_fetch_unavailable"]=await call(client,"fetch",{"id":fake}) is None
                checks["forged_id_search_fails_closed"]=await call(client,"search",{"query":fake}) is None
            finally:
                with owner.begin() as conn:
                    conn.execute(update(exports).where(exports.c.item_id==fake).values(item_id=items["row0000"].id))
            # 1000 additional valid identities bring the already 2001-member principal to 3001.
            ps=[]; cs=[]; xs=[]; gs=[]
            for i in range(1000):
                key=f"extra{i:04}"
                digest=hashlib.sha256(key.encode()).hexdigest()
                item=Evidence(key,"synthetic-v1","p1","Invented extras","boundary alpha beta",f"https://example.invalid/{key}",1,"10.5555/boundary",None,"Invented","https://example.invalid/license")
                ps.append(dict(document_id=key,source_filename=key,content_hash=digest,page_count=1))
                cs.append(dict(chunk_id=key,document_id=key,chunk_index=0,chunk_text=item.text,pdf_page_index=0,pdf_page_number=1))
                xs.append(dict(item_id=item.id,document_id=key,document_hash=digest,chunk_id=key,start_char=0,char_count=len(item.text),source_key=key,edition=item.edition,locator=item.locator,title=item.title,canonical_url=item.url,doi=item.doi,isbn=item.isbn,attribution=item.attribution,license_url=item.license_url,external_transfer=True))
                gs.append(dict(principal=principal,item_id=item.id))
            with owner.begin() as conn:
                for table,rows in ((papers,ps),(chunks,cs),(exports,xs),(grants,gs)):
                    conn.execute(insert(table),rows)
            index_principal(owner,principal)
            checks["3001_scope_fails_closed"]=await call(client,"search",q) is None
            scoped=await call(client,"search",{"query":"10.5555/boundary"})
            checks["3001_narrow_scope_returns_five"]=len(scoped["results"])==5
            checks["3001_direct_fetch_available"]=await call(client,"fetch",{"id":items["row0000"].id})==items["row0000"].document()
    with f.wire(svc,"nobody") as url:
        async with Client(url,read_timeout_seconds=15) as client:
            checks["empty_grants_wire"]=await call(client,"search",q)=={"results":[]}
            checks["empty_grants_fetch_denied"]=await call(client,"fetch",{"id":items["row0000"].id}) is None
    return checks

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--pg-bin",type=Path,required=True);ap.add_argument("--scratch",type=Path,required=True);ap.add_argument("--output",type=Path,required=True);a=ap.parse_args()
    with f.private_cluster(a.pg_bin,a.scratch) as owner:
        items=f.fill(owner)
        pw=secrets.token_hex(24)
        with owner.begin() as conn:
            conn.exec_driver_sql(f"CREATE ROLE capacity_reader LOGIN PASSWORD '{pw}' NOSUPERUSER NOCREATEDB NOCREATEROLE")
            conn.exec_driver_sql("GRANT SELECT ON papers,paper_chunks,mcp_evidence_releases,mcp_evidence_grants,capacity_terms TO capacity_reader")
        reader=create_engine(owner.url.set(username="capacity_reader",password=pw))
        try:
            result=asyncio.run(checks(owner,reader,items))
            a.output.write_text(json.dumps(result,indent=2))
            assert all(result.values()),result
        finally: reader.dispose()
if __name__=="__main__": main()
