"""Synthetic stop/copy/start migration rehearsal, not an operator migration tool.

No real identities or production databases. Uses bounded independently reviewed
public fixture data and actual TLS/MCP SDK. The source remains retired.
"""
from __future__ import annotations
import argparse,asyncio,json,os,socket,ssl,sqlite3,tempfile,time
from contextlib import contextmanager,closing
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
from app.evidence.invited_usage import enable,plan,summary,CONFIRM
from app.evidence.owner_private_scope import canonical,sha
from app.evidence.public_bibliography import PublicBibliography
from app.evidence.remote_transport import server_config

def run(candidate):
    counts={"sdk_calls":0,"raw_401":0,"exact_fetch":0,"real_tls_origins":0,"sqlite_backups":0}
    checks=[]
    with tempfile.TemporaryDirectory(prefix="synthetic-authority-migration-") as td:
        root=Path(td);private_dir(root)
        signer=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        async def getkey(kid):
            assert kid=="fixture";return signer.public_key()
        def headers(email=A,subject=SUBA):
            now=int(time.time())
            token=jwt.encode(dict(iss=ISSUER,aud=[AUD],email=email,sub=subject,type="app",iat=now,nbf=now-1,exp=now+240),signer,algorithm="RS256",headers={"kid":"fixture","typ":"JWT"})
            return {"Host":HOST,"Accept":"application/json, text/event-stream","Cf-Access-Jwt-Assertion":token}
        ports=set()
        def make(name,**overrides):
            d=root/name;d.mkdir(mode=0o700)
            ca,res,_=certs(d)
            for p in d.iterdir():
                if p.is_file():p.chmod(0o600)
            cat=write(d/"catalog.json",(candidate/"catalog.json").read_bytes());rel=write(d/"release.json",(candidate/"release.json").read_bytes())
            while True:
                with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
                if port not in ports:break
            ports.add(port)
            f=d/"config.json";write(f,canonical(dict(profile=PROFILE,resource=RESOURCE,issuer=ISSUER,audience=AUD,listen_port=port,catalog="catalog.json",catalog_sha256=cat,release="release.json",release_sha256=rel,database="state.sqlite",server_certificate=res[0].name,server_private_key=res[1].name)|overrides))
            trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(ca))
            c=read_config(f)
            return SimpleNamespace(c=c,f=f,trust=trust,rows=read_release(c.release,c.release_sha256))
        def stopped(x):
            with socket.socket() as s:
                s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                s.bind(("127.0.0.1",x.c.listen_port))
            with socket.socket() as s:
                assert s.connect_ex(("127.0.0.1",x.c.listen_port))!=0
        def copy_stopped(old,new):
            stopped(old);stopped(new)
            assert old.c.authority==new.c.authority and new.c.database!=old.c.database
            before=sha(old.c.database.read_bytes())
            fd=os.open(new.c.database,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
            with closing(sqlite3.connect(old.c.database.resolve().as_uri()+"?mode=ro",uri=True)) as s,closing(sqlite3.connect(new.c.database)) as t:
                assert s.execute("PRAGMA quick_check").fetchall()==[("ok",)]
                s.backup(t)
                assert t.execute("PRAGMA quick_check").fetchall()==[("ok",)]
                assert t.execute("PRAGMA foreign_key_check").fetchall()==[]
            assert sha(old.c.database.read_bytes())==before;counts["sqlite_backups"]+=1
            return before
        @contextmanager
        def serve(x):
            store=Store(x.c.database,x.c.authority,x.rows)
            app=assemble(x.c,store,x.rows,PublicBibliography(x.c.catalog,x.c.catalog_sha256),key_loader=getkey,bounded_queue=True)
            with socket.socket() as sock:
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);sock.bind(("127.0.0.1",x.c.listen_port));sock.listen(16)
                server=uvicorn.Server(server_config(app,SimpleNamespace(managed=x.c,listen_port=x.c.listen_port)))
                with listener(server,sock):
                    counts["real_tls_origins"]+=1
                    yield store,f"https://127.0.0.1:{x.c.listen_port}/mcp"
        async def call(client,tool,args):
            counts["sdk_calls"]+=1;return await client.call_tool(tool,args)
        async def denied(x,url,email,subject):
            async with httpx2.AsyncClient(verify=x.trust,trust_env=False,timeout=5) as c:
                r=await c.post(url,json={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}},headers=headers(email,subject))
                assert r.status_code==401;counts["raw_401"]+=1
        async def get(c,e):
            found=await call(c,"search",{"query":e.doi})
            assert e.id in {r["id"] for r in found.structured_content["results"]}
            f=await call(c,"fetch",{"id":e.id})
            assert f.structured_content==e.document();counts["exact_fetch"]+=1
        old=make("old");new=make("target");reverse=make("reverse")
        assert len(old.rows)==317 and old.c.authority==new.c.authority==reverse.c.authority
        Store.initialize(old.c.database,old.c.authority);s=Store(old.c.database,old.c.authority,old.rows)
        chosen={e.doi:e for e in old.rows.values()}
        x,y,z,w=list(chosen.values())[:4]
        for email,subject,ids in [(A,SUBA,[x.id,y.id,z.id]),(B,SUBB,[w.id])]:
            s.invite(email,"synthetic-rehearsal",int(time.time())+1800);assert s.enroll(email,subject)
            s.set_scope(email,subject,"fixture-only",ids)
        usage=plan(old.f,"synthetic-rehearsal");enable(old.f,"synthetic-rehearsal",usage["plan_sha256"],CONFIRM)
        async def old_round(store,url):
            async with httpx2.AsyncClient(verify=old.trust,trust_env=False,headers=headers(),timeout=10) as ha,httpx2.AsyncClient(verify=old.trust,trust_env=False,headers=headers(B,SUBB),timeout=10) as hb:
                async with Client(streamable_http_client(url,http_client=ha)) as a,Client(streamable_http_client(url,http_client=hb)) as b:
                    assert {t.name for t in (await a.list_tools()).tools}=={"search","fetch","discover_publications","describe_publication"};counts["sdk_calls"]+=1
                    await get(a,x);await get(b,w)
                    assert (await call(a,"discover_publications",{"query":"role assignment"})).structured_content["publications"]
            store.revoke(B);await denied(old,url,B,SUBB)
        with serve(old) as pair:asyncio.run(old_round(*pair))
        state={i:s.status(i) for i in (A,B)};u=summary(old.f)
        original=copy_stopped(old,new)
        n=Store(new.c.database,new.c.authority,new.rows)
        assert {i:n.status(i) for i in (A,B)}==state and summary(new.f)==u
        wrong=make("wrong",audience="b"*64)
        try:Store(new.c.database,wrong.c.authority,new.rows)
        except ValueError:checks.append("wrong-authority-refused")
        else:raise AssertionError("Wrong authority accepted")
        checks.append("stopped-source-backup-preserves-identity-grants-budget-usage-epoch-and-revoke")
        async def target_round(store,url):
            stopped(old)
            await denied(new,url,B,SUBB);await denied(new,url,A,"wrong-subject")
            async with httpx2.AsyncClient(verify=new.trust,trust_env=False,headers=headers(),timeout=10) as ha:
                async with Client(streamable_http_client(url,http_client=ha)) as a:
                    assert (await call(a,"fetch",{"id":x.id})).is_error
                    await get(a,y)
                    assert (await call(a,"describe_publication",{"doi":y.doi})).structured_content["publication"]
        with serve(new) as pair:asyncio.run(target_round(*pair))
        ns={i:n.status(i) for i in (A,B)};nu=summary(new.f)
        assert ns[A]["fetches"]==state[A]["fetches"]+2 and ns[A]["characters"]==state[A]["characters"]+len(y.text)
        assert ns[A]["searches"]==state[A]["searches"]+1 and ns[A]["metadata"]==state[A]["metadata"]+1 and ns[B]==state[B]
        assert nu["response_commits"]["evidence_fetch"]==u["response_commits"]["evidence_fetch"]+1
        assert sha(old.c.database.read_bytes())==original
        checks.append("target-replay-denied-fresh-ids-work-and-source-remains-unchanged")
        target=copy_stopped(new,reverse);r=Store(reverse.c.database,reverse.c.authority,reverse.rows)
        assert {i:r.status(i) for i in (A,B)}==ns and summary(reverse.f)==nu
        async def reverse_round(store,url):
            stopped(old);stopped(new);await denied(reverse,url,B,SUBB)
            async with httpx2.AsyncClient(verify=reverse.trust,trust_env=False,headers=headers(),timeout=10) as ha:
                async with Client(streamable_http_client(url,http_client=ha)) as a:
                    assert (await call(a,"fetch",{"id":x.id})).is_error
                    assert (await call(a,"fetch",{"id":y.id})).is_error
                    await get(a,z)
        with serve(reverse) as pair:asyncio.run(reverse_round(*pair))
        assert sha(old.c.database.read_bytes())==original and sha(new.c.database.read_bytes())==target
        assert r.status(A)["fetches"]==ns[A]["fetches"]+3 and r.status(B)==ns[B]
        # Equal authority does not contain a distributed lease: stale source
        # remains a valid DB format, hence it MUST stay retired. Do not serve it.
        assert Store(old.c.database,old.c.authority,old.rows).status(A)==state[A]
        checks.append("reverse-migration-uses-current-state-not-stale-retired-snapshot")
        checks.append("authority-alone-is-not-fencing-lease-stale-source-must-stay-retired")
        for item in old,new,reverse:stopped(item)
    return {"checks":checks,**counts,"reviewed_public_excerpts":317,"identity_mode":"synthetic","live_deployment":False,"aws_provisioned":False,"model_calls":0,"private_corpus_read":False}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--candidate",required=True,type=Path);p.add_argument("--out",required=True,type=Path);a=p.parse_args();r=run(a.candidate)
    with a.out.open("x") as f:json.dump(r,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps(r,sort_keys=True))
