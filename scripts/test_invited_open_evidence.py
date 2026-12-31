"""Real public CC BY excerpt data through actual local TLS/MCP SDK plus rotation.

Identity provider and invitation identities are fictional; no real recipient,
external model, production files, Cloudflare or private owner corpus used.
"""
from __future__ import annotations
import argparse,asyncio,json,os,socket,ssl,subprocess,sys,tempfile,time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from contextlib import contextmanager

import httpx2,jwt,uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from test_owner_private_remote import certs,listener
from test_invited_cf_access import private_dir,write
from app.evidence.invited_cf_access import PROFILE,RELEASE_SCHEMA,Store,assemble,read_config,read_release
from app.evidence.invited_release_rotation import CONFIRM
from app.evidence.owner_private_scope import canonical,sha
from app.evidence.public_bibliography import PublicBibliography
from app.evidence.remote_transport import server_config

HOST="open-evidence-fixture.example.invalid"
RESOURCE="https://"+HOST+"/mcp"
ISSUER="https://fixture.cloudflareaccess.com"
AUD="a"*64;A="a@example.invalid";B="b@example.invalid";SUBA="subject-a";SUBB="subject-b"

def run(release_dir):
    manifest=json.loads((release_dir/"release-receipt.json").read_bytes())
    raw=(release_dir/"release.json").read_bytes();catraw=(release_dir/"catalog.json").read_bytes()
    assert manifest["release_sha256"]==sha(raw) and manifest["catalog_sha256"]==sha(catraw) and manifest["source_count"]==5
    sdk=cli_count=denials=fetch_exact=0;checks=[];observed={}
    with tempfile.TemporaryDirectory(prefix="oa-invited-mcp-local-") as td:
        root=Path(td);private_dir(root);ca,res,_=certs(root)
        for f in root.iterdir():
            if os.name=="posix":f.chmod(0o600)
        cat=root/"catalog.json";catsha=write(cat,catraw)
        empty=root/"release-empty.json";emptysha=write(empty,canonical({"schema":RELEASE_SCHEMA,"review_reference":"metadata-only-test","excerpts":[]}))
        full=root/"release-open.json";fullsha=write(full,raw);rows=read_release(full,fullsha)
        assert len(rows)==manifest["excerpts"] and len({x.doi for x in rows.values()})==5
        provenance={x["id"]:x for x in manifest["crosswalk"]}
        for e in rows.values():
            p=provenance[e.id];assert e.page==p["physical_page"] and e.edition==p["edition"] and e.locator==p["locator"] and sha(e.text.encode())==p["text_sha256"]
        checks.append("all-release-span-pins-verified")
        signer=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        async def getkey(kid):
            if kid!="fixture":raise ValueError("Unknown fixture signing key")
            return signer.public_key()
        def assertion(email=A,subject=SUBA,**changes):
            now=int(time.time());return jwt.encode(dict(iss=ISSUER,aud=[AUD],email=email,sub=subject,type="app",iat=now,nbf=now-1,exp=now+240)|changes,signer,algorithm="RS256",headers={"kid":"fixture","typ":"JWT"})
        trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(ca))
        def hdr(email=A,subject=SUBA):return {"Host":HOST,"Accept":"application/json, text/event-stream","Cf-Access-Jwt-Assertion":assertion(email,subject)}
        with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
        old=root/"metadata.json";new=root/"open.json"
        write(old,canonical(dict(profile=PROFILE,resource=RESOURCE,issuer=ISSUER,audience=AUD,listen_port=port,catalog=cat.name,catalog_sha256=catsha,release=empty.name,release_sha256=emptysha,database="invites.sqlite",server_certificate=res[0].name,server_private_key=res[1].name)))
        env=os.environ|{"PYTHONPATH":str(Path(__file__).resolve().parents[1]/"backend")}
        def cli(module,args,ok=True):
            nonlocal cli_count;cli_count+=1
            p=subprocess.run([sys.executable,"-B","-m","app.evidence."+module,*map(str,args)],env=env,capture_output=True,text=True,timeout=30)
            assert (p.returncode==0)==ok,(module,args[0],p.returncode,p.stderr[:150])
            return json.loads(p.stdout) if p.stdout.strip() else None
        def op(cfg,*args,ok=True):return cli("invited_cf_access",("--config",cfg,"--enable-invited-origin",*args),ok=ok)
        def rot(from_cfg,to_cfg,*args,ok=True):return cli("invited_release_rotation",("--current",from_cfg,"--target",to_cfg,*args),ok=ok)
        def plan(f,t):return rot(f,t,"plan","--review","independent-public-fixture")
        def apply(f,t,p,ok=True):return rot(f,t,"apply","--review","independent-public-fixture","--expect-plan-sha256",p["plan_sha256"],"--confirm",CONFIRM,ok=ok)
        op(old,"init")
        for e in (A,B):op(old,"invite","--email",e,"--approval","local-fictional-identity","--hours","1","--confirm","APPROVE INVITATION")
        stage=rot(old,new,"stage","--release",full,"--release-sha256",fullsha);assert stage["database_changed"] is False and stage["candidate_excerpt_count"]==len(rows)
        rot(old,new,"stage","--release",full,"--release-sha256",fullsha,ok=False)
        # A valid candidate still has no grant. A wrong hash or config mutation
        # is rejected before modifying the shared database.
        rot(old,root/"bad-hash.json","stage","--release",full,"--release-sha256","0"*64,ok=False)
        wrong=root/"wrong.json";wrong_doc=json.loads(new.read_bytes());wrong_doc["audience"]="b"*64;write(wrong,canonical(wrong_doc));rot(old,wrong,"plan","--review","fixture",ok=False)
        checks.append("stage-without-grants-and-negative-controls")
        async def invoke(c,tool,args):
            nonlocal sdk;sdk+=1;return await c.call_tool(tool,args)
        @contextmanager
        def serving(cfg):
            settings=read_config(cfg);data=read_release(settings.release,settings.release_sha256)
            store=Store(settings.database,settings.authority,data)
            app=assemble(settings,store,data,PublicBibliography(settings.catalog,settings.catalog_sha256),key_loader=getkey)
            with socket.socket() as sock:
                if os.name=="posix":sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                sock.bind(("127.0.0.1",port));sock.listen(16)
                server=uvicorn.Server(server_config(app,SimpleNamespace(managed=settings,listen_port=port)))
                with listener(server,sock):yield store,f"https://127.0.0.1:{port}/mcp"
        async def pre(store,url):
            nonlocal denials
            async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10) as raw_client:
                req={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}
                assert (await raw_client.post(url,json=req,headers={"Host":HOST})).status_code==401;denials+=1
                assert (await raw_client.post(url,json=req,headers=hdr("outside@example.invalid","outsider"))).status_code==401;denials+=1
            async with httpx2.AsyncClient(verify=trust,trust_env=False,headers=hdr(),timeout=10) as ha,httpx2.AsyncClient(verify=trust,trust_env=False,headers=hdr(B,SUBB),timeout=10) as hb:
                async with Client(streamable_http_client(url,http_client=ha)) as a,Client(streamable_http_client(url,http_client=hb)) as b:
                    assert {x.name for x in (await a.list_tools()).tools}=={"search","fetch","discover_publications","describe_publication"}
                    for c in (a,b):
                        assert (await invoke(c,"search",{"query":"adaptive role assignment"})).structured_content=={"results":[]}
                        assert (await invoke(c,"discover_publications",{"query":"role assignment"})).structured_content["publications"]
                    assert store.status(A)["subject"]==SUBA and store.status(B)["subject"]==SUBB
                    saved=plan(old,new);apply(old,new,saved,ok=False) # actual listener occupies port
                    assert store.status(A)["metadata"]==1
                    # Invalidate plan by real subsequent tool usage.
                    assert (await invoke(a,"describe_publication",{"doi":"10.3390/app162010298"})).structured_content["publication"]
                    return saved
        with serving(old) as (store,url):
            stale=asyncio.run(pre(store,url))
            before={x:store.status(x) for x in (A,B)}
        apply(old,new,stale,ok=False)
        p=plan(old,new);apply(old,new,p)
        try:Store(read_config(old).database,read_config(old).authority,{})
        except ValueError:checks.append("old-origin-config-refused-after-atomic-rotation")
        else:raise AssertionError("Stale config accepted")
        new_settings=read_config(new);store=Store(new_settings.database,new_settings.authority,rows)
        assert all(store.status(x)==before[x] for x in (A,B))
        checks.append("rotation-preserved-identities-counters-no-grants")
        scopes={
            A:[e.id for e in rows.values() if e.doi in {"10.3390/app162010298","10.3390/buildings13020482","10.3390/electronics13020313"}],
            B:[e.id for e in rows.values() if e.doi in {"10.3390/math10101675","10.3390/app132212483"}],
        }
        first_fetched=None
        async def evidence_round(store,url):
            nonlocal fetch_exact,first_fetched,denials
            async with httpx2.AsyncClient(verify=trust,trust_env=False,headers=hdr(),timeout=10) as ha,httpx2.AsyncClient(verify=trust,trust_env=False,headers=hdr(B,SUBB),timeout=10) as hb:
                async with Client(streamable_http_client(url,http_client=ha)) as a,Client(streamable_http_client(url,http_client=hb)) as b:
                    assert (await invoke(a,"search",{"query":"10.3390/app162010298"})).structured_content=={"results":[]}
                    assert store.status(A)["scope_count"]==0
                    # Use actual administrator CLI, not implicit allowlist.
                    for email,sub in ((A,SUBA),(B,SUBB)):
                        ids=[v for eid in scopes[email] for v in ("--evidence-id",eid)]
                        op(new,"scope","--email",email,"--subject",sub,"--review","local-ccby-test",*ids,"--confirm","APPROVE EXCERPT SCOPE")
                    assert (await invoke(b,"search",{"query":"10.3390/app162010298"})).structured_content=={"results":[]}
                    assert (await invoke(a,"search",{"query":"10.3390/math10101675"})).structured_content=={"results":[]}
                    for c,doi in ((a,"10.3390/app162010298"),(a,"10.3390/buildings13020482"),(a,"10.3390/electronics13020313"),(b,"10.3390/math10101675"),(b,"10.3390/app132212483")):
                        sr=await invoke(c,"search",{"query":doi});found=sr.structured_content["results"];assert found and all(rows[q["id"]].doi==doi for q in found)
                        e=rows[found[0]["id"]]
                        fr=await invoke(c,"fetch",{"id":e.id});assert fr.structured_content==e.document() and sha(fr.structured_content["text"].encode())==provenance[e.id]["text_sha256"]
                        fetch_exact+=1
                        if first_fetched is None:first_fetched=e.id
                        observed[doi]={"physical_page":e.page,"edition":e.edition,"id":e.id,"span_sha256":sha(e.text.encode())}
                    assert (await invoke(b,"fetch",{"id":first_fetched})).is_error
                    assert (await invoke(a,"fetch",{"id":first_fetched})).is_error
                    # Real natural-language multi-source question under scope.
                    q=await invoke(a,"search",{"query":"When should role assignments adapt as project responsibilities and task requirements change?"})
                    assert q.structured_content["results"] and all(r["id"] in scopes[A] for r in q.structured_content["results"])
                    # First discover a B item, withdraw scope, deny same-session.
                    s=await invoke(b,"search",{"query":"10.3390/app132212483"})
                    candidate=next(r["id"] for r in s.structured_content["results"] if r["id"]!=observed["10.3390/app132212483"]["id"])
                    op(new,"scope","--email",B,"--subject",SUBB,"--review","scope-withdrawal","--confirm","APPROVE EXCERPT SCOPE")
                    assert (await invoke(b,"fetch",{"id":candidate})).is_error
                    op(new,"revoke","--email",B,"--confirm","REVOKE INVITATION")
                    try:r=await invoke(b,"search",{"query":"10.3390/app132212483"})
                    except Exception:pass
                    else:assert r.is_error or not r.structured_content.get("results")
                    async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10) as rc:
                        x=await rc.post(url,headers=hdr(B,SUBB),json={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}});assert x.status_code==401;denials+=1
        with serving(new) as (store,url):
            asyncio.run(evidence_round(store,url));state={x:store.status(x) for x in (A,B)}
        assert state[B]["enabled"]==0 and state[A]["fetches"]==4 and state[B]["fetches"]==4
        checks.append("actual-five-paper-exact-wire-fetch-and-isolation")
        p=plan(new,old);apply(new,old,p)
        store=Store(read_config(old).database,read_config(old).authority,{})
        for x in (A,B):
            after=store.status(x)
            assert after==state[x]|{"scope_count":0}
        checks.append("rollback-preserved-counters-and-revocation-and-withdrew-grants")
        # A second transition back to same eligible pack cannot reset a budget
        # or re-enable a revoked identity. Previously fetched ID remains denied.
        p=plan(old,new);apply(old,new,p)
        op(new,"scope","--email",A,"--subject",SUBA,"--review","approved-test-again","--evidence-id",first_fetched,"--confirm","APPROVE EXCERPT SCOPE")
        async def replay(store,url):
            async with httpx2.AsyncClient(verify=trust,trust_env=False,headers=hdr(),timeout=10) as ha:
                async with Client(streamable_http_client(url,http_client=ha)) as a:
                    e=rows[first_fetched]
                    assert (await invoke(a,"search",{"query":e.doi})).structured_content["results"]==[e.listing()]
                    assert (await invoke(a,"fetch",{"id":e.id})).is_error
                    assert store.status(A)["fetches"]==state[A]["fetches"]+1 and store.status(B)["enabled"]==0
        with serving(new) as (store,url):asyncio.run(replay(store,url))
        checks.append("reactivation-cannot-replay-consumed-evidence")
        # Leave isolated fixture at empty metadata authority; temporary state
        # disappears when this test ends, never used for a real deployment.
        p=plan(new,old);apply(new,old,p)
    return {"source_count":5,"release_sha256":sha(raw),"actual_sdk_tool_attempts":sdk,"actual_operator_cli_subprocesses":cli_count,"raw_auth_401_controls":denials,"exact_public_evidence_fetches":fetch_exact,"checks":checks,"five_doi_receipts":observed,"real_tls_loopback":True,"mock_identity":True,"actual_invitees":False,"live_deployment_changed":False,"private_corpus_read":False,"model_calls":0}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--release-directory",required=True,type=Path);p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    r=run(a.release_directory)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True);f.write("\n")
    print(json.dumps({k:v for k,v in r.items() if k!="five_doi_receipts"}))
