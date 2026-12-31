"""Same authorized public-D scope through actual CLI subprocess and HTTPS SDK.

Local STDIO is an explicitly separate test pack, not an export of actual
invitation state; unlike live invited MCP it has no durable transfer budget.
"""
import argparse,asyncio,json,os,socket,ssl,subprocess,sys,tempfile,time
from pathlib import Path
from types import SimpleNamespace
import httpx2,jwt,uvicorn
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from cryptography.hazmat.primitives.asymmetric import rsa
from test_owner_private_remote import certs,listener
from test_invited_cf_access import private_dir,write
from test_invited_open_evidence import HOST,RESOURCE,ISSUER,AUD,A,B,SUBA,SUBB
from app.evidence.invited_cf_access import PROFILE,Store,assemble,read_config,read_release
from app.evidence.owner_private_scope import canonical,sha
from app.evidence.public_bibliography import PublicBibliography
from app.evidence.remote_transport import server_config
from app.evidence.stdio_pack import FORMAT,parse_pack
from query_mcp_evidence_json import read_once
ROOT=Path(__file__).resolve().parents[1]
def run(candidate):
    counts={"cli_subprocess":0,"sdk_read_calls":0,"exact_match":0,"rights_controls":0}
    with tempfile.TemporaryDirectory(prefix="ecargo-cli-mcp-parity-") as td:
        root=Path(td);private_dir(root);ca,res,_=certs(root)
        for p in root.iterdir():p.chmod(0o600)
        cat=root/"catalog.json";rel=root/"release.json";cs=write(cat,(candidate/"catalog.json").read_bytes());rs=write(rel,(candidate/"release.json").read_bytes())
        rows=read_release(rel,rs);assert len(rows)==317
        bysource={}
        for e in rows.values():bysource.setdefault(e.source,[]).append(e)
        sources=list(bysource)
        scope_a=[e for k in sources[:3] for e in bysource[k]][:150] # bounded reviewed fixture
        scope_b=list(bysource[sources[-1]])
        assert len(scope_a)>10 and len(scope_b)>10
        excluded=scope_b[0]
        path=root/"a-pack.json";pathb=root/"b-pack.json"
        def pack(path,principal,allowed,denied=()):
            src={};items=[]
            for e in [*allowed,*denied]:
                src[e.source]=dict(source=e.source,edition=e.edition,title=e.title,url_base=e.url.rsplit("#page=",1)[0],doi=e.doi,isbn=e.isbn,attribution=e.attribution,license_url=e.license_url,external_transfer=True)
                items.append(dict(id=e.id,source=e.source,edition=e.edition,locator=e.locator,page=e.page,text=e.text,text_sha256=sha(e.text.encode()),external_transfer=e in allowed))
            b=canonical(dict(schema=FORMAT,principal=principal,sources=list(src.values()),items=items))
            write(path,b);rs=parse_pack(b,principal)
            assert {r.evidence.id for r in rs if r.external_transfer}=={e.id for e in allowed}
        pack(path,"fixture-a",scope_a,[excluded]);pack(pathb,"fixture-b",scope_b)
        def cli(path,principal,q,select):
            counts["cli_subprocess"]+=1
            proc=subprocess.run([sys.executable,"-B",str(ROOT/"scripts/query_mcp_evidence_json.py"),"--pack",str(path),"--principal",principal,"--query",q,"--select",str(select)],capture_output=True,text=True,timeout=25)
            assert proc.returncode in (0,1),(proc.returncode,proc.stdout[:120],proc.stderr[:120])
            return json.loads(proc.stdout)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0));sock.listen(16);port=sock.getsockname()[1]
            f=root/"config.json";write(f,canonical(dict(profile=PROFILE,resource=RESOURCE,issuer=ISSUER,audience=AUD,listen_port=port,catalog=cat.name,catalog_sha256=cs,release=rel.name,release_sha256=rs,database="db.sqlite",server_certificate=res[0].name,server_private_key=res[1].name)))
            cfg=read_config(f);Store.initialize(cfg.database,cfg.authority);store=Store(cfg.database,cfg.authority,rows)
            for email,sub,scope in ((A,SUBA,scope_a),(B,SUBB,scope_b)):
                store.invite(email,"fixture-only",int(time.time())+600);assert store.enroll(email,sub)
                store.set_scope(email,sub,"synthetic-parity",[e.id for e in scope])
            signer=rsa.generate_private_key(public_exponent=65537,key_size=2048)
            async def key(kid):assert kid=="fixture";return signer.public_key()
            def headers(email,sub):
                now=int(time.time());t=jwt.encode(dict(iss=ISSUER,aud=[AUD],email=email,sub=sub,type="app",iat=now,nbf=now-1,exp=now+240),signer,algorithm="RS256",headers={"kid":"fixture","typ":"JWT"})
                return {"Host":HOST,"Cf-Access-Jwt-Assertion":t}
            trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(ca))
            app=assemble(cfg,store,rows,PublicBibliography(cat,cs),key_loader=key)
            server=uvicorn.Server(server_config(app,SimpleNamespace(managed=cfg,listen_port=port)))
            async def compare():
                url=f"https://127.0.0.1:{port}/mcp"
                async with httpx2.AsyncClient(verify=trust,trust_env=False,headers=headers(A,SUBA),timeout=10) as ha,httpx2.AsyncClient(verify=trust,trust_env=False,headers=headers(B,SUBB),timeout=10) as hb:
                    async with Client(streamable_http_client(url,http_client=ha)) as a,Client(streamable_http_client(url,http_client=hb)) as b:
                        async def match(client,packpath,principal,q,select,expected_status):
                            c=await asyncio.to_thread(cli,packpath,principal,q,select)
                            r=await read_once(client,q,select);counts["sdk_read_calls"]+=1
                            assert c==r and r["status"]==expected_status,(expected_status,c["status"],r["status"])
                            counts["exact_match"]+=1
                            return r
                        first=await match(a,path,"fixture-a",scope_a[0].doi,1,"exact_evidence_not_answered")
                        assert first["evidence"]==rows[first["evidence"]["id"]].document()
                        x=await match(b,pathb,"fixture-b",scope_b[0].doi,1,"exact_evidence_not_answered")
                        assert x["evidence"]==rows[x["evidence"]["id"]].document()
                        await match(a,path,"fixture-a","How do role assignments handle constraints and cooperation?",0,"listed_not_answered")
                        await match(a,path,"fixture-a",excluded.doi,1,"no_visible_results")
                        await match(b,pathb,"fixture-b",scope_a[0].doi,1,"no_visible_results")
                        await match(a,path,"fixture-a","10.9999/fictional-no-hit",1,"no_visible_results")
                        counts["rights_controls"]+=3
                        # Withdraw reviewed scope independently. Local pack is
                        # operator-provisioned; it is NOT a live invitation copy.
                        store.set_scope(A,SUBA,"withdrawn",[]);pack(path,"fixture-a",[],[scope_a[0]])
                        await match(a,path,"fixture-a",scope_a[0].doi,1,"no_visible_results");counts["rights_controls"]+=1
                        assert (await a.call_tool("fetch",{"id":first["evidence"]["id"]})).is_error;counts["rights_controls"]+=1
                        # Wrong declared local principal must not grant access.
                        assert (await asyncio.to_thread(cli,pathb,"wrong-principal",scope_b[0].doi,1))["status"]=="no_visible_results";counts["rights_controls"]+=1
            with listener(server,sock):asyncio.run(compare())
        state=store.status(A);assert state["characters"]>0 and state["scope_count"]==0
    return {**counts,"public_pack_total":317,"same_retrieval_engine":True,"scope_parity_test_only":True,"local_stdio_durable_budget_equivalent":False,"actual_invitees":False,"live_deployment_changed":False,"model_calls":0}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--candidate",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=run(a.candidate)
    with a.out.open("x") as f:json.dump(r,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps(r,sort_keys=True))
