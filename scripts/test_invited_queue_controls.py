"""Bounded invite queue controls over actual loopback TLS plus task cancellation."""
from __future__ import annotations
import argparse,asyncio,json,os,socket,ssl,tempfile,threading,time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import httpx2,jwt,uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from test_owner_private_remote import certs,listener
from test_invited_cf_access import private_dir,write
from test_invited_open_evidence import HOST,RESOURCE,ISSUER,AUD
from app.evidence.invited_cf_access import PROFILE,Store,Service,assemble,read_config,read_release
from app.evidence.owner_private_scope import canonical
from app.evidence.public_bibliography import PublicBibliography
from app.evidence.remote_transport import server_config
from app.evidence.invited_admission import BoundedQueuedAdmission
D="5b34ccc81ce74eb14e82410a1b33abe4fde310f887e58345a60b4cfb5348d5a8"

async def cancellation_control():
    # Deterministic ASGI cancellation while waiting; no real credentials.
    release=asyncio.Event();entered=asyncio.Event();seen=0
    async def app(scope,receive,send):
        nonlocal seen;seen+=1
        if seen==2:entered.set()
        assert (await receive())["body"]==b"query"
        await release.wait()
        await send({"type":"http.response.start","status":200,"headers":[]});await send({"type":"http.response.body","body":b""})
    async def check():return True
    gate=BoundedQueuedAdmission(app,check)
    async def invoke():
        msgs=asyncio.Queue();await msgs.put({"type":"http.request","body":b"query","more_body":False})
        result=[]
        async def send(m):result.append(m)
        await gate({"type":"http","path":"/mcp"},msgs.get,send);return result
    running=[asyncio.create_task(invoke()) for _ in range(2)];await asyncio.wait_for(entered.wait(),2)
    waiting=asyncio.create_task(invoke());await asyncio.sleep(.03);waiting.cancel()
    try:await waiting
    except asyncio.CancelledError:pass
    else:raise AssertionError("Cancelled waiter did not cancel")
    assert seen==2
    release.set();assert len(await asyncio.gather(*running))==2
    await invoke();assert seen==3
    # Semaphore units must be fully available again, not just one.
    p=[gate.total.acquire(blocking=False) for _ in range(10)];assert all(p) and not gate.total.acquire(blocking=False)
    for _ in p:gate.total.release()
    return True

