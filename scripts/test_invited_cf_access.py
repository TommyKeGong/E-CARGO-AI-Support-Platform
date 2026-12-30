"""Actual local HTTPS + MCP SDK, with simulated Cloudflare identity, no real host."""
from __future__ import annotations
import asyncio,json,os,socket,ssl,subprocess,sys,tempfile,time
from pathlib import Path
from types import SimpleNamespace

import httpx2,jwt,uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from test_owner_private_remote import certs,listener
from app.evidence.invited_cf_access import PROFILE,RELEASE_SCHEMA,Store,assemble,read_config,read_release
from app.evidence.owner_private_scope import canonical,sha
from app.evidence.public_bibliography import PublicBibliography
from app.evidence.remote_transport import server_config
from app.evidence.service import Evidence
from dataclasses import asdict

HOST="mcp-invited-test.example.invalid"
RESOURCE="https://"+HOST+"/mcp"
ISSUER="https://fixture.cloudflareaccess.com"
AUD="a"*64
A="alice@example.invalid";B="bob@example.invalid"
SUBA="fixture-alice";SUBB="fixture-bob"

def private_dir(root):
    if os.name=="nt":
        sid=subprocess.check_output(["whoami","/user","/fo","csv","/nh"],text=True).strip().split('","')[-1].strip('"')
        subprocess.run(["icacls",str(root),"/inheritance:r","/grant:r","*"+sid+":(OI)(CI)F","*S-1-5-18:(OI)(CI)F","*S-1-5-32-544:(OI)(CI)F"],check=True,capture_output=True)
        subprocess.run(["icacls",str(root),"/setowner","*"+sid],check=True,capture_output=True)
    else:root.chmod(0o700)

def write(path,data):
    path.write_bytes(data)
    if os.name=="posix":path.chmod(0o600)
    return sha(data)

