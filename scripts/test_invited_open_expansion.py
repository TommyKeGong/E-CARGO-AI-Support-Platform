"""Actual loopback HTTPS/MCP for new six-source packs; simulated identities only."""
from __future__ import annotations
import argparse,asyncio,json,os,socket,ssl,subprocess,sys,tempfile,time
from contextlib import contextmanager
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
from app.evidence.invited_release_rotation import CONFIRM
from app.evidence.owner_private_scope import canonical,sha
from app.evidence.public_bibliography import PublicBibliography
from app.evidence.remote_transport import server_config

def run(b,c):
    records=[json.loads((d/"release-receipt.json").read_bytes()) for d in (b,c)]
    br,cr=records
    assert br["excerpts"]==284 and cr["excerpts"]==330 and cr["previous_release_sha256"]==br["release_sha256"] and br["catalog_sha256"]==cr["catalog_sha256"]
    counts={"sdk":0,"cli":0,"exact_fetch":0,"raw_401":0};observed=[]
    with tempfile.TemporaryDirectory(prefix="oa-expansion-tls-") as td:
        root=Path(td);private_dir(root);ca,res,_=certs(root)
        if os.name=="posix":
            for p in root.iterdir():p.chmod(0o600)
        cat=root/"catalog.json";catsha=write(cat,(b/"catalog.json").read_bytes());assert catsha==br["catalog_sha256"]
        paths=[root/"release-b.json",root/"release-c.json"]
        actual={}
        for d,p,r in zip((b,c),paths,records):
            h=write(p,(d/"release.json").read_bytes());assert h==r["release_sha256"]
            actual[r["stage"]]=read_release(p,h)
        rb,rc=actual["B"],actual["C"]
        assert set(rb)<set(rc) and all(rb[k]==rc[k] for k in rb)
        prov={x["id"]:x for x in cr["crosswalk"]}
        for e in rc.values():assert sha(e.text.encode())==prov[e.id]["text_sha256"] and e.locator==prov[e.id]["locator"] and e.edition==prov[e.id]["edition"] and e.page==prov[e.id]["physical_page"]
        new=set(rc)-set(rb);assert len(new)==46
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        async def getkey(kid):
            if kid!="fixture":raise ValueError("No fixture key")
            return key.public_key()
        def headers(email,sub):
            t=int(time.time());a=jwt.encode(dict(iss=ISSUER,aud=[AUD],email=email,sub=sub,type="app",iat=t,nbf=t-1,exp=t+240),key,algorithm="RS256",headers={"kid":"fixture","typ":"JWT"})
            return {"Host":HOST,"Cf-Access-Jwt-Assertion":a,"Accept":"application/json, text/event-stream"}
        trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(ca))
        with socket.socket() as ss:ss.bind(("127.0.0.1",0));port=ss.getsockname()[1]
        confb=root/"config-b.json";confc=root/"config-c.json"
        write(confb,canonical(dict(profile=PROFILE,resource=RESOURCE,issuer=ISSUER,audience=AUD,listen_port=port,catalog=cat.name,catalog_sha256=catsha,release=paths[0].name,release_sha256=br["release_sha256"],database="db.sqlite",server_certificate=res[0].name,server_private_key=res[1].name)))
        def cli(module,*args,ok=True):
            counts["cli"]+=1
            proc=subprocess.run([sys.executable,"-B","-m","app.evidence."+module,*map(str,args)],env=os.environ|{"PYTHONPATH":str(Path(__file__).resolve().parents[1]/"backend")},capture_output=True,text=True,timeout=30)
            assert (proc.returncode==0)==ok,(module,proc.returncode,proc.stderr[:200])
            return json.loads(proc.stdout) if proc.stdout.strip() else None
        def op(config,*args):return cli("invited_cf_access","--config",config,"--enable-invited-origin",*args)
        def rotate(*args):return cli("invited_release_rotation","--current",confb,"--target",confc,*args)
        def scope(config,email,sub,ids):
            return op(config,"scope","--email",email,"--subject",sub,"--review","independent-public-fixture",*[v for i in ids for v in ("--evidence-id",i)],"--confirm","APPROVE EXCERPT SCOPE")
        async def call(client,name,params):
            counts["sdk"]+=1;return await client.call_tool(name,params)
        @contextmanager
        def server(config):
            s=read_config(config);rows=read_release(s.release,s.release_sha256);store=Store(s.database,s.authority,rows)
            app=assemble(s,store,rows,PublicBibliography(s.catalog,s.catalog_sha256),key_loader=getkey)
            with socket.socket() as sock:
                if os.name=="posix":sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                sock.bind(("127.0.0.1",port));sock.listen(16)
                uv=uvicorn.Server(server_config(app,SimpleNamespace(managed=s,listen_port=port)))
                with listener(uv,sock):yield store,f"https://127.0.0.1:{port}/mcp"
        op(confb,"init")
        for email in (A,B):op(confb,"invite","--email",email,"--approval","synthetic-only","--hours","1","--confirm","APPROVE INVITATION")
        rotate("stage","--release",paths[1],"--release-sha256",cr["release_sha256"])
        first=None
        async def round_b(store,url):
            nonlocal first
            async with httpx2.AsyncClient(verify=trust,trust_env=False,headers=headers(A,SUBA),timeout=10) as ha,httpx2.AsyncClient(verify=trust,trust_env=False,headers=headers(B,SUBB),timeout=10) as hb:
                async with Client(streamable_http_client(url,http_client=ha)) as a,Client(streamable_http_client(url,http_client=hb)) as b:
                    doi="10.26599/tst.2023.9010145"
                    for client in (a,b):
                        assert (await call(client,"describe_publication",{"doi":doi})).structured_content["publication"]["doi"]==doi
                        assert (await call(client,"search",{"query":doi})).structured_content=={"results":[]}
                    scope(confb,A,SUBA,[e.id for e in rb.values() if e.doi==doi])
                    scope(confb,B,SUBB,[e.id for e in rb.values() if e.doi=="10.3390/math10101675"])
                    assert (await call(b,"search",{"query":doi})).structured_content=={"results":[]}
                    res=await call(a,"search",{"query":doi+" cooperation conflict qualification"})
                    found=res.structured_content["results"];assert found and all(rb[x["id"]].doi==doi for x in found)
                    first=found[0]["id"];e=rb[first];r=await call(a,"fetch",{"id":first})
                    assert r.structured_content==e.document();counts["exact_fetch"]+=1
                    observed.append({"phase":"B","doi":e.doi,"id":e.id,"edition":e.edition,"physical_page":e.page,"span_sha256":sha(e.text.encode())})
                    assert (await call(b,"fetch",{"id":first})).is_error
        with server(confb) as (store,url):
            asyncio.run(round_b(store,url));state={e:store.status(e) for e in (A,B)}
        plan=rotate("plan","--review","rotate-public-fixture")
        rotate("apply","--review","rotate-public-fixture","--expect-plan-sha256",plan["plan_sha256"],"--confirm",CONFIRM)
        assert first
        async def round_c(store,url):
            assert all(store.status(e)==state[e]|{"scope_count":0} for e in (A,B))
            async with httpx2.AsyncClient(verify=trust,trust_env=False,headers=headers(A,SUBA),timeout=10) as ha,httpx2.AsyncClient(verify=trust,trust_env=False,headers=headers(B,SUBB),timeout=10) as hb:
                async with Client(streamable_http_client(url,http_client=ha)) as a,Client(streamable_http_client(url,http_client=hb)) as b:
                    assert (await call(a,"search",{"query":"10.26599/tst.2023.9010145"})).structured_content=={"results":[]}
                    scope(confc,A,SUBA,[first,*sorted(new)])
                    first_ev=rc[first]
                    assert (await call(a,"search",{"query":first_ev.doi})).structured_content["results"]==[first_ev.listing()]
                    assert (await call(a,"fetch",{"id":first})).is_error
                    for doi in ("10.3390/buildings13020482","10.3390/electronics13020313"):
                        assert (await call(b,"search",{"query":doi})).structured_content=={"results":[]}
                        r=await call(a,"search",{"query":doi});found=r.structured_content["results"];assert found and all(x["id"] in new for x in found)
                        e=rc[found[0]["id"]];f=await call(a,"fetch",{"id":e.id});assert f.structured_content==e.document()
                        counts["exact_fetch"]+=1;observed.append({"phase":"C","doi":doi,"id":e.id,"edition":e.edition,"physical_page":e.page,"span_sha256":sha(e.text.encode())})
                    op(confc,"revoke","--email",A,"--confirm","REVOKE INVITATION")
                    async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10) as raw:
                        r=await raw.post(url,json={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}},headers=headers(A,SUBA));assert r.status_code==401;counts["raw_401"]+=1
        with server(confc) as (store,url):asyncio.run(round_c(store,url))
    return {"B_release_sha256":br["release_sha256"],"C_release_sha256":cr["release_sha256"],"B_ids_unchanged_in_C":284,"C_added_ids":46,"verified_passage_receipts":observed,"counts":counts,"real_tls_loopback":True,"actual_invited_users":False,"model_calls":0,"live_changed":False}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for key in ("b","c","out"):p.add_argument("--"+key,required=True,type=Path)
    a=p.parse_args();r=run(a.b,a.c)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True);f.write("\n")
    print(json.dumps({k:v for k,v in r.items() if k!="verified_passage_receipts"}))
