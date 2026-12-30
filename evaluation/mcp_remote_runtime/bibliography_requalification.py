"""Actual canonical HTTPS/SDK path, public metadata only, no database/model.

Use only a previously reviewed public bibliography input. Test issuer and
certificate are ephemeral; the actual runtime never publishes a listener.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

import anyio
import httpx2
import uvicorn
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

# Reuse only the prior independent TLS/issuer fixture, not its PostgreSQL path.
from native_requalification import (
    CanonicalAuthority, ENDPOINT, HOST, ISSUER, ISSUER_HOST, RESOURCE, READER,
    authority_server, issuer_certificate, setup, trust, write,
)

if os.environ.get("ECARGO_TEST_INSTALLED_BIBLIOGRAPHY") == "1":
    from ecargo_evidence_server import remote_bibliography_runtime as runtime
    from ecargo_evidence_server.public_bibliography import parse_catalog
else:
    from app.evidence import remote_bibliography_runtime as runtime
    from app.evidence.public_bibliography import parse_catalog


async def verify(url, context, authority, catalog, expected, path):
    token=authority.add("alice","client-a")
    headers={"Host":HOST,"Authorization":"Bearer "+token}
    checks=[]
    calls=0
    async with httpx2.AsyncClient(verify=context,trust_env=False,timeout=8,headers=headers) as http:
        async with Client(streamable_http_client(url,http_client=http)) as client:
            assert {t.name for t in (await client.list_tools()).tools}=={"search","fetch","discover_publications","describe_publication"}
            for doi,row in expected.items():
                for name,args,key,val in (
                    ("discover_publications",{"query":doi},"publications",[row]),
                    ("describe_publication",{"doi":doi},"publication",row),
                    ("search",{"query":doi},"results",[]),
                ):
                    r=await client.call_tool(name,args);calls+=1
                    assert not r.is_error and r.structured_content[key]==val
                checks.append("exact public record, no passage")
            r=await client.call_tool("fetch",{"id":"ev1_"+"0"*64});calls+=1;assert r.is_error
            raw=path.read_bytes();path.write_bytes(b'{}')
            try:
                r=await client.call_tool("discover_publications",{"query":"E-CARGO"});calls+=1
                assert r.structured_content["publications"]==[]
            finally:path.write_bytes(raw)
    body={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}
    def hdr(tok=None,host=HOST):return {"Host":host,"Accept":"application/json, text/event-stream",**({"Authorization":"Bearer "+tok} if tok else {})}
    async with httpx2.AsyncClient(verify=context,trust_env=False,timeout=8,follow_redirects=False) as http:
        for label,tok,host,status in (
            ("anonymous",None,HOST,401),
            ("scope",authority.add("alice","client-a",scope="none"),HOST,401),
            ("audience",authority.add("alice","client-a",aud="https://unexpected.invalid"),HOST,401),
            ("unknown-reader",authority.add("other","client-a"),HOST,401),
            ("wrong-host",token,"wrong.invalid",400),
        ):
            response=await http.post(url,json=body,headers=hdr(tok,host))
            assert response.status_code==status,(label,response.status_code)
            assert "location" not in response.headers
        authority.deactivate(token)
        response=await http.post(url,json=body,headers=hdr(token))
        assert response.status_code==401
        response=await http.get(url.replace("/mcp","/.well-known/oauth-protected-resource/mcp"),headers=hdr())
        assert response.status_code==200 and response.json()["resource"]==RESOURCE
    return {"public_metadata_rows":len(checks),"sdk_tool_calls":calls,"http_negative_controls":6,"authorization_discovery":True,"mutated_catalog_denied":True,"article_body_transfer":0,"database_calls":0,"canonical_issuer_posts":authority.authenticated_calls}


def run(input_path,report):
    raw=input_path.read_bytes();expected=parse_catalog(raw);assert len(expected)==26
    with tempfile.TemporaryDirectory(prefix="ecargo-remote-bibliography-") as tmp:
        root=Path(tmp)/"config";config,doc,_,_=setup(root)
        ca,cert,key=issuer_certificate(root)
        path=root/"catalog.json";path.write_bytes(raw);path.chmod(0o600)
        doc.pop("db_name");doc.pop("db_role")
        doc.update(profile=runtime.PROFILE,resource=RESOURCE,issuer=ISSUER,introspection_endpoint=ENDPOINT,clients=["client-a"],issuer_ca=ca.name,listen_port=28769,approved_item_ids=[],public_bibliography_manifest=path.name,public_bibliography_sha256=hashlib.sha256(raw).hexdigest())
        write(root/"readers.json",{"bindings":[READER]})
        write(config,doc)
        checks=0
        for invalid in (dict(doc,approved_item_ids=[{}]),dict(doc,approved_item_ids=["ev1_"+"a"*64]*2),dict(doc,db_name="unexpected"),dict(doc,clients=[{}]),dict(doc,public_bibliography_sha256="bad"),dict(doc,resource="http://example.invalid/mcp")):
            write(config,invalid)
            try:runtime.read_settings(config,enabled=True)
            except ValueError:checks+=1
            else:raise AssertionError("Invalid config accepted")
        write(config,doc)
        try:runtime.read_settings(config)
        except ValueError:checks+=1
        else:raise AssertionError("Activation not explicit")
        installed=os.environ.get("ECARGO_TEST_INSTALLED_BIBLIOGRAPHY")=="1"
        command=([str(Path(sys.executable).with_name("ecargo-evidence-remote-bibliography"))] if installed
                 else [sys.executable,"-m","app.evidence.remote_bibliography_runtime"])
        cmd=command+["--config",str(config),"--validate-config-only"]
        env={"PATH":os.defpath,"PYTHONDONTWRITEBYTECODE":"1"}
        if not installed:env["PYTHONPATH"]=str(Path(__file__).resolve().parents[2]/"backend")
        off=subprocess.run(cmd,capture_output=True,text=True,env=env,cwd=root,timeout=15)
        on=subprocess.run(cmd+["--enable-remote-bibliography"],capture_output=True,text=True,env=env,cwd=root,timeout=15)
        assert off.returncode==1 and on.returncode==0
        assert json.loads(on.stdout)=={"status":"reviewed_configuration_not_started","metadata_only":True}
        secret=secrets.token_hex(32);authority=CanonicalAuthority(doc,secret)
        original=anyio.connect_tcp
        with socket.socket() as issuer_sock,socket.socket() as rsock:
            issuer_sock.bind(("127.0.0.1",0));issuer_sock.listen(16)
            rsock.bind(("127.0.0.1",0));rsock.listen(16)
            port=rsock.getsockname()[1];doc["listen_port"]=port;write(config,doc)
            async def connect(remote_host,remote_port,**kwargs):
                if remote_host==ISSUER_HOST and remote_port==443:
                    return await original("127.0.0.1",issuer_sock.getsockname()[1],**kwargs)
                if remote_host=="127.0.0.1":return await original(remote_host,remote_port,**kwargs)
                raise AssertionError("Nonfixture network refused")
            with patch.dict(os.environ,{runtime.SECRET_ENV:secret},clear=True),patch.object(anyio,"connect_tcp",connect),patch.object(runtime.local,"_reader_engine",side_effect=AssertionError("No database permitted")),authority_server(authority,issuer_sock,cert,key):
                app,settings=runtime.build_candidate(config,enabled=True)
                server=uvicorn.Server(runtime.server_config(app,settings))
                thread=threading.Thread(target=server.run,kwargs={"sockets":[rsock]},daemon=True);thread.start()
                try:
                    for _ in range(200):
                        if server.started:break
                        time.sleep(.025)
                    assert server.started
                    result=asyncio.run(verify(f"https://127.0.0.1:{port}/mcp",trust(root/"issuer-ca.pem"),authority,path,expected,path))
                finally:server.should_exit=True;thread.join(10)
                assert not thread.is_alive()
        result.update(config_controls=checks,cli_controls=2,public_metadata_sha256=hashlib.sha256(raw).hexdigest(),installed_runtime=os.environ.get("ECARGO_TEST_INSTALLED_BIBLIOGRAPHY")=="1",actual_public_listener=False,actual_model_calls=0,sql_path_tested=False)
        report.write_text(json.dumps(result,indent=2)+"\n")
        print(json.dumps(result))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--catalog",type=Path,required=True);p.add_argument("--report",type=Path,required=True);a=p.parse_args();run(a.catalog,a.report)
