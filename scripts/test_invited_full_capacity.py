"""Native full-release loopback capacity; synthetic principals, no actual quota."""
from __future__ import annotations
import argparse,asyncio,ctypes,json,os,socket,ssl,tempfile,time
from collections import Counter
from pathlib import Path
from statistics import median
from types import SimpleNamespace
from unittest.mock import patch
import httpx2,jwt,uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from test_owner_private_remote import certs,listener
from test_invited_cf_access import private_dir,HOST,RESOURCE,ISSUER,AUD
from app.evidence.invited_cf_access import Store,assemble,read_config,read_release
from app.evidence.invited_limited_release import RecipientRows
from app.evidence.owner_private_scope import canonical,sha
from app.evidence.public_bibliography import PublicBibliography
from app.evidence.remote_transport import server_config
from app.evidence.service import lexical

class MemoryStatus(ctypes.Structure):
    _fields_=[("length",ctypes.c_ulong),("load",ctypes.c_ulong)]+[(x,ctypes.c_ulonglong) for x in ("total","available","page_total","page_available","virtual_total","virtual_available","extended")]
def free_gib():
    m=MemoryStatus();m.length=ctypes.sizeof(m);assert ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.available/2**30
class ProcessMemory(ctypes.Structure):
    _fields_=[("cb",ctypes.c_ulong),("faults",ctypes.c_ulong)]+[(x,ctypes.c_size_t) for x in ("peak","working","a","b","c","d","e","f")]
def peak_mib():
    m=ProcessMemory();m.cb=ctypes.sizeof(m);ctypes.windll.kernel32.GetCurrentProcess.restype=ctypes.c_void_p
    assert ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(ctypes.windll.kernel32.GetCurrentProcess()),ctypes.byref(m),m.cb)
    return m.peak/2**20

