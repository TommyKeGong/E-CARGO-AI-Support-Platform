"""Native streaming MCP compatibility, protected SSE and inline receipt regression."""
import argparse,asyncio,json,os,socket,ssl,tempfile,time
from pathlib import Path
from types import SimpleNamespace
from html import escape
from urllib.parse import urlsplit
import httpx2,jwt,uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from test_owner_private_remote import certs,listener
from test_invited_cf_access import private_dir,write,HOST,RESOURCE,ISSUER,AUD,A,B,SUBA,SUBB
from app.evidence.invited_cf_access import PROFILE,Store,assemble,read_config,read_release
from app.evidence.owner_private_scope import canonical
from app.evidence.public_bibliography import PublicBibliography
from app.evidence.remote_transport import server_config


def run(candidate):
    counts={"sdk":0,"http_get":0,"exact_excerpt":0};checks=[]
    with tempfile.TemporaryDirectory(prefix="invited-receipts-") as td:
        root=Path(td);private_dir(root);ca,res,_=certs(root)
        if os.name=="posix":
            for p in root.iterdir():p.chmod(0o600)
        cat=root/"catalog.json";catsha=write(cat,(candidate/"catalog.json").read_bytes())
        rel=root/"release.json";relsha=write(rel,(candidate/"release.json").read_bytes());rows=read_release(rel,relsha);assert len(rows)==317
        item=next(r for r in rows.values() if r.doi=="10.3390/s25061760")
        other=next(r for r in rows.values() if r.id!=item.id and r.doi==item.doi)
        with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
        f=root/"config.json";write(f,canonical(dict(profile=PROFILE,resource=RESOURCE,issuer=ISSUER,audience=AUD,listen_port=port,catalog=cat.name,catalog_sha256=catsha,release=rel.name,release_sha256=relsha,database="db.sqlite",server_certificate=res[0].name,server_private_key=res[1].name)))
        cfg=read_config(f);Store.initialize(cfg.database,cfg.authority);store=Store(cfg.database,cfg.authority,rows)
        for email,sub in ((A,SUBA),(B,SUBB)):
            store.invite(email,"fixture-only",int(time.time())+3600)
        try:store.approve_existing_release([A,"uninvited@example.invalid"],"fixture-review")
        except ValueError:pass
        else:raise AssertionError("Partial approval accepted")
        assert store.status(A)["scope_count"]==0 and store.status(A)["subject"] is None
        result=store.approve_existing_release([A,B],"fixture-review");assert result["pending_invitees"]==2 and result["excerpts_per_invitee"]==317
        for e in (A,B):
            x=store.status(e);assert x["subject"] is None and x["scope_count"]==0 and x["pending_scope_count"]==317 and x["fetches"]==0
        store.revoke(B);assert store.status(B)["pending_scope_count"]==0
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        async def getkey(kid):
            if kid!="fixture":raise ValueError("No fixture key")
            return key.public_key()
        def header(email,sub,expired=False):
            t=int(time.time());token=jwt.encode(dict(iss=ISSUER,aud=[AUD],email=email,sub=sub,type="app",iat=t-100,nbf=t-101,exp=t-1 if expired else t+180),key,algorithm="RS256",headers={"kid":"fixture","typ":"JWT"})
            return {"Host":HOST,"Cf-Access-Jwt-Assertion":token,"Accept":"application/json, text/event-stream"}
        trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(ca))
        app=assemble(cfg,store,rows,PublicBibliography(cfg.catalog,cfg.catalog_sha256),key_loader=getkey,inline_receipts=True,bounded_queue=True,stream_compat=True,transport_diagnostics=root/"transport-diagnostics.json")
        async def exercise(url):
            receipt=url+"/receipts/"+item.id
            async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=15,headers=header(A,SUBA)) as http:
                async def get(path,status,headers=None):
                    h=header(A,SUBA) if headers is None else headers
                    r=await http.get(path,headers=h);counts["http_get"]+=1;assert r.status_code==status,(status,r.status_code);assert "no-store" in r.headers["Cache-Control"];return r
                await get(receipt,404)
                async def open_stream(h, status):
                    async with http.stream("GET",url,headers=h) as res:
                        assert res.status_code==status,(res.status_code,status)
                        counts["http_get"]+=1
                        if status==200:
                            assert "text/event-stream" in res.headers["content-type"]
                            assert "no-store" in res.headers["cache-control"]
                            assert await anext(res.aiter_lines())==": keepalive"
                await open_stream(header(A,SUBA),200)
                await open_stream(header(B,SUBB),401)
                await open_stream(header(A,"wrong-subject"),401)
                await open_stream(header(A,SUBA,True),401)
                await open_stream({"Host":HOST,"Cf-Access-Jwt-Assertion":header(A,SUBA)["Cf-Access-Jwt-Assertion"],"Accept":"application/json"},406)
                # Confirm actual SDK JSON-RPC response uses SSE, not a fake result.
                async with http.stream("POST",url,headers=header(A,SUBA),json={"jsonrpc":"2.0","id":42,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"wire-fixture","version":"1"}}}) as res:
                    assert res.status_code==200 and "text/event-stream" in res.headers["content-type"],(res.status_code,res.headers.get("content-type"))
                    raw=await res.aread()
                    assert b"event: message" in raw and b'"id":42' in raw
                # Two standalone streams must not occupy POST retrieval slots.
                async with http.stream("GET",url,headers=header(A,SUBA)) as one:
                    async with http.stream("GET",url,headers=header(A,SUBA)) as two:
                        assert one.status_code==two.status_code==200
                        await open_stream(header(A,SUBA),503)
                        async with Client(streamable_http_client(url,http_client=http)) as held:
                            tools=await held.list_tools()
                            assert len(tools.tools)>=2
                        counts["sdk"]+=1
                # Closing both streams releases both resources.
                await open_stream(header(A,SUBA),200)
                async with Client(streamable_http_client(url,http_client=http)) as c:
                    x=store.status(A);assert x["subject"]==SUBA and x["scope_count"]==317 and x["pending_scope_count"]==0
                    r=await c.call_tool("search",{"query":item.doi});counts["sdk"]+=1;item_id=r.structured_content["results"][0]["id"]
                    assert r.structured_content["results"] and all(x["url"].endswith("/receipts/"+x["id"]) for x in r.structured_content["results"])
                    # Narrow existing bound scope to the one reviewed fixture ID after proving activation.
                    store.set_scope(A,SUBA,"fixture-narrow-review",[item.id]);r=await c.call_tool("search",{"query":item.doi});counts["sdk"]+=1;assert r.structured_content["results"]==[{"id":item.id,"title":item.title,"url":RESOURCE+"/receipts/"+item.id}]
                    await get(receipt,404)
                    d=await c.call_tool("fetch",{"id":item.id});counts["sdk"]+=1;doc=d.structured_content
                    assert doc["text"]==item.text and doc["url"]==RESOURCE+"/receipts/"+item.id and doc["metadata"]["publisher_doi_url"]=="https://doi.org/"+item.doi
                    assert (await c.call_tool("fetch",{"id":item.id})).is_error;counts["sdk"]+=1
                before=store.status(A)
                for _ in range(2):
                    r=await get(receipt,200);assert "text/html" in r.headers["content-type"] and "content-disposition" not in r.headers;assert f"<blockquote>{escape(item.text,quote=True)}</blockquote>" in r.text;assert other.text not in r.text;assert "<a href=" not in r.text;assert str(item.page) in r.text;counts["exact_excerpt"]+=1
                assert before==store.status(A)
                await get(receipt+"?x=1",404);await get(url+"/receipts/"+other.id,404)
                await get(receipt,401,header(B,SUBB));await get(receipt,401,header(A,"wrong-subject"));await get(receipt,401,header("uninvited@example.invalid","unknown"));await get(receipt,401,header(A,SUBA,True))
                async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10) as raw:
                    q=await raw.get(receipt,headers={"Host":HOST});counts["http_get"]+=1;assert q.status_code==401 and item.text not in q.text
                store.set_scope(A,SUBA,"fixture-withdrawn",[]);await get(receipt,404)
                store.revoke(A);await get(receipt,401)
        with socket.socket() as sock:
            if os.name=="posix":sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            sock.bind(("127.0.0.1",port));sock.listen(16);server=uvicorn.Server(server_config(app,SimpleNamespace(managed=cfg,listen_port=port)))
            with listener(server,sock):asyncio.run(exercise(f"https://127.0.0.1:{port}/mcp"))
        diag=json.loads((root/"transport-diagnostics.json").read_text("utf-8")); assert diag.get("GET/both/200",0)>=1 and diag.get("POST/both/200",0)>=1; assert all(len(k.split("/"))==3 for k in diag)
        checks.extend(["actual authenticated standalone SSE comments and SDK streaming POST initialize","anonymous/expired/revoked/wrong subject denied and JSON-only GET rejected","separate two GET stream slots, overflow 503, SDK list while both held, slot cleanup; bounded counters omit request and identity","pending exact email scopes only activate on signed subject binding, revoked pending stays empty, multi-email approval atomic","actual SDK citation points to exact inline HTML","no PDF/download/link/neighbor","only previously fetched granted ID","repeat view no debit; replay SDK denied","cross-user, anonymous, expired, withdrawn, revoked denied"])
    return {"checks":checks,"counts":counts,"fixture_identity_only":True,"live_changed":False,"host_generation_tested":False}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=run(a.candidate)
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2,sort_keys=True);f.write("\n")
    print(json.dumps(r))
