"""Real SDK wire handshake/list/search/fetch, synthetic fixtures only, no model."""
from __future__ import annotations
import argparse
import asyncio
from contextlib import contextmanager
from importlib.metadata import version
import json
from pathlib import Path
import socket
from threading import Thread
import time

import uvicorn
from mcp import Client
from app.evidence.mcp_adapter import make_server
from app.evidence.service import Evidence, EvidenceService, MemoryRepository, Release

READER="n1-local-synthetic"
URI="https://example.invalid/fixture.pdf#page=3"
TITLE="Synthetic listing guidance fixture"
DOI="10.5555/guidance"
ITEMS=(
    Evidence("a","sample-edition-1","p3:1-40",TITLE,"Amber fixture uses index cards.",URI,3,DOI),
    Evidence("a","sample-edition-1","p3:41-80",TITLE,"Amber fixture uses paper folders.",URI,3,DOI),
    Evidence("a","sample-edition-2","p3:1-40",TITLE,"Amber fixture uses blue index cards.",URI,3,DOI),
    Evidence("b","sample-edition-1","p4:1-40","Other synthetic fixture","Birch fixture has green dividers.","https://example.invalid/other.pdf#page=4",4,"10.5555/other"),
    Evidence("c","sample-edition-1","p5:1-40","Sealed synthetic fixture","Teal sealed fixture never transfers.","https://example.invalid/sealed.pdf#page=5",5,"10.5555/sealed")
)

@contextmanager
def wire():
    repo=MemoryRepository(tuple(Release(item,frozenset({READER}),i<4) for i,item in enumerate(ITEMS)))
    service=EvidenceService(repo,retrieval_mode="bm25")
    sdk=make_server(service,lambda:READER)
    app=sdk.streamable_http_app(stateless_http=True,json_response=True,host="127.0.0.1")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        server=uvicorn.Server(uvicorn.Config(app,log_level="error",access_log=False,proxy_headers=False))
        thread=Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:break
                time.sleep(.025)
            assert server.started
            yield f"http://127.0.0.1:{sock.getsockname()[1]}/mcp"
        finally:
            server.should_exit=True
            thread.join(8)
            assert not thread.is_alive()

async def trial(url,mode):
    samples=[]
    async def never_sample(*args,**kwargs):
        samples.append(1)
        raise AssertionError("No model/sampling permitted")
    async with Client(url,mode=mode,read_timeout_seconds=10,sampling_callback=never_sample) as client:
        handshake=client.session.initialize_result or client.session.discover_result
        assert handshake is not None
        assert client.instructions==handshake.instructions
        listing=await client.list_tools()
        tools={t.name:t.model_dump(mode="json",by_alias=True,exclude_none=True) for t in listing.tools}
        assert set(tools)=={"search","fetch"}
        trace=[]
        async def call(name,args,error=False):
            res=await client.call_tool(name,args)
            assert res.is_error==error
            if error:
                value=res.content[0].text
            else:
                value=res.structured_content
                assert len(res.content)==1 and json.loads(res.content[0].text)==value
            trace.append({"tool":name,"arguments":args,"is_error":error,"value":value})
            return value
        first=await call("search",{"query":"10.5555/guidance amber"})
        refs=first["results"]
        assert len(refs)==3 and {r["id"] for r in refs}=={x.id for x in ITEMS[:3]}
        assert all(set(r)=={"id","title","url"} and r["url"]==URI for r in refs)
        byid={x.id:x for x in ITEMS}
        for ref in refs:
            value=await call("fetch",{"id":ref["id"]})
            assert value==byid[ref["id"]].document()
        other=await call("search",{"query":"10.5555/other birch"})
        assert other=={"results":[ITEMS[3].listing()]}
        assert await call("fetch",{"id":other["results"][0]["id"]})==ITEMS[3].document()
        for query in ("unmatchedword","10.5555/unavailable","10.5555/sealed"):
            assert await call("search",{"query":query})=={"results":[]}
        deny=await call("fetch",{"id":ITEMS[4].id},True)
        unknown=await call("fetch",{"id":"ev1_"+"f"*64},True)
        assert deny==unknown
        info=client.server_info
        assert info is not None and info.name=="E-CARGO Evidence"
        assert not samples
        return {"mode":mode,"handshake":"initialize" if client.session.initialize_result else "discover",
                "protocol_version":client.protocol_version,"server_info":info.model_dump(mode="json",by_alias=True,exclude_none=True),
                "instructions":handshake.instructions,"capabilities":client.server_capabilities.model_dump(mode="json",by_alias=True,exclude_none=True),
                "tools":tools,"trace":trace,"sampling_calls":len(samples)}

async def run():
    with wire() as endpoint:
        return [await trial(endpoint,m) for m in ("legacy","auto")]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--compare",type=Path)
    args=p.parse_args()
    receipt={"sdk_version":version("mcp"),"synthetic_only":True,"external_ai_hosts":0,"results":asyncio.run(run())}
    if args.compare:
        old=json.loads(args.compare.read_text())
        for before,after in zip(old["results"],receipt["results"],strict=True):
            assert before["mode"]==after["mode"] and before["handshake"]==after["handshake"]
            assert before["protocol_version"]==after["protocol_version"]
            assert before["capabilities"]==after["capabilities"]
            assert before["trace"]==after["trace"]
            assert before["server_info"]["name"]==after["server_info"]["name"]
            assert after["server_info"]["version"]=="0.1.0"
            assert after["instructions"] and after["instructions"]!=before["instructions"]
            for name in before["tools"]:
                t0,t1=before["tools"][name],after["tools"][name]
                assert t0["description"]!=t1["description"]
                assert {k:v for k,v in t0.items() if k!="description"}=={k:v for k,v in t1.items() if k!="description"}
        receipt["baseline_parity_except_guidance_and_version"]=True
    with args.out.open("x") as f:json.dump(receipt,f,indent=2);f.write("\n")
    print([(r["mode"],r["handshake"],r["protocol_version"],r["server_info"]["version"],len(r["trace"]),bool(r["instructions"])) for r in receipt["results"]])
if __name__=="__main__":main()