def run():
    sdk=0;denials=0;cli_calls=0
    with tempfile.TemporaryDirectory(prefix="invited-mcp-fixture-") as td:
        root=Path(td);private_dir(root)
        ca,res,_=certs(root)
        if os.name=="posix":
            for path in root.iterdir():path.chmod(0o600)
        rows=[]
        for i in range(14):
            e=Evidence(f"synthetic-{i:02d}","fictional-edition","synthetic:p1:0-12",f"Fictional test item {i}",f"fictional unique evidence {i}",f"https://doi.org/10.9999/fictional-{i}",1,f"10.9999/fictional-{i}",None,"Generated QA fixture; no real scholarly source","https://creativecommons.org/licenses/by/4.0/")
            rows.append(e)
        pack={"schema":RELEASE_SCHEMA,"review_reference":"synthetic-fixture-not-real-license","excerpts":[{"evidence":{k:v for k,v in asdict(e).items() if k!="isbn"},"license_review":"synthetic-test-only","transfer_approved":True} for e in rows]}
        pack_path=root/"release.json";pack_sha=write(pack_path,canonical(pack))
        bad=json.loads(canonical(pack));bad["excerpts"][0]["transfer_approved"]=False;badpath=root/"bad.json";badsha=write(badpath,canonical(bad))
        try:read_release(badpath,badsha)
        except ValueError:pass
        else:raise AssertionError("Unapproved transfer accepted")
        bad["excerpts"][0]["transfer_approved"]=True
        bad["excerpts"][0]["evidence"]["license_url"]="https://license.example.invalid/private"
        badsha=write(badpath,canonical(bad))
        try:read_release(badpath,badsha)
        except ValueError:pass
        else:raise AssertionError("Private license accepted")
        cat=root/"catalog.json";catsha=write(cat,canonical({"schema":"ecargo-public-bibliography-v1","scope":"public_metadata_only","publications":[{"doi":e.doi,"title":e.title,"authors":["Fictional Author"],"publisher":"Test fixture","year":2026,"license_class":"other-or-unverified"} for e in rows]}))
        signer=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        other=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        async def getkey(kid):
            if kid!="fixture":raise ValueError("Unknown signing key")
            return signer.public_key()
        def assertion(email=A,sub=SUBA,key=signer,**changes):
            now=int(time.time())
            return jwt.encode(dict(iss=ISSUER,aud=[AUD],email=email,sub=sub,type="app",iat=now,nbf=now-1,exp=now+300)|changes,key,algorithm="RS256",headers={"kid":"fixture","typ":"JWT"})
        trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(ca))
        config=root/"config.json"
        def cli(*args,ok=True):
            nonlocal cli_calls
            proc=subprocess.run([sys.executable,"-B","-m","app.evidence.invited_cf_access","--config",str(config),"--enable-invited-origin",*args],env=os.environ|{"PYTHONPATH":str(Path(__file__).resolve().parents[1]/"backend")},capture_output=True,text=True,timeout=45)
            cli_calls+=1
            assert (proc.returncode==0)==ok,(args,proc.returncode,proc.stderr)
            return proc.stdout
        guide=root/"Connect.html";guide_sha=write(guide,b"<!doctype html><title>Synthetic guide</title>")
        qr=root/"Connect-QR.svg";qr_sha=write(qr,b"<svg xmlns=\"http://www.w3.org/2000/svg\"></svg>")
        def settings(port):
            write(config,canonical(dict(profile=PROFILE,resource=RESOURCE,issuer=ISSUER,audience=AUD,listen_port=port,catalog=cat.name,catalog_sha256=catsha,release=pack_path.name,release_sha256=pack_sha,database="invites.sqlite",server_certificate=res[0].name,server_private_key=res[1].name,guide=guide.name,guide_sha256=guide_sha,guide_qr=qr.name,guide_qr_sha256=qr_sha)))
            return read_config(config)
        def h(token=None):
            out={"Host":HOST,"Accept":"application/json, text/event-stream"}
            if token:out["Cf-Access-Jwt-Assertion"]=token
            return out
        async def call(cl,tool,args):
            nonlocal sdk
            sdk+=1
            return await cl.call_tool(tool,args)
        async def first(url):
            nonlocal denials
            async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10) as http:
                body={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}
                invalid=[h(),h(assertion("unknown@example.invalid","unknown")),h(assertion(aud=["b"*64])),h(assertion(exp=int(time.time())-10)),h(assertion(key=other)),h(assertion(type="service")),h(assertion(iss="https://other.cloudflareaccess.com")),h(assertion())|{"Authorization":"Bearer not-edge-oauth"}]
                for headers in invalid:
                    r=await http.post(url,json=body,headers=headers);assert r.status_code==401;denials+=1
                base=url.removesuffix("/mcp")
                for path in ("/connect","/Connect-QR.svg"):
                    rr=await http.get(base+path,headers=h());assert rr.status_code==401;denials+=1
                    rr=await http.get(base+path,headers=h(assertion("unknown@example.invalid","unknown")));assert rr.status_code==401;denials+=1
                rr=await http.get(base+"/connect",headers=h(assertion()));assert rr.status_code==200 and rr.content==guide.read_bytes() and "no-store" in rr.headers["cache-control"]
                rr=await http.get(base+"/Connect-QR.svg",headers=h(assertion(B,SUBB)));assert rr.status_code==200 and rr.content==qr.read_bytes()
                rr=await http.post(base+"/connect",headers=h(assertion()));assert rr.status_code==404
            async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10,headers=h(assertion())) as ha,httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10,headers=h(assertion(B,SUBB))) as hb:
                async with Client(streamable_http_client(url,http_client=ha)) as a, Client(streamable_http_client(url,http_client=hb)) as b:
                    assert {x.name for x in (await a.list_tools()).tools}=={"search","fetch","discover_publications","describe_publication"}
                    assert(await call(a,"search",{"query":rows[0].doi})).structured_content=={"results":[]}
                    assert (await call(a,"describe_publication",{"doi":rows[0].doi})).structured_content["publication"]["doi"]==rows[0].doi
                    assert (await call(b,"search",{"query":rows[12].doi})).structured_content=={"results":[]}
                    assert store.status(A)["subject"]==SUBA and store.status(B)["subject"]==SUBB
                    cli("scope","--email",A,"--subject","wrong","--review","fixture", "--evidence-id",rows[0].id,"--confirm","APPROVE EXCERPT SCOPE",ok=False)
                    cli("scope","--email",A,"--subject",SUBA,"--review","fixture","--evidence-id","ev1_"+"0"*64,"--confirm","APPROVE EXCERPT SCOPE",ok=False)
                    store.set_scope(A,SUBA,"fixture",[x.id for x in rows[:12]])
                    cli("scope","--email",B,"--subject",SUBB,"--review","fixture","--evidence-id",rows[12].id,"--evidence-id",rows[13].id,"--confirm","APPROVE EXCERPT SCOPE")
                    assert (await call(b,"search",{"query":rows[0].doi})).structured_content=={"results":[]}
                    assert (await call(b,"fetch",{"id":rows[0].id})).is_error
                    # A has 12 successful fetches; B's same-ID denial is not charged to A.
                    for e in rows[:12]:
                        sr=await call(a,"search",{"query":e.doi})
                        assert sr.structured_content["results"]==[e.listing()]
                        fr=await call(a,"fetch",{"id":e.id})
                        assert fr.structured_content==e.document()
                    assert store.status(A)["fetches"]==12
                    assert store.status(B)["fetches"]==1
                    sr=await call(b,"search",{"query":rows[12].doi});assert sr.structured_content["results"]==[rows[12].listing()]
                    fr=await call(b,"fetch",{"id":rows[12].id});assert fr.structured_content==rows[12].document()
                    assert (await call(a,"fetch",{"id":rows[0].id})).is_error
                    # Different signed subject with otherwise permitted email does not enroll.
                    async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10) as http:
                        rr=await http.post(url,json=body,headers=h(assertion(A,"new-subject")));assert rr.status_code==401;denials+=1
                    # Remove one scope after discovery; same connection cannot fetch it.
                    sr=await call(b,"search",{"query":rows[13].doi});assert sr.structured_content["results"]
                    store.set_scope(B,SUBB,"fixture-reduced",[rows[12].id])
                    assert (await call(b,"fetch",{"id":rows[13].id})).is_error
        async def second(url):
            async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10,headers=h(assertion())) as ha,httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10,headers=h(assertion(B,SUBB))) as hb:
                async with Client(streamable_http_client(url,http_client=ha)) as a,Client(streamable_http_client(url,http_client=hb)) as b:
                    assert (await call(a,"fetch",{"id":rows[1].id})).is_error
                    assert store.status(A)["fetches"]==12
                    assert (await call(b,"search",{"query":rows[12].doi})).structured_content["results"]
                    assert (await call(b,"fetch",{"id":rows[12].id})).is_error # replay remains denied after restart
                    cli("revoke","--email",B,"--confirm","REVOKE INVITATION")
                    # Same live SDK connection is denied at HTTP layer after revocation.
                    try:result=await call(b,"search",{"query":rows[12].doi})
                    except Exception:pass
                    else:assert result.is_error or not result.structured_content.get("results")
                    assert (await call(a,"describe_publication",{"doi":rows[0].doi})).structured_content["publication"]
        for cycle,exercise in enumerate((first,second)):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0));sock.listen(16);port=sock.getsockname()[1];s=settings(port)
                if cycle==0:
                    read_release(s.release,s.release_sha256);PublicBibliography(s.catalog,s.catalog_sha256).ready()
                    Store.initialize(root/"preflight.sqlite",s.authority);Store(root/"preflight.sqlite",s.authority,[])
                    cli("init");cli("invite","--email",A,"--approval","fixture-a","--hours","1","--confirm","APPROVE INVITATION")
                    cli("invite","--email",B,"--approval","fixture-b","--hours","1","--confirm","APPROVE INVITATION")
                    cli("invite","--email","unknown@example.invalid","--approval","fixture","--hours","1","--confirm","NO",ok=False)
                    cli("invite","--email",A,"--approval","fixture","--hours","1","--confirm","APPROVE INVITATION",ok=False)
                data=read_release(pack_path,pack_sha);catalog=PublicBibliography(cat,catsha)
                store=Store(s.database,s.authority,data)
                app=assemble(s,store,data,catalog,key_loader=getkey)
                server=uvicorn.Server(server_config(app,SimpleNamespace(managed=s,listen_port=port)))
                with listener(server,sock):asyncio.run(exercise(f"https://127.0.0.1:{port}/mcp"))
        assert store.status(A)["fetches"]==12 and store.status(B)["enabled"]==0
        print(json.dumps(dict(actual_sdk_calls=sdk,raw_auth_denials=denials,operator_cli_processes=cli_calls,identity_isolated=True,protected_guide_and_qr=True,scope_separated=True,persistent_budget=True,replay_and_scope_withdrawal=True,revocation_same_session=True,generated_fixture_only=True,external_transfers=0,model_calls=0,public_listener=False)))

if __name__=="__main__":run()
