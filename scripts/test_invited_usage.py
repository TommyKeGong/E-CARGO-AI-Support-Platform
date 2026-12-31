"""Run actual local TLS/MCP calls and optional private usage migration."""
from __future__ import annotations
import argparse,asyncio,json,os,socket,ssl,subprocess,sys,tempfile,time
from pathlib import Path
from types import SimpleNamespace
import httpx2,jwt,uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from test_owner_private_remote import certs,listener
from test_invited_cf_access import private_dir,write
from test_invited_open_evidence import HOST,RESOURCE,ISSUER,AUD,A,B,SUBA,SUBB
from app.evidence.invited_cf_access import PROFILE,Store,Service,assemble,read_config,read_release
from app.evidence.invited_usage import CONFIRM,KINDS,summary
from app.evidence.owner_private_scope import canonical
from app.evidence.public_bibliography import PublicBibliography
from app.evidence.remote_transport import server_config

def run(candidate,baseline):
    counts={"cli":0,"sdk":0,"exact_fetch":0,"raw_401":0};checks=[]
    with tempfile.TemporaryDirectory(prefix="invited-usage-") as td:
        root=Path(td);private_dir(root);ca,res,_=certs(root)
        if os.name=="posix":
            for p in root.iterdir():p.chmod(0o600)
        cat=root/"catalog.json";catsha=write(cat,(candidate/"catalog.json").read_bytes())
        rel=root/"release.json";relsha=write(rel,(candidate/"release.json").read_bytes())
        rows=read_release(rel,relsha);assert len(rows)==284
        with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
        f=root/"config.json";write(f,canonical(dict(profile=PROFILE,resource=RESOURCE,issuer=ISSUER,audience=AUD,listen_port=port,catalog=cat.name,catalog_sha256=catsha,release=rel.name,release_sha256=relsha,database="db.sqlite",server_certificate=res[0].name,server_private_key=res[1].name)))
        cfg=read_config(f)
        def cli(module,*args,ok=True):
            counts["cli"]+=1
            r=subprocess.run([sys.executable,"-B","-m","app.evidence."+module,"--config",str(f),*map(str,args)],env=os.environ|{"PYTHONPATH":str(Path(__file__).resolve().parents[1]/"backend")},capture_output=True,text=True,timeout=30)
            assert (r.returncode==0)==ok,(module,r.returncode,r.stderr[:180]);return json.loads(r.stdout) if r.stdout.strip() else None
        def op(*args):return cli("invited_cf_access","--enable-invited-origin",*args)
        def usage(*args,ok=True):return cli("invited_usage",*args,ok=ok)
        op("init")
        for email in (A,B):op("invite","--email",email,"--approval","fixture-only","--hours","1","--confirm","APPROVE INVITATION")
        store=Store(cfg.database,cfg.authority,rows);pa=store.enroll(A,SUBA)[0];pb=store.enroll(B,SUBB)[0]
        doi="10.26599/tst.2023.9010145";item=next(e for e in rows.values() if e.doi==doi)
        store.set_scope(A,SUBA,"fixture",[item.id]);catalog=PublicBibliography(cfg.catalog,cfg.catalog_sha256);service=Service(store,rows,catalog)
        assert service.describe(pa,doi)["publication"] and not service.search(pb,doi)["results"]
        z=usage("summary");assert not z["tracking_available"] and z["response_commits"] is None and z["lifetime_charged_attempts_and_characters"]["metadata"]==1
        plan=usage("plan","--review","fixture")
        assert service.describe(pb,doi)["publication"]
        def enable(p,ok=True):return usage("enable","--review","fixture","--expect-plan-sha256",p["plan_sha256"],"--confirm",CONFIRM,ok=ok)
        enable(plan,False)
        plan=usage("plan","--review","fixture")
        with socket.socket() as held:
            held.bind(("127.0.0.1",port));held.listen(1);enable(plan,False)
        before={x:store.status(x) for x in (A,B)}
        a=enable(plan);assert a["enabled"] and not a["retroactive"]
        assert all(store.status(x)==before[x] for x in (A,B))
        z=usage("summary");assert z["tracking_available"] and set(z["response_commits"].values())=={0}
        enable(plan,False);checks.append("migration-stale-active-origin-repeated-refused-and-lifetime-state-preserved")
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        async def getkey(kid):
            if kid!="fixture":raise ValueError("No fixture key")
            return key.public_key()
        def header(email,sub):
            t=int(time.time());token=jwt.encode(dict(iss=ISSUER,aud=[AUD],email=email,sub=sub,type="app",iat=t,nbf=t-1,exp=t+180),key,algorithm="RS256",headers={"kid":"fixture","typ":"JWT"})
            return {"Host":HOST,"Cf-Access-Jwt-Assertion":token,"Accept":"application/json, text/event-stream"}
        trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(ca))
        async def exercise(url):
            for em,sub in ((A,SUBA),(B,SUBB)):
                async with httpx2.AsyncClient(verify=trust,trust_env=False,headers=header(em,sub),timeout=10) as http:
                    async with Client(streamable_http_client(url,http_client=http)) as c:
                        async def call(tool,args):counts["sdk"]+=1;return await c.call_tool(tool,args)
                        assert (await call("discover_publications",{"query":doi})).structured_content["publications"]
                        assert not (await call("discover_publications",{"query":"noresultsqwertyasdf"})).structured_content["publications"]
                        assert (await call("describe_publication",{"doi":doi})).structured_content["publication"]["doi"]==doi
                        assert (await call("describe_publication",{"doi":"10.9999/unavailable"})).structured_content["publication"] is None
                        result=(await call("search",{"query":doi})).structured_content["results"]
                        if em==A:
                            assert result==[item.listing()]
                            assert (await call("fetch",{"id":item.id})).structured_content==item.document();counts["exact_fetch"]+=1
                        else:assert not result
                        assert not (await call("search",{"query":"noresultsqwertyasdf"})).structured_content["results"]
                        assert (await call("fetch",{"id":item.id})).is_error
            store.revoke(B)
            async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10) as raw:
                r=await raw.post(url,json={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}},headers=header(B,SUBB));assert r.status_code==401;counts["raw_401"]+=1
        app=assemble(cfg,store,rows,catalog,key_loader=getkey)
        with socket.socket() as sock:
            if os.name=="posix":sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            sock.bind(("127.0.0.1",port));sock.listen(16)
            server=uvicorn.Server(server_config(app,SimpleNamespace(managed=cfg,listen_port=port)))
            with listener(server,sock):asyncio.run(exercise(f"https://127.0.0.1:{port}/mcp"))
        final=usage("summary")
        assert final["response_commits"]==dict(zip(KINDS,(2,2,1,1)))
        assert final["distinct_invitation_response_commits"]==dict(zip(KINDS,(2,2,1,1)))
        assert final["bound_invitations"]==2 and final["bound_active_invitations"]==1
        assert summary(f)==final and not final["client_receipt_or_model_usage_verified"]
        assert A not in json.dumps(final) and B not in json.dumps(final)
        with Store(cfg.database,cfg.authority,rows).tx() as c:
            assert [x[1] for x in c.execute("PRAGMA table_info(invited_usage_success)")]==["id",*KINDS]
            assert len(c.execute("SELECT * FROM invited_usage_success").fetchall())==2
        checks.append("successful-nonempty-only-replay-and-revocation-retained-without-query-body-or-identity-output")
        # Body release rollback does not mean reset of usage or replay state.
        from app.evidence.invited_release_rotation import stage,plan as rotate_plan,apply as rotate_apply,CONFIRM as ROTATE
        oldrel=root/"prior-release.json";oldsha=write(oldrel,(baseline/"release.json").read_bytes());target=root/"target.json"
        stage(f,target,oldrel,oldsha);rp=rotate_plan(f,target,"fixture-rotation")
        rotate_apply(f,target,"fixture-rotation",rp["plan_sha256"],ROTATE)
        assert summary(target)==final
        assert Store(read_config(target).database,read_config(target).authority,read_release(oldrel,oldsha)).status(B)["enabled"]==0
        checks.append("body-rollback-preserves-usage-epoch-counts-and-revocation")
    # Epoch and wall clock removed for deterministic receipt.
    final.pop("since")
    return {"checks":checks,"counts":counts,"summary":final,"fixture_identity_only":True,"actual_invitee_grants":0,"live_changed":False}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--candidate",type=Path,required=True);p.add_argument("--baseline",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    r=run(a.candidate,a.baseline)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True);f.write("\n")
    print(json.dumps(r,sort_keys=True))
