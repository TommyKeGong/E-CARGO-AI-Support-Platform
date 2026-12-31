"""Verify actual host-visible related guidance and unchanged evidence wire."""
from __future__ import annotations
import argparse,asyncio,json,os,socket,ssl,tempfile,time
from pathlib import Path
from types import SimpleNamespace
import httpx2,jwt,uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from test_owner_private_remote import certs,listener
from test_invited_cf_access import private_dir,write
from test_invited_open_evidence import HOST,RESOURCE,ISSUER,AUD,A,B,SUBA,SUBB
from app.evidence.invited_cf_access import PROFILE,Store,assemble,read_config,read_release
from app.evidence.owner_private_scope import canonical
from app.evidence.public_bibliography import PublicBibliography
from app.evidence.remote_transport import server_config
from app.evidence.service import EvidenceService,MemoryRepository,Release
from app.evidence.mcp_adapter import make_server,RELATED_EVIDENCE_GUIDANCE,RELATED_SEARCH_DESCRIPTION
from app.evidence.owner_private_scope import sha

def run(candidate):
    counts={"sdk":0,"exact_fetch":0,"auth_401":0,"handshakes":0};checks=[]
    with tempfile.TemporaryDirectory(prefix="invited-related-") as td:
        root=Path(td);private_dir(root);ca,res,_=certs(root)
        if os.name=="posix":
            for p in root.iterdir():p.chmod(0o600)
        cat=root/"catalog.json";catsha=write(cat,(candidate/"catalog.json").read_bytes())
        rel=root/"release.json";relsha=write(rel,(candidate/"release.json").read_bytes())
        rows=read_release(rel,relsha);assert len(rows)==284
        with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
        f=root/"config.json";write(f,canonical(dict(profile=PROFILE,resource=RESOURCE,issuer=ISSUER,audience=AUD,listen_port=port,catalog=cat.name,catalog_sha256=catsha,release=rel.name,release_sha256=relsha,database="db.sqlite",server_certificate=res[0].name,server_private_key=res[1].name)))
        cfg=read_config(f);Store.initialize(cfg.database,cfg.authority);store=Store(cfg.database,cfg.authority,rows)
        for email,sub in ((A,SUBA),(B,SUBB)):
            store.invite(email,"fixture-only",int(time.time())+3600);assert store.enroll(email,sub)
        store.set_scope(A,SUBA,"fixture-public-scope",tuple(rows))
        reference=EvidenceService(MemoryRepository(tuple(Release(e,frozenset({"reference"}),True) for e in rows.values())),retrieval_mode="bm25")
        # Keep the default/stdio contract unchanged (no new invited instructions).
        legacy=make_server(reference,lambda:"reference")
        assert RELATED_EVIDENCE_GUIDANCE not in legacy.instructions
        checks.append("legacy-profile-contract-unmodified")
        qfile=Path(__file__).resolve().parents[1]/"evaluation/mcp_invited_semantic/queries.json"
        raw=qfile.read_bytes();assert sha(raw)=="9bca962a12d71aed2eb56b0a37f7e299b269f4cb1e962126a5f74a49858d3a8d"
        qs={x["id"]:x["question"] for x in json.loads(raw)}
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        async def getkey(kid):
            if kid!="fixture":raise ValueError("No fixture key")
            return key.public_key()
        def header(email,sub):
            t=int(time.time());token=jwt.encode(dict(iss=ISSUER,aud=[AUD],email=email,sub=sub,type="app",iat=t,nbf=t-1,exp=t+180),key,algorithm="RS256",headers={"kid":"fixture","typ":"JWT"})
            return {"Host":HOST,"Cf-Access-Jwt-Assertion":token,"Accept":"application/json, text/event-stream"}
        trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(ca))
        async def exercise(url):
            seen=set()
            for mode,control in (("legacy","HX23"),("auto","HX24")):
                async with httpx2.AsyncClient(verify=trust,trust_env=False,headers=header(A,SUBA),timeout=10) as http:
                    async with Client(streamable_http_client(url,http_client=http),mode=mode) as c:
                        counts["handshakes"]+=1
                        assert RELATED_EVIDENCE_GUIDANCE.strip() in c.instructions
                        listed=await c.list_tools();counts["sdk"]+=1
                        assert {t.name for t in listed.tools}=={"search","fetch","discover_publications","describe_publication"}
                        assert next(t for t in listed.tools if t.name=="search").description==RELATED_SEARCH_DESCRIPTION
                        async def call(tool,args):counts["sdk"]+=1;return await c.call_tool(tool,args)
                        # Historical reviewed no-answer control can return related candidates.
                        # Same ranking/shape as old BM25; no server answer classification.
                        q=qs[control];r=(await call("search",{"query":q})).structured_content
                        assert r==reference.search("reference",q) and r["results"]
                        available=next(x["id"] for x in r["results"] if x["id"] not in seen);seen.add(available)
                        d=await call("fetch",{"id":available})
                        assert d.structured_content==rows[available].document();counts["exact_fetch"]+=1
                        assert (await call("fetch",{"id":available})).is_error
                        empty=(await call("search",{"query":"10.9999/xxxx-no-such-doi"})).structured_content
                        assert empty=={"results":[]}
                        p=(await call("discover_publications",{"query":"group role assignment"})).structured_content
                        assert p["scope"]=="public_metadata_only" and all("text" not in r for r in p["publications"])
            async with httpx2.AsyncClient(verify=trust,trust_env=False,headers=header(B,SUBB),timeout=10) as http:
                async with Client(streamable_http_client(url,http_client=http)) as c:
                    counts["handshakes"]+=1
                    r=await c.call_tool("search",{"query":qs["HX23"]});counts["sdk"]+=1
                    assert r.structured_content=={"results":[]}
                    d=await c.call_tool("fetch",{"id":next(iter(seen))});counts["sdk"]+=1;assert d.is_error
            store.revoke(B)
            async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10) as raw:
                r=await raw.post(url,json={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}},headers=header(B,SUBB));assert r.status_code==401;counts["auth_401"]+=1
        app=assemble(cfg,store,rows,PublicBibliography(cfg.catalog,cfg.catalog_sha256),key_loader=getkey)
        with socket.socket() as sock:
            if os.name=="posix":sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            sock.bind(("127.0.0.1",port));sock.listen(16)
            server=uvicorn.Server(server_config(app,SimpleNamespace(managed=cfg,listen_port=port)))
            with listener(server,sock):asyncio.run(exercise(f"https://127.0.0.1:{port}/mcp"))
        checks.append("nonempty-related-control-not-answerability-standard-wire-unchanged")
        checks.append("legacy-auto-host-instructions-tool-description-received")
        checks.append("public-metadata-not-body-replay-cross-user-revocation-denied")
    return {"checks":checks,"counts":counts,"fixture_identity_only":True,"actual_invitee_grants":0,"host_generation_tested":False,"live_changed":False}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("candidate","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();r=run(a.candidate)
    with a.out.open("x") as f:json.dump(r,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps(r,sort_keys=True))
