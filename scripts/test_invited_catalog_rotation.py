"""Actual public metadata additive merge and body/catalog authority transition."""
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
from app.evidence.invited_release_rotation import CONFIRM
from app.evidence.invited_catalog_merge import frozen
from app.evidence.owner_private_scope import canonical,sha
from app.evidence.public_bibliography import PublicBibliography
from app.evidence.remote_transport import server_config

def run(a,b,old_count=215,new_count=284,new_doi="10.26599/tst.2023.9010145"):
    counts={"cli":0,"sdk":0,"exact_fetch":0,"raw_401":0};checks=[]
    with tempfile.TemporaryDirectory(prefix="oa-catalog-rotation-") as td:
        root=Path(td);private_dir(root);ca,res,_=certs(root)
        if os.name=="posix":
            for p in root.iterdir():p.chmod(0o600)
        aa=root/"catalog-a.json";bb=root/"catalog-b.json";ha=write(aa,(a/"catalog.json").read_bytes());hb=write(bb,(b/"catalog.json").read_bytes());merged=root/"catalog-merged.json"
        ra=root/"release-a.json";rb=root/"release-b.json";rasha=write(ra,(a/"release.json").read_bytes());rbsha=write(rb,(b/"release.json").read_bytes())
        arows,brows=read_release(ra,rasha),read_release(rb,rbsha)
        assert len(arows)==old_count and len(brows)==new_count and all(arows[k]==brows[k] for k in arows)
        def cli(module,*args,ok=True):
            counts["cli"]+=1
            p=subprocess.run([sys.executable,"-B","-m","app.evidence."+module,*map(str,args)],env=os.environ|{"PYTHONPATH":str(Path(__file__).resolve().parents[1]/"backend")},capture_output=True,text=True,timeout=30)
            assert (p.returncode==0)==ok,(module,p.returncode,p.stderr[:180]);return json.loads(p.stdout) if p.stdout.strip() else None
        def merge(incoming,h,out,ok=True):
            return cli("invited_catalog_merge","--base",aa,"--base-sha256",ha,"--incoming",incoming,"--incoming-sha256",h,"--out",out,ok=ok)
        r=merge(bb,hb,merged);mh=r["catalog_sha256"];assert r["added"]==1 and r["conflicts"]==[]
        assert all(frozen(merged,mh)[k]==v for k,v in frozen(aa,ha).items())
        merge(bb,"0"*64,root/"bad-hash.json",ok=False)
        # Conflicting duplicate is explicitly reported but cannot overwrite.
        d=json.loads(bb.read_bytes());d["publications"][0]["title"]="Fictional conflicting title"
        conflict=root/"conflict.json";h=write(conflict,canonical(d));tmp=root/"merge-conflict.json";j=merge(conflict,h,tmp)
        assert j["conflicts"] and all(frozen(tmp,j["catalog_sha256"])[k]==v for k,v in frozen(aa,ha).items())
        checks.append("public-catalog-addition-preserves-conflicting-base-rows")
        with socket.socket() as sock:sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        initial=root/"initial.json";cat_only=root/"cat-only.json";combined=root/"combined.json"
        write(initial,canonical(dict(profile=PROFILE,resource=RESOURCE,issuer=ISSUER,audience=AUD,listen_port=port,catalog=aa.name,catalog_sha256=ha,release=ra.name,release_sha256=rasha,database="db.sqlite",server_certificate=res[0].name,server_private_key=res[1].name)))
        def op(config,*args):return cli("invited_cf_access","--config",config,"--enable-invited-origin",*args)
        def rotation(f,t,*args,ok=True):return cli("invited_release_rotation","--current",f,"--target",t,*args,ok=ok)
        def act(f,t):
            p=rotation(f,t,"plan","--review","catalog-rotation-fixture")
            rotation(f,t,"apply","--review","catalog-rotation-fixture","--expect-plan-sha256",p["plan_sha256"],"--confirm",CONFIRM)
            return p
        op(initial,"init")
        for email in (A,B):op(initial,"invite","--email",email,"--approval","fixture-only","--hours","1","--confirm","APPROVE INVITATION")
        cfg=read_config(initial);store=Store(cfg.database,cfg.authority,arows)
        principal=store.enroll(A,SUBA)[0];assert store.enroll(B,SUBB)
        store.revoke(B)
        first=next(e for e in arows.values() if e.doi=="10.3390/app162010298")
        store.set_scope(A,SUBA,"fixture",[first.id])
        svc=Service(store,arows,PublicBibliography(cfg.catalog,cfg.catalog_sha256))
        assert svc.search(principal,first.doi)["results"]==[first.listing()] and svc.fetch(principal,first.id)==first.document()
        start={x:store.status(x) for x in (A,B)}
        stage=rotation(initial,cat_only,"stage","--release",ra,"--release-sha256",rasha,"--catalog",merged,"--catalog-sha256",mh);assert not stage["database_changed"]
        # A directly forged target rewriting an existing catalog DOI row fails.
        invalid=root/"invalid-config.json";invalid_doc=json.loads(cat_only.read_bytes());invalid_doc["catalog"]=conflict.name;invalid_doc["catalog_sha256"]=h;write(invalid,canonical(invalid_doc))
        rotation(initial,invalid,"plan","--review","fixture",ok=False)
        p=act(initial,cat_only);assert p["catalog_additions"]==1 and p["scope_rows_to_preserve"]==1 and p["scope_rows_to_withdraw"]==0
        changed=read_config(cat_only);store=Store(changed.database,changed.authority,arows)
        assert all(store.status(x)==start[x] for x in (A,B))
        svc=Service(store,arows,PublicBibliography(changed.catalog,changed.catalog_sha256))
        doi=new_doi
        assert svc.describe(principal,doi)["publication"]["doi"]==doi and svc.search(principal,doi)=={"results":[]}
        state={x:store.status(x) for x in (A,B)}
        p=act(cat_only,initial);assert p["catalog_removals"]==1 and p["scope_rows_to_preserve"]==1
        store=Store(cfg.database,cfg.authority,arows);assert all(store.status(x)==state[x] for x in (A,B))
        checks.append("metadata-only-add-and-reverse-preserves-scope-and-counters")
        rotation(initial,combined,"stage","--release",rb,"--release-sha256",rbsha,"--catalog",merged,"--catalog-sha256",mh)
        p=act(initial,combined);assert p["catalog_additions"]==1 and p["scope_rows_to_withdraw"]==1 and p["release_changed"]
        target=read_config(combined);store=Store(target.database,target.authority,brows)
        assert all(store.status(x)==state[x]|{"scope_count":0} for x in (A,B))
        # Grant only test A an explicitly chosen old consumed ID and new public evidence.
        new=next(e for e in brows.values() if e.doi==doi)
        store.set_scope(A,SUBA,"fixture-combined",[first.id,new.id])
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        async def getkey(kid):
            if kid!="fixture":raise ValueError("No fixture key")
            return key.public_key()
        def header(email,sub):
            t=int(time.time());token=jwt.encode(dict(iss=ISSUER,aud=[AUD],email=email,sub=sub,type="app",iat=t,nbf=t-1,exp=t+180),key,algorithm="RS256",headers={"kid":"fixture","typ":"JWT"})
            return {"Host":HOST,"Cf-Access-Jwt-Assertion":token,"Accept":"application/json, text/event-stream"}
        trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(ca))
        async def exercise(url):
            async with httpx2.AsyncClient(verify=trust,trust_env=False,headers=header(A,SUBA),timeout=10) as http:
                async with Client(streamable_http_client(url,http_client=http)) as c:
                    async def call(tool,args):counts["sdk"]+=1;return await c.call_tool(tool,args)
                    assert (await call("describe_publication",{"doi":doi})).structured_content["publication"]["doi"]==doi
                    assert (await call("search",{"query":doi})).structured_content["results"]==[new.listing()]
                    fr=await call("fetch",{"id":new.id});assert fr.structured_content==new.document();counts["exact_fetch"]+=1
                    assert (await call("search",{"query":first.doi})).structured_content["results"]==[first.listing()]
                    assert (await call("fetch",{"id":first.id})).is_error
            async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10) as raw:
                rr=await raw.post(url,json={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}},headers=header(B,SUBB))
                assert rr.status_code==401;counts["raw_401"]+=1
        app=assemble(target,store,brows,PublicBibliography(target.catalog,target.catalog_sha256),key_loader=getkey)
        with socket.socket() as sock:
            if os.name=="posix":sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            sock.bind(("127.0.0.1",port));sock.listen(16)
            server=uvicorn.Server(server_config(app,SimpleNamespace(managed=target,listen_port=port)))
            with listener(server,sock):asyncio.run(exercise(f"https://127.0.0.1:{port}/mcp"))
        checks.append("combined-body-and-public-catalog-rotation-with-exact-wire-and-replay-denial")
    return {"checks":checks,"counts":counts,"fixture_identity_only":True,"actual_invitee_grants":0,"private_corpus_read":False,"live_changed":False,"model_calls":0}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("a","b","out"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--old-count",type=int,default=215);p.add_argument("--new-count",type=int,default=284);p.add_argument("--new-doi",default="10.26599/tst.2023.9010145")
    a=p.parse_args();r=run(a.a,a.b,a.old_count,a.new_count,a.new_doi)
    with a.out.open("x") as f:json.dump(r,f,indent=2,sort_keys=True);f.write("\n")
    print(json.dumps(r))
