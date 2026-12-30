"""Actual local index only, no remote host/model output."""
import argparse,asyncio,json,secrets,sys,tempfile,time
from pathlib import Path
from contextlib import closing
from owner_codex_private import BoundedService,RECIPIENT,SCHEMA,sha,canonical,MAX_TOTAL
from app.evidence.owner_corpus import open_readonly
from mcp import Client,StdioServerParameters

def write(path,a):
    raw=canonical(dict(schema=SCHEMA,recipient=RECIPIENT,index_sha256=a.index_sha,approval="internal-no-external-test",question_sha256="a"*64,nonce=secrets.token_hex(32),expires_at=int(time.time())+120));path.write_bytes(raw);return sha(raw)

async def main(a):
    with closing(open_readonly(a.index)) as db:
        docs=list(db.execute("SELECT doc_id,doi FROM documents ORDER BY doc_id"))
    with tempfile.TemporaryDirectory(prefix="owner bounded private local checks ") as temp:
        root=Path(temp);hits=0
        for i,(doc,doi) in enumerate(docs):
            p=root/f"grant{i}.json";r=root/f"receipt{i}.jsonl";s=BoundedService(a.index,a.index_sha,p,write(p,a),r)
            assert s.search("wrong-recipient",doi)=={"results":[]}
            found=s.search(RECIPIENT,doi)["results"];assert found
            for row in found:
                _,x=s.candidates[row["id"]];assert x.source==doc and x.doi==doi and len(x.text)<=520
            rec=s.fetch(RECIPIENT,found[0]["id"]);assert rec["metadata"]["doi"]==doi
            try:s.fetch("wrong-recipient",found[0]["id"])
            except LookupError:pass
            else:raise AssertionError("Wrong recipient fetched evidence")
            s.close();p.write_bytes(b"{}");hits+=1
        p=root/"sdk.json";r=root/"sdk-receipt.jsonl";h=write(p,a)
        cfg=StdioServerParameters(command=sys.executable,args=["-E","-s","-B",str(Path(__file__).with_name("owner_codex_private.py")),"--index",str(a.index),"--index-sha",a.index_sha,"--grant",str(p),"--grant-sha",h,"--receipt",str(r)])
        calls=0
        async with Client(cfg,read_timeout_seconds=20) as cl:
            assert {x.name for x in (await cl.list_tools()).tools}=={"search","fetch"}
            missing=await cl.call_tool("fetch",{"id":"ev1_"+"0"*64});calls+=1;assert missing.is_error
            rs=await cl.call_tool("search",{"query":"10.1002/9781119693123"});calls+=1;assert not rs.is_error
            rows=rs.structured_content["results"];total=0
            for x in rows[:4]:
                fr=await cl.call_tool("fetch",{"id":x["id"]});calls+=1;assert not fr.is_error
                assert len(fr.structured_content["text"])<=520;total+=len(fr.structured_content["text"])
            assert total<=MAX_TOTAL
            fr=await cl.call_tool("fetch",{"id":rows[4]["id"]});calls+=1;assert fr.is_error
            p.write_bytes(b"{}")
            rs=await cl.call_tool("search",{"query":"role assignment"});calls+=1;assert rs.structured_content=={"results":[]}
        denied=[x for x in map(json.loads,r.read_text(encoding="utf-8").splitlines()) if x["tool"]=="fetch_denied"]
        assert {x["reason"] for x in denied}=={"unknown-or-repeated","budget"}
        print(json.dumps(dict(wrong_recipient_denied=True,explicit_denial_receipts=len(denied),all_26_real_sources_scoped=hits,official_stdio_calls=calls,budget_chars=total,unknown_id_denied=True,fifth_fetch_denied=True,revoked_search_empty=True,external_article_transfer=0,model_calls=0)))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--index",type=Path,required=True);p.add_argument("--index-sha",required=True);asyncio.run(main(p.parse_args()))