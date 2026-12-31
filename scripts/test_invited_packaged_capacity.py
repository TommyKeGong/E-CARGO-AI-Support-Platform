"""Actual D public release TLS SDK capacity, no model or real users."""
from __future__ import annotations
import argparse,asyncio,json,os,resource,socket,ssl,tempfile,time
from contextlib import AsyncExitStack
from pathlib import Path
from types import SimpleNamespace
from statistics import median
from collections import Counter
import httpx2,jwt,uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from test_owner_private_remote import certs,listener
from test_invited_cf_access import private_dir,write
from test_invited_open_evidence import HOST,RESOURCE,ISSUER,AUD
from app.evidence.invited_cf_access import PROFILE,Store,assemble,read_config,read_release
from app.evidence.owner_private_scope import canonical
from app.evidence.public_bibliography import PublicBibliography
from app.evidence.remote_transport import server_config
from app.evidence.service import EvidenceService,MemoryRepository,Release

D="5b34ccc81ce74eb14e82410a1b33abe4fde310f887e58345a60b4cfb5348d5a8"
AQUERY="role assignment and collaboration"
BQUERY="10.3390/s25061760"
def ms(t):return (time.perf_counter()-t)*1000

def run(candidate,n,mode,admission="immediate"):
    if n not in (1,3,5,10) or mode not in ("burst","queued"):raise ValueError("Frozen workload only")
    with tempfile.TemporaryDirectory(prefix="packaged-invited-capacity-") as td:
        root=Path(td);private_dir(root);ca,res,_=certs(root)
        if os.name=="posix":
            for p in root.iterdir():p.chmod(0o600)
        ca_sha=write(root/"catalog.json",(candidate/"catalog.json").read_bytes())
        rel_sha=write(root/"release.json",(candidate/"release.json").read_bytes());assert rel_sha==D
        rows=read_release(root/"release.json",rel_sha);assert len(rows)==317
        reference=EvidenceService(MemoryRepository(tuple(Release(e,frozenset({"eval"}),True) for e in rows.values())),retrieval_mode="bm25")
        expected={q:reference.search("eval",q) for q in (AQUERY,BQUERY)}
        exact_id=expected[BQUERY]["results"][0]["id"];assert rows[exact_id].doi==BQUERY
        with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
        cfgfile=root/"config.json";write(cfgfile,canonical(dict(profile=PROFILE,resource=RESOURCE,issuer=ISSUER,audience=AUD,listen_port=port,catalog="catalog.json",catalog_sha256=ca_sha,release="release.json",release_sha256=rel_sha,database="test.sqlite",server_certificate=res[0].name,server_private_key=res[1].name)))
        cfg=read_config(cfgfile);Store.initialize(cfg.database,cfg.authority);store=Store(cfg.database,cfg.authority,rows)
        identities=[(f"capacity-{i}@example.invalid",f"capacity-subject-{i}") for i in range(n)]
        for email,sub in identities:
            store.invite(email,"capacity-fixture-only",int(time.time())+3600);assert store.enroll(email,sub)
            store.set_scope(email,sub,"capacity-public-D-fixture",tuple(rows))
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        async def getkey(kid):
            if kid!="fixture":raise ValueError("Unknown fixture key")
            return key.public_key()
        def header(email,sub):
            t=int(time.time());token=jwt.encode(dict(iss=ISSUER,aud=[AUD],email=email,sub=sub,type="app",iat=t,nbf=t-1,exp=t+180),key,algorithm="RS256",headers={"kid":"fixture","typ":"JWT"})
            return {"Host":HOST,"Cf-Access-Jwt-Assertion":token,"Accept":"application/json, text/event-stream"}
        trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(ca))
        async def execute(url):
            sem=asyncio.Semaphore(n if mode=="burst" else 2)
            batch_start=time.perf_counter()
            async def one(i,email,sub):
                stat={"index":i,"http_statuses":Counter(),"handshake_attempts":0,"handshake_success":False,"first_handshake_success":False,"operations":[],"error":None}
                response_trace=[]
                async def hook(r):
                    # Metadata only, no raw request body, query, ID, header or token.
                    label="other"
                    try:
                        d=json.loads(r.request.content)
                        method=d.get("method")
                        if method=="tools/call":label=d.get("params",{}).get("name","other")
                        elif method in ("initialize","notifications/initialized","tools/list","ping"):label=method
                    except Exception:pass
                    if label not in ("search","fetch","initialize","notifications/initialized","tools/list","ping"):label="other"
                    response_trace.append({"label":label,"status":r.status_code})
                    stat["http_statuses"][str(r.status_code)]+=1
                def pre_admission_busy(before,tool=None):
                    events=response_trace[before:]
                    if tool is not None:
                        events=[e for e in events if e["label"]==tool]
                        return bool(events) and all(e["status"]==503 for e in events)
                    return any(e["status"]==503 for e in events)
                stat["http_trace"]=response_trace
                async with sem:
                    stat["queue_wait_ms"]=round(ms(batch_start),3)
                    t=time.perf_counter()
                    async with httpx2.AsyncClient(verify=trust,trust_env=False,headers=header(email,sub),timeout=15,event_hooks={"response":[hook]}) as http:
                        session=None;stack=AsyncExitStack()
                        await stack.__aenter__()
                        try:
                            for attempt in range(1,4):
                                stat["handshake_attempts"]+=1;before=len(response_trace)
                                try:
                                    session=await stack.enter_async_context(Client(streamable_http_client(url,http_client=http),mode="legacy"))
                                    stat["handshake_success"]=True;stat["first_handshake_success"]=attempt==1;break
                                except Exception:
                                    if not pre_admission_busy(before) or attempt==3:stat["error"]="handshake_unavailable";break
                                    await asyncio.sleep(1+i*.025)
                            stat["handshake_ms"]=round(ms(t),3)
                            if session is None:return stat
                            async def call(tool,args,label,expect):
                                at=time.perf_counter()
                                step={"label":label,"attempts":0,"success":False,"error":None}
                                for attempt in range(1,4):
                                    step["attempts"]+=1;before=len(response_trace)
                                    try:
                                        r=await session.call_tool(tool,args)
                                        if not r.is_error:
                                            assert r.structured_content==expect,"Wire result differs"
                                            step["success"]=True;break
                                        if not pre_admission_busy(before,tool):step["error"]="tool_error";break
                                    except AssertionError:raise
                                    except Exception:
                                        if not pre_admission_busy(before,tool):step["error"]="transport_unknown_no_retry";break
                                    if attempt==3:step["error"]="admission_503_exhausted";break
                                    await asyncio.sleep(1+i*.025)
                                step["elapsed_ms"]=round(ms(at),3);stat["operations"].append(step)
                                if not step["success"]:stat["error"]=step["error"]
                                return step["success"]
                            if not await call("search",{"query":AQUERY},"broad-search",expected[AQUERY]):return stat
                            if not await call("search",{"query":BQUERY},"exact-doi-search",expected[BQUERY]):return stat
                            await call("fetch",{"id":exact_id},"exact-fetch",rows[exact_id].document())
                        finally:
                            try:await stack.aclose()
                            except Exception:stat["close_error"]=True
                    stat["whole_session_ms"]=round(ms(t),3)
                return stat
            records=await asyncio.gather(*(one(i,*id) for i,id in enumerate(identities)))
            elapsed=round(ms(batch_start),3)
            # Every charged call must correspond to a real attempt; known admission
            # 503 occurs before service and should not charge extra budget.
            for rec,(email,_) in zip(records,identities):
                st=store.status(email);rec["charged_searches"]=st["searches"];rec["charged_fetches"]=st["fetches"];rec["charged_characters"]=st["characters"]
                rec["budget_anomaly"]=not (st["searches"]<=2 and st["fetches"]<=1 and st["metadata"]==0)
                for op in rec["operations"]:
                    if op["success"] and op["label"]=="exact-fetch":
                        rec["budget_anomaly"] |= not (st["fetches"]==1 and st["characters"]==len(rows[exact_id].text))
            store.revoke(identities[0][0])
            async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=10) as raw:
                r=await raw.post(url,json={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}},headers=header(*identities[0]));assert r.status_code==401
            return records,elapsed
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",port));sock.listen(32)
            app=assemble(cfg,store,rows,PublicBibliography(cfg.catalog,cfg.catalog_sha256),key_loader=getkey,**({"bounded_queue":True} if admission=="bounded" else {}))
            server=uvicorn.Server(server_config(app,SimpleNamespace(managed=cfg,listen_port=port)))
            with listener(server,sock):records,elapsed=asyncio.run(execute(f"https://127.0.0.1:{port}/mcp"))
        allsteps=[x for r in records for x in r["operations"]];success=[x for x in allsteps if x["success"]]
        status=Counter()
        for r in records:status.update(r["http_statuses"])
        sessions=sum(len(r["operations"])==3 and all(x["success"] for x in r["operations"]) for r in records)
        return {"clients":n,"shape":mode,"admission_profile":admission,"candidate_sha256":D,"excerpts":len(rows),"admission_cap":2,"sdk_slot_cap":4,"successful_sessions":sessions,"handshake_success":sum(r["handshake_success"] for r in records),"first_handshake_success":sum(r["first_handshake_success"] for r in records),"handshake_attempts":sum(r["handshake_attempts"] for r in records),"tool_attempts":sum(x["attempts"] for x in allsteps),"successful_tools":len(success),"successful_exact_fetches":sum(x["success"] and x["label"]=="exact-fetch" for x in allsteps),"http_statuses":dict(status),"budget_anomalies":sum(r["budget_anomaly"] for r in records),"qualification_gate_passed":sessions==n and not any(r["budget_anomaly"] for r in records),"budget_searches":sum(r["charged_searches"] for r in records),"budget_fetches":sum(r["charged_fetches"] for r in records),"aggregate_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"batch_wall_ms":elapsed,"median_success_tool_ms":round(median(x["elapsed_ms"] for x in success),3) if success else None,"post_revoke_http401":True,"records":records,"actual_grants":0,"live_changed":False,"generation_calls":0}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--candidate",type=Path,required=True);p.add_argument("--n",type=int,required=True);p.add_argument("--mode",choices=("burst","queued"),required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--admission",choices=("immediate","bounded"),default="immediate")
    a=p.parse_args();r=run(a.candidate,a.n,a.mode,a.admission)
    with a.out.open("x") as f:json.dump(r,f,sort_keys=True,indent=2);f.write("\n")
    print(json.dumps({k:v for k,v in r.items() if k!="records"},sort_keys=True))