def run(config,n,mode,probe_sections=False,probe_advisor=False):
    if probe_advisor and (n!=1 or not probe_sections):raise ValueError('Single synthetic full-corpus advisor probe only')
    if os.name!="nt":raise ValueError("Native Windows fixture")
    headroom=free_gib()
    if headroom<1.5:raise ValueError("Stop capacity fixture: insufficient memory headroom")
    actual=read_config(config);real_rows=read_release(actual.release,actual.release_sha256)
    assert len(real_rows)==6784
    identities=[(f"capacity-{i}@example.invalid",f"synthetic-capacity-{i}") for i in range(n)]
    review="synthetic-local-only-capacity"
    rows=RecipientRows(real_rows,recipients=[x[0] for x in identities],review_reference=review,limited_ids=real_rows.limited_ids)
    with tempfile.TemporaryDirectory(prefix="invited-capacity-local-") as td:
        root=Path(td);private_dir(root);ca,res,_=certs(root)
        with socket.socket() as sock:sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        authority=sha(canonical([actual.release_sha256,review,n,mode]))
        cfg=SimpleNamespace(resource=RESOURCE,issuer=ISSUER,audience=AUD,listen_port=port,authority=authority,database=root/"test.sqlite",server_certificate=res[0],server_private_key=res[1])
        article_probe=None
        if hasattr(actual,"article_navigation"):
            from app.evidence.invited_article_structure import read_article_structure
            ar=read_article_structure(actual.article_navigation,actual.article_navigation_sha256,rows,actual.release_sha256)
            cfg.article_navigation=actual.article_navigation;cfg.article_navigation_sha256=actual.article_navigation_sha256;cfg.release_sha256=actual.release_sha256
            article_probe=next(v.target.doi for v in ar if v.target.doi)
        Store.initialize(cfg.database,authority);store=Store(cfg.database,authority,rows)
        for email,sub in identities:store.invite(email,review,int(time.time())+3600)
        if probe_advisor:
            cfg.advisor_principals=[store.status(identities[0][0])["id"]];cfg.advisor_review="synthetic-full-advisor"
        grant=store.approve_existing_release([x[0] for x in identities],review);assert grant["excerpts_per_invitee"]==len(rows)
        k=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        async def key(kid):
            if kid!="fixture":raise ValueError("Unknown fixture key")
            return k.public_key()
        def headers(email,sub):
            t=int(time.time());token=jwt.encode(dict(iss=ISSUER,aud=[AUD],email=email,sub=sub,type="app",iat=t,nbf=t-1,exp=t+180),k,algorithm="RS256",headers={"kid":"fixture","typ":"JWT"})
            return {"Host":HOST,"Cf-Access-Jwt-Assertion":token,"Accept":"application/json, text/event-stream"}
        trust=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);trust.load_verify_locations(cafile=str(ca))
        start=time.perf_counter()
        # Baseline uses the actual same SDK/HTTP/app with only token ranker
        # uncached. No fake tool result or authentication.
        with patch("app.evidence.invited_lexical_cache.ScopedLexicalCache",side_effect=(lambda _:lexical)) if mode=="uncached" else __import__("contextlib").nullcontext():
            app=assemble(cfg,store,rows,PublicBibliography(actual.catalog,actual.catalog_sha256),key_loader=key,bounded_queue=True,inline_receipts=True,stream_compat=True)
        setup_ms=(time.perf_counter()-start)*1000
        counts=Counter()
        async def execute(url):
            async def one(email,sub):
                result={"ok":False,"ops":0,"times":[]}
                async def hook(r):counts[str(r.status_code)]+=1
                try:
                    async with httpx2.AsyncClient(verify=trust,trust_env=False,timeout=20,headers=headers(email,sub),event_hooks={"response":[hook]}) as http:
                        async with Client(streamable_http_client(url,http_client=http),mode="legacy") as client:
                            t=time.perf_counter();a=await client.call_tool("search",{"query":"GRACAR"})
                            if a.is_error:return result
                            result["ops"]+=1;result["times"].append((time.perf_counter()-t)*1000);found=a.structured_content["results"]
                            assert len(found)==5
                            t=time.perf_counter();b=await client.call_tool("search_many",{"queries":["GRA+","GRABC","GRACAR","GRAABD"]})
                            if b.is_error:return result
                            result["ops"]+=1;result["times"].append((time.perf_counter()-t)*1000)
                            assert sum(len(g["results"]) for g in b.structured_content["groups"])<=5
                            item=found[0]["id"];t=time.perf_counter();f=await client.call_tool("fetch",{"id":item})
                            if f.is_error:return result
                            result["ops"]+=1;result["times"].append((time.perf_counter()-t)*1000)
                            assert f.structured_content["text"]==rows[item].text and f.structured_content["url"]==RESOURCE+"/receipts/"+item
                            if probe_sections:
                                nav=await client.call_tool("navigate_sections",{"query":"role assignment","source_identifier":"10.1002/9781119693123"})
                                assert not nav.is_error and nav.structured_content["accessible_verified_sections"]==99
                                entries=nav.structured_content["sections"];assert entries
                                ref=next(e["heading_evidence"] for e in entries if e["heading_evidence"]["id"]!=item)
                                z=await client.call_tool("fetch",{"id":ref["id"]});assert not z.is_error and z.structured_content["text"]==rows[ref["id"]].text and z.structured_content["metadata"]["pdf_page"]==ref["physical_page"]
                                result["ops"]+=2
                                if article_probe:
                                    art=await client.call_tool("navigate_sections",{"query":"all sections","source_identifier":article_probe})
                                    assert not art.is_error and art.structured_content["sections"]
                                    v=art.structured_content["sections"][0];assert v["verification"]=="numbered_layout_exact_body" and v["toc_evidence"] is None and v["printed_page"] is None
                                    ref=v["heading_evidence"];af=await client.call_tool("fetch",{"id":ref["id"]});assert not af.is_error and af.structured_content["text"]==rows[ref["id"]].text
                                    result["ops"]+=2
                            if probe_advisor:
                                draft=dict(schema_version="assignment-v1",data_basis="fictional_test",domain="civilian_business_assignment",agents=3,roles=2,agent_role_caps=[1,1,1],exact_role_demands=[1,1],objective="maximize_total_qualification",q_units=[[9000,8000],[7000,1000],[0,6000]],other_constraints="explicitly_none")
                                a=await client.call_tool("advisor_assess_assignment",{"draft":draft})
                                assert not a.is_error and a.structured_content["status"]=="ready_for_confirmation"
                                result["ops"]+=1
                                b=await client.call_tool("advisor_solve_assignment",{"draft":draft,"confirmation":{"input_digest":a.structured_content["input_digest"],"user_confirmed":True}})
                                assert not b.is_error and b.structured_content["qualification_sum_units"]==15000 and b.structured_content["verified_feasible"]
                                result["ops"]+=1
                            result["ok"]=True
                except Exception:
                    result["error"]="transport_or_protocol_failure"
                return result
            t=time.perf_counter();results=await asyncio.gather(*(one(*i) for i in identities));return results,(time.perf_counter()-t)*1000
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",port));sock.listen(32);server=uvicorn.Server(server_config(app,SimpleNamespace(managed=cfg,listen_port=port)))
            with listener(server,sock):results,elapsed=asyncio.run(execute(f"https://127.0.0.1:{port}/mcp"))
        anomaly=0
        for r,(email,_) in zip(results,identities):
            st=store.status(email)
            expected_searches=7 if probe_sections and article_probe else 6 if probe_sections else 5;expected_fetches=3 if probe_sections and article_probe else 2 if probe_sections else 1
            if r["ok"] and (st["searches"]!=expected_searches or st["fetches"]!=expected_fetches or not 1<=st["characters"]<=520*expected_fetches):anomaly+=1
            if st["searches"]>expected_searches or st["fetches"]>expected_fetches:anomaly+=1
        return dict(mode=mode,advisor_probe=probe_advisor,section_probe=probe_sections,article_probe=bool(probe_sections and article_probe),clients=n,successful_sessions=sum(x["ok"] for x in results),successful_tools=sum(x["ops"] for x in results),budget_anomalies=anomaly,http_statuses=dict(counts),wall_ms=round(elapsed,1),median_tool_ms=round(median([v for x in results for v in x["times"]]),1) if any(x["times"] for x in results) else None,setup_ms=round(setup_ms,1),peak_process_mib=round(peak_mib(),1),free_before_gib=round(headroom,2),free_after_gib=round(free_gib(),2),actual_invitees=False,external_transfer=False,model_calls=0)
def main():
    p=argparse.ArgumentParser();p.add_argument("--config",required=True,type=Path);p.add_argument("--n",type=int,choices=(1,3,5,10),required=True);p.add_argument("--mode",choices=("cached","uncached"),required=True);p.add_argument("--probe-sections",action="store_true");p.add_argument("--probe-advisor",action="store_true");a=p.parse_args()
    print(json.dumps(run(a.config,a.n,a.mode,a.probe_sections,a.probe_advisor),sort_keys=True))
if __name__=="__main__":main()