def run(candidate):
    assert asyncio.run(cancellation_control())
    counts={"raw_requests":0,"active_peak":0,"admitted_searches":0,"overflow_503":0,"timeout_503":0,"queued_revocation_401":0,"raw_disconnect_no_debit":0,"cancelled_client_no_debit":0,"bounded_body_413":0,"post_recovery_success":0,"queued_assertion_expiry_401":0}
    with tempfile.TemporaryDirectory(prefix="invited-queue-controls-") as td:
        root=Path(td);private_dir(root);ca,res,_=certs(root)
        if os.name=="posix":
            for p in root.iterdir():p.chmod(0o600)
        catsha=write(root/"catalog.json",(candidate/"catalog.json").read_bytes());rs=write(root/"release.json",(candidate/"release.json").read_bytes());assert rs==D
        rows=read_release(root/"release.json",rs);assert len(rows)==317
        with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
        f=root/"config.json";write(f,canonical(dict(profile=PROFILE,resource=RESOURCE,issuer=ISSUER,audience=AUD,listen_port=port,catalog="catalog.json",catalog_sha256=catsha,release="release.json",release_sha256=rs,database="test.sqlite",server_certificate=res[0].name,server_private_key=res[1].name)))
        cfg=read_config(f);Store.initialize(cfg.database,cfg.authority);store=Store(cfg.database,cfg.authority,rows)
        identities={i:(f"queue-{i}@example.invalid",f"queue-subject-{i}") for i in range(18)}
        for em,sub in identities.values():
            store.invite(em,"queue-fixture",int(time.time())+3600);assert store.enroll(em,sub)
            store.set_scope(em,sub,"queue-D-fixture",tuple(rows))
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        async def getkey(kid):
            if kid!="fixture":raise ValueError("Unknown fixture key")
            return key.public_key()
        def header(i,expiry=None):
            em,sub=identities[i];t=int(time.time());token=jwt.encode(dict(iss=ISSUER,aud=[AUD],email=em,sub=sub,type="app",iat=t,nbf=t-1,exp=expiry if expiry is not None else t+180),key,algorithm="RS256",headers={"kid":"fixture","typ":"JWT"})
            return {"Host":HOST,"Cf-Access-Jwt-Assertion":token,"Accept":"application/json, text/event-stream","X-Queue-Fixture":str(i)}
        trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(ca))
        block=threading.Event();lock=threading.Lock();active=0;blockers=0;body_seen=set()
        original_search=Service.search
        def hold_search(self,p,q):
            nonlocal active,blockers
            with lock:
                active+=1;counts["active_peak"]=max(counts["active_peak"],active);counts["admitted_searches"]+=1
                if q=="fixture hold":blockers+=1
            try:
                if q=="fixture hold" and not block.wait(10):raise AssertionError("Fixture blocker not released")
                return original_search(self,p,q)
            finally:
                with lock:active-=1
        class TraceAdmission(BoundedQueuedAdmission):
            async def __call__(self,scope,receive,send):
                label=next((v.decode() for k,v in scope.get("headers",[]) if k.lower()==b"x-queue-fixture"),None)
                async def tapped():
                    m=await receive()
                    if label is not None and m["type"]=="http.request" and not m.get("more_body",False):
                        with lock:body_seen.add(int(label))
                    return m
                return await super().__call__(scope,tapped,send)
        async def wait_for(predicate):
            deadline=time.monotonic()+5
            while not predicate():
                if time.monotonic()>=deadline:raise AssertionError("Fixture synchronization timeout")
                await asyncio.sleep(.01)
        def payload(q):
            return {"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search","arguments":{"query":q}}}
        async def exercise(url):
            nonlocal blockers
            async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=15,limits=httpx2.Limits(max_connections=20,max_keepalive_connections=20)) as h:
                async def send(i,q="role assignment",expiry=None):
                    counts["raw_requests"]+=1
                    return await h.post(url,headers=header(i,expiry),json=payload(q))
                # OAuth protected-resource discovery remains a public metadata
                # route, not a body grant; queue must not require JWT for it.
                meta=await h.get(url.rsplit("/",1)[0]+"/.well-known/oauth-protected-resource/mcp",headers={"Host":HOST})
                assert meta.status_code==200
                # Two real admitted handlers held at test-only Service seam.
                first=[asyncio.create_task(send(i,"fixture hold")) for i in (0,1)]
                await wait_for(lambda:blockers==2)
                # 8 waiting requests: one raw TLS disconnect, one HTTP client
                # cancellation, one revoked in queue, five ordinary requests.
                waiting={i:asyncio.create_task(send(i)) for i in range(2,9)}
                r,w=await asyncio.open_connection("127.0.0.1",port,ssl=trust,server_hostname="127.0.0.1")
                body=json.dumps(payload("role assignment")).encode()
                headers=header(9)|{"Content-Type":"application/json","Content-Length":str(len(body)),"Connection":"close"}
                w.write(("POST /mcp HTTP/1.1\r\n"+"".join(f"{k}: {v}\r\n" for k,v in headers.items())+"\r\n").encode()+body);await w.drain();counts["raw_requests"]+=1
                await wait_for(lambda:set(range(2,10))<=body_seen)
                over=await send(10);assert over.status_code==503 and over.headers.get("Retry-After")=="1";counts["overflow_503"]+=1
                assert store.status(identities[10][0])["searches"]==0
                w.close();await w.wait_closed()
                waiting[8].cancel()
                try:await waiting[8]
                except asyncio.CancelledError:pass
                store.revoke(identities[7][0])
                await asyncio.sleep(.08);block.set()
                x=await asyncio.gather(*first);assert all(r.status_code==200 for r in x)
                good=await asyncio.gather(*(waiting[i] for i in range(2,7)));assert all(r.status_code==200 for r in good)
                revoked=await waiting[7];assert revoked.status_code==401;counts["queued_revocation_401"]+=1
                for i,k in ((9,"raw_disconnect_no_debit"),(8,"cancelled_client_no_debit"),(7,None)):
                    assert store.status(identities[i][0])["searches"]==0
                    if k:counts[k]+=1
                # A fresh two-handler hold and genuine 3s queue timeout.
                block.clear();blockers=0
                first=[asyncio.create_task(send(i,"fixture hold")) for i in (11,12)]
                await wait_for(lambda:blockers==2)
                before=time.monotonic();timed=await send(13);t=time.monotonic()-before
                assert timed.status_code==503 and 2.5<=t<=5.5 and store.status(identities[13][0])["searches"]==0;counts["timeout_503"]+=1
                block.set();assert all(r.status_code==200 for r in await asyncio.gather(*first))
                bad=await h.post(url,headers=header(14)|{"Content-Type":"application/json"},content=b"x"*32769)
                assert bad.status_code==413 and store.status(identities[14][0])["searches"]==0;counts["bounded_body_413"]+=1
                assert (await send(15)).status_code==200 and store.status(identities[15][0])["searches"]==1;counts["post_recovery_success"]+=1
                # A real assertion expires while waiting, not at the initial gate.
                block.clear();blockers=0
                first=[asyncio.create_task(send(i,"fixture hold")) for i in (16,17)]
                await wait_for(lambda:blockers==2)
                with lock:body_seen.discard(14)
                expiry=int(time.time())+2
                wait_expired=asyncio.create_task(send(14,expiry=expiry))
                await wait_for(lambda:14 in body_seen)
                await asyncio.sleep(max(0,expiry+.05-time.time()))
                block.set();assert all(r.status_code==200 for r in await asyncio.gather(*first))
                expired=await wait_expired;assert expired.status_code==401 and store.status(identities[14][0])["searches"]==0;counts["queued_assertion_expiry_401"]+=1
        with patch("app.evidence.invited_admission.BoundedQueuedAdmission",TraceAdmission),patch.object(Service,"search",hold_search):
            app=assemble(cfg,store,rows,PublicBibliography(cfg.catalog,cfg.catalog_sha256),key_loader=getkey,bounded_queue=True)
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",port));sock.listen(32)
                server=uvicorn.Server(server_config(app,SimpleNamespace(managed=cfg,listen_port=port)))
                try:
                    with listener(server,sock):asyncio.run(exercise(f"https://127.0.0.1:{port}/mcp"))
                finally:block.set()
        assert counts["active_peak"]==2
    return {"counts":counts,"asgi_task_cancellation_all_slots_recovered":True,"actual_grants":0,"live_changed":False,"model_calls":0,"test_only_blocking_seam":True}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("candidate","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();r=run(a.candidate)
    with a.out.open("x") as f:json.dump(r,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps(r,sort_keys=True))
