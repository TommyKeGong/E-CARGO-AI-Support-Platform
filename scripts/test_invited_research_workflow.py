"""Native TLS/SDK invitation limits, error reasons, scoped term discovery and grouped search."""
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
from app.evidence.owner_private_scope import canonical,sha
from app.evidence.invited_limited_release import SCHEMA
from app.evidence.public_bibliography import PublicBibliography
from app.evidence.remote_transport import server_config


def run(candidate):
    counts={"sdk":0,"http_get":0,"exact_excerpt":0};checks=[]
    with tempfile.TemporaryDirectory(prefix="invited-receipts-") as td:
        root=Path(td);private_dir(root);ca,res,_=certs(root)
        if os.name=="posix":
            for p in root.iterdir():p.chmod(0o600)
        cat=root/"catalog.json";catsha=write(cat,(candidate/"catalog.json").read_bytes())
        public=json.loads((candidate/"release.json").read_bytes())
        sample_text="Fictional amber lattice ALGA++ and ALGACAR document used only for synthetic protocol verification."
        other_text="Fictional adjacent violet assignment problem (ALGA++) is defined here; not returned by the receipt."
        def row(text,start):
            return dict(source="fictional-owner",edition="synthetic-edition",locator=f"p{1 if start==0 else 2}:{start}-{start+len(text)}",title="Fictional Amber Lattice",text=text,url=f"https://owner-local.invalid/document/fictional-owner#page={1 if start==0 else 2}",page=(1 if start==0 else 2),doi="10.99999/fictional-lattice",isbn=None)
        pack=dict(schema=SCHEMA,review_reference="fixture-review",recipient_emails=[A,B],owner_index_sha256="1"*64,public_release_sha256=sha(canonical(public)),public_release=public,limited_excerpts=[row(sample_text,0),row(other_text,100)])
        rel=root/"release.json";relsha=write(rel,canonical(pack));rows=read_release(rel,relsha);assert len(rows)==319 and len(rows.limited_ids)==2
        item=next(r for r in rows.values() if r.text==sample_text)
        other=next(r for r in rows.values() if r.text==other_text)
        with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
        f=root/"config.json";write(f,canonical(dict(profile=PROFILE,resource=RESOURCE,issuer=ISSUER,audience=AUD,listen_port=port,catalog=cat.name,catalog_sha256=catsha,release=rel.name,release_sha256=relsha,database="db.sqlite",server_certificate=res[0].name,server_private_key=res[1].name)))
        cfg=read_config(f);Store.initialize(cfg.database,cfg.authority);store=Store(cfg.database,cfg.authority,rows)
        for email,sub in ((A,SUBA),(B,SUBB)):
            store.invite(email,"fixture-only",int(time.time())+3600)
        store.invite("uninvited@example.invalid","fixture-only",int(time.time())+3600)
        try:store.approve_existing_release([A,"uninvited@example.invalid"],"fixture-review")
        except ValueError:pass
        else:raise AssertionError("Partial approval accepted")
        assert store.status(A)["scope_count"]==0 and store.status(A)["subject"] is None
        result=store.approve_existing_release([A,B],"fixture-review");assert result["pending_invitees"]==2 and result["excerpts_per_invitee"]==319
        for e in (A,B):
            x=store.status(e);assert x["subject"] is None and x["scope_count"]==0 and x["pending_scope_count"]==319 and x["fetches"]==0
        store.revoke(B);assert store.status(B)["pending_scope_count"]==0
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        async def getkey(kid):
            if kid!="fixture":raise ValueError("No fixture key")
            return key.public_key()
        def header(email,sub,expired=False):
            t=int(time.time());token=jwt.encode(dict(iss=ISSUER,aud=[AUD],email=email,sub=sub,type="app",iat=t-100,nbf=t-101,exp=t-1 if expired else t+180),key,algorithm="RS256",headers={"kid":"fixture","typ":"JWT"})
            return {"Host":HOST,"Cf-Access-Jwt-Assertion":token,"Accept":"application/json, text/event-stream"}
        trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(ca))
        app=assemble(cfg,store,rows,PublicBibliography(cfg.catalog,cfg.catalog_sha256),key_loader=getkey,inline_receipts=True,bounded_queue=True,stream_compat=True)
        async def exercise(url):
            receipt=url+"/receipts/"+item.id
            async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=15,headers=header(A,SUBA)) as http:
                async def get(path,status,headers=None):
                    h=header(A,SUBA) if headers is None else headers
                    r=await http.get(path,headers=h);counts["http_get"]+=1;assert r.status_code==status,(status,r.status_code);assert "no-store" in r.headers["Cache-Control"];return r
                await get(receipt,404)
                async with Client(streamable_http_client(url,http_client=http)) as c:
                    x=store.status(A);assert x["subject"]==SUBA and x["scope_count"]==319 and x["pending_scope_count"]==0
                    usage=await c.call_tool("get_invitation_usage",{});counts["sdk"]+=1;assert usage.structured_content["remaining"]["fetches"]==12
                    b_before=store.status(B)
                    new={"searches":100,"fetches":60,"characters":31200,"metadata":100}
                    try:store.set_limits([A,"uninvited@example.invalid"],"fixture-only",new)
                    except ValueError:pass
                    else:raise AssertionError("Unapproved limit override accepted")
                    assert store.status(A)["usage"]["limits"]["fetches"]==12
                    store.set_limits([A],"fixture-limit-approval",new)
                    assert store.status(A)["expires"]==x["expires"] and store.status(B)==b_before
                    usage=await c.call_tool("get_invitation_usage",{});counts["sdk"]+=1;assert usage.structured_content["remaining"]["fetches"]==60
                    terms=await c.call_tool("discover_model_terms",{"anchor":"ALGA"});counts["sdk"]+=1
                    term=next(v for v in terms.structured_content["candidates"] if v["term"]=="ALGA++");assert term["pages"]==2
                    linked=term["evidence_candidate"]; assert linked["url"]==RESOURCE+"/receipts/"+linked["id"] and linked["physical_page"] in (1,2)
                    assert terms.structured_content["candidate_total"]>=len(terms.structured_content["candidates"])
                    assert terms.structured_content["offset"]==0
                    page2=await c.call_tool("discover_model_terms",{"anchor":"ALGA","offset":terms.structured_content["candidate_total"]});counts["sdk"]+=1
                    assert page2.structured_content["candidates"]==[] and page2.structured_content["next_offset"] is None
                    # Direct candidate fetch is authorized by this term
                    # discovery without a separate query or invented ID.
                    assert linked["id"]==other.id
                    direct=await c.call_tool("fetch",{"id":linked["id"]});counts["sdk"]+=1
                    assert not direct.is_error and direct.structured_content["text"]==rows[linked["id"]].text
                    direct_id=linked["id"]
                    multi=await c.call_tool("search_many",{"queries":["ALGA++","ALGA-CAR"]});counts["sdk"]+=1
                    groups=multi.structured_content["groups"]; found=[x for g in groups for x in g["results"]];assert 1<=len(found)<=5 and len(set(x["id"] for x in found))==len(found)

                    r=await c.call_tool("search",{"query":item.doi});counts["sdk"]+=1;item_id=r.structured_content["results"][0]["id"]
                    assert r.structured_content["results"] and all(x["url"].endswith("/receipts/"+x["id"]) for x in r.structured_content["results"])
                    # Narrow existing bound scope to the one reviewed fixture ID after proving activation.
                    store.set_scope(A,SUBA,"fixture-review",[item.id]);r=await c.call_tool("search",{"query":item.doi});counts["sdk"]+=1;assert r.structured_content["results"]==[{"id":item.id,"title":item.title,"url":RESOURCE+"/receipts/"+item.id}]
                    await get(receipt,404)
                    d=await c.call_tool("fetch",{"id":item.id});counts["sdk"]+=1;doc=d.structured_content
                    assert doc["text"]==item.text and doc["url"]==RESOURCE+"/receipts/"+item.id and doc["metadata"]["publisher_doi_url"]=="https://doi.org/"+item.doi and doc["metadata"]["sharing_basis"]=="recipient_authorized_limited_excerpt_not_open_license" and "license_url" not in doc["metadata"]
                    before_retry=store.status(A)["usage"]
                    repeat=await c.call_tool("fetch",{"id":item.id});counts["sdk"]+=1
                    assert repeat.is_error and any("ALREADY_FETCHED" in getattr(v,"text","") for v in repeat.content),repeat.content
                    assert store.status(A)["usage"]==before_retry
                    with store.tx() as conn:conn.execute("UPDATE invitations SET fetches=60 WHERE email=?",(A,))
                    exhausted=await c.call_tool("fetch",{"id":item.id});counts["sdk"]+=1
                    assert exhausted.is_error and any("FETCH_LIMIT_REACHED" in getattr(v,"text","") for v in exhausted.content),exhausted.content
                    assert store.status(A)["usage"]["remaining"]["fetches"]==0
                before=store.status(A)
                for _ in range(2):
                    r=await get(receipt,200);assert "text/html" in r.headers["content-type"] and "content-disposition" not in r.headers;assert f"<blockquote>{escape(item.text,quote=True)}</blockquote>" in r.text;assert other.text not in r.text;assert "<a href=" not in r.text;assert "Not an open license" in r.text;assert str(item.page) in r.text;counts["exact_excerpt"]+=1
                assert before==store.status(A)
                await get(receipt+"?x=1",404);await get(url+"/receipts/"+other.id,404)
                await get(receipt,401,header(B,SUBB));await get(receipt,401,header(A,"wrong-subject"));await get(receipt,401,header("uninvited@example.invalid","unknown"));await get(receipt,401,header(A,SUBA,True))
                async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10) as raw:
                    q=await raw.get(receipt,headers={"Host":HOST});counts["http_get"]+=1;assert q.status_code==401 and item.text not in q.text
                store.set_scope(A,SUBA,"fixture-review",[]);await get(receipt,404)
                store.revoke(A);await get(receipt,401)
        with socket.socket() as sock:
            if os.name=="posix":sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            sock.bind(("127.0.0.1",port));sock.listen(16);server=uvicorn.Server(server_config(app,SimpleNamespace(managed=cfg,listen_port=port)))
            with listener(server,sock):asyncio.run(exercise(f"https://127.0.0.1:{port}/mcp"))
        checks.extend(["exact per-invite override and old counters/expiry retained; outside recipient denied","typed usage and batch term discovery","fixed replay and quota reasons in actual SDK errors; no denied-charge","synthetic limited text marked recipient authorization not an open license","pending exact email scopes only activate on signed subject binding, revoked pending stays empty, multi-email approval atomic","actual SDK citation points to exact inline HTML","no PDF/download/link/neighbor","only previously fetched granted ID","repeat view no debit; replay SDK denied","cross-user, anonymous, expired, withdrawn, revoked denied"])
    return {"checks":checks,"counts":counts,"fixture_identity_only":True,"live_changed":False,"host_generation_tested":False}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=run(a.candidate)
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2,sort_keys=True);f.write("\n")
    print(json.dumps(r))
