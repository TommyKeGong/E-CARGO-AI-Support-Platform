"""Fixed synthetic managed-authority concurrency diagnostic; no real host."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import secrets
import statistics
import sys
import tempfile
import time
from pathlib import Path

import httpx2

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"evaluation/mcp_managed_runtime"))
import run as integration
from fixtures import MAP, client_context, setup, write

DELAY=0.40
BASE="before"
BURSTS=(("B12_all_valid",12),("B16_alternating",16))
REQ={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}
HEADER={"accept":"application/json, text/event-stream","content-type":"application/json"}


class SlowAuthority(integration.Authority):
    def __init__(self,*args):
        super().__init__(*args)
        self.inflight=self.peak=0

    async def introspect(self,request):
        with self.lock:
            self.inflight+=1
            self.peak=max(self.peak,self.inflight)
        try:
            await asyncio.sleep(DELAY)
            return await super().introspect(request)
        finally:
            with self.lock:
                self.inflight-=1

    def reset_peak(self):
        with self.lock:
            assert self.inflight==0
            self.peak=0
            return self.calls

    def measure(self,old):
        with self.lock:
            assert self.inflight==0
            return self.calls-old,self.peak


def sha(doc):
    return hashlib.sha256(json.dumps(doc,sort_keys=True,ensure_ascii=False,
                                    separators=(",",":")).encode()).hexdigest()


def auth(token):
    return {**HEADER,"Authorization":"Bearer "+token} if token else HEADER.copy()


def expected_response(reply,valid,overload=False):
    if reply.status_code==503 and overload:
        assert reply.headers.get("Retry-After")=="1"
        assert "WWW-Authenticate" not in reply.headers
        assert reply.json()=={"status":"temporarily_unavailable"}
        assert "no-store" in reply.headers["Cache-Control"]
        return None
    if valid:
        assert reply.status_code==200
        doc=reply.json()["result"]
        assert {tool["name"] for tool in doc["tools"]}=={"search","fetch"}
        return sha(doc)
    assert reply.status_code==401
    assert "resource_metadata" in reply.headers["WWW-Authenticate"]
    return None


async def ordinary(http,resource,token,valid):
    r=await http.post(resource,json=REQ,headers=auth(token))
    return expected_response(r,valid)


async def burst(http,resource,authority,valid_token,invalid_token,label,n,expect):
    # One task per scripted RPC, barrier releases requests together.
    start=asyncio.Event()
    data=[(True if n==12 else index%2==0) for index in range(n)]
    async def one(i,valid):
        await start.wait()
        t=time.perf_counter()
        response=await http.post(resource,json={**REQ,"id":i+100},headers=auth(valid_token if valid else invalid_token))
        elapsed=(time.perf_counter()-t)*1000
        h=expected_response(response,valid,overload=(expect!="before"))
        return {"index":i,"valid":valid,"status":response.status_code,
                "result_sha256":h,"duration_ms":round(elapsed,3)}
    count_before=authority.reset_peak()
    tasks=[asyncio.create_task(one(i,valid)) for i,valid in enumerate(data)]
    t=time.perf_counter();start.set()
    for _ in range(100):
        with authority.lock:
            active=authority.inflight
        if active:
            break
        await asyncio.sleep(0.01)
    # The controls are anonymous; they do not add introspection POSTs.
    base=resource.removesuffix("/mcp")
    m=await http.get(base+"/.well-known/oauth-protected-resource/mcp")
    health=await http.get(base+"/healthz")
    assert m.status_code==200 and m.json()["resource"]==resource
    assert health.status_code==200 and health.json()=={"status":"ready"}
    rows=await asyncio.gather(*tasks)
    wall_ms=(time.perf_counter()-t)*1000
    posts,peak=authority.measure(count_before)
    counts={str(code):sum(row["status"]==code for row in rows) for code in (200,401,503)}
    assert sum(counts.values())==n
    retries=[]
    for row in rows:
        if row["status"]==503:
            valid=row["valid"]; token=valid_token if valid else invalid_token
            h=await ordinary(http,resource,token,valid)
            retries.append({"index":row["index"],"status":200 if valid else 401,"result_sha256":h})
    timings=sorted(row["duration_ms"] for row in rows)
    return {
        "label":label,"requests":n,"inflight_peak":peak,"authority_posts_during_burst":posts,
        "statuses":counts,"responses":rows,"serial_temporary_retries":retries,
        "metadata_200":True,"health_200":True,"batch_wall_ms":round(wall_ms,3),
        "request_p50_ms":round(statistics.median(timings),3),
        "request_max_ms":round(max(timings),3)
    }


async def perform(resource,trust,authority,valid,unknown,other,items,root,expect):
    async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=15,
                                limits=httpx2.Limits(max_connections=32,max_keepalive_connections=32)) as http:
        warm=await ordinary(http,resource,valid,True)
        await ordinary(http,resource,unknown,False)
        batches=[]
        for label,n in BURSTS:
            batches.append(await burst(http,resource,authority,valid,unknown,label,n,expect))
        for row in batches:
            for result in row["responses"]+row["serial_temporary_retries"]:
                if result["status"]==200:
                    assert result["result_sha256"]==warm
        item=items["alpha"]
        search=await http.post(resource,json={"jsonrpc":"2.0","id":201,"method":"tools/call",
            "params":{"name":"search","arguments":{"query":item.doi}}},headers=auth(valid))
        assert search.status_code==200
        assert item.id in {x["id"] for x in search.json()["result"]["structuredContent"]["results"]}
        fetch=await http.post(resource,json={"jsonrpc":"2.0","id":202,"method":"tools/call",
            "params":{"name":"fetch","arguments":{"id":item.id}}},headers=auth(valid))
        assert fetch.status_code==200
        exact=fetch.json()["result"]["structuredContent"]
        assert exact["id"]==item.id and exact["text"]==item.text and exact["metadata"]["edition"]==item.edition
        write(root/"readers.json",{"bindings":[x for x in MAP["bindings"] if x["subject"]!="alice"]})
        await ordinary(http,resource,valid,False)
        await ordinary(http,resource,other,True)
    return {
        "arm":expect,"authority_delay_s":DELAY,"actual_bursts":batches,"descriptor_sha256":warm,
        "actual_serial_search_fetch_exact":True,"withdrawn_reader_next_401":True,
        "other_reader_200":True,"external_host_calls":0,"generation_calls":0,
        "public_listeners":0,"sdk_server":"2.4.1","runtime":"source managed-local CLI",
        "scope":"fictional local authority and corpus; scripted raw HTTP SDK protocol"
    }


def run_trial(pg_bin,scratch,expect):
    with tempfile.TemporaryDirectory(dir=scratch,prefix="managed-admission-") as temp:
        folder=Path(temp)
        with integration.socket_port() as (rsock,rport), integration.socket_port() as (asock,aport):
            root=folder/"config"
            cfg_path,cfg,cert,key=setup(root,rport,aport)
            rsock.close()
            trust=client_context(root); secret=secrets.token_hex(32)
            authority=SlowAuthority(cfg,secret)
            a=authority.add("alice","client-a")
            b=authority.add("bob","client-a")
            unknown=secrets.token_urlsafe(32)
            with integration.u1.pg.private_cluster(pg_bin,folder) as owner:
                assert owner.url.port not in (rport,aport)
                owner_db,dsn,items,_bindings=integration.init_managed_db(owner,cfg)
                try:
                    with integration.authority_server(authority,asock,cert,key):
                        with integration.candidate_server(cfg_path,integration.isolated_env(dsn,secret),cfg["resource"],trust):
                            result=asyncio.run(perform(cfg["resource"],trust,authority,a,unknown,b,items,root,expect))
                    result["private_cli_and_authority_stopped"]=True
                finally:
                    owner_db.dispose()
            result["private_cluster_stopped"]=True
    result["private_fixture_removed"]=not folder.exists()
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("pg-bin","scratch","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--expect",choices=("before","candidate"),required=True)
    a=p.parse_args()
    scratch=a.scratch.resolve(strict=True)
    assert scratch.is_dir() and not any(scratch.iterdir()) and not a.out.exists()
    result=run_trial(integration.exact_binaries(a.pg_bin),scratch,a.expect)
    assert not any(scratch.iterdir()) and result["private_fixture_removed"]
    with a.out.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(result,f,sort_keys=True,indent=2);f.write("\n")
    print("Actual isolated managed admission diagnostic completed")
