"""Installed-wheel RECORD and local console/stdio acceptance; no networks or raw user data."""
import argparse
import asyncio
import base64
import hashlib
import importlib.metadata as md
import json
import os
import subprocess
import sys
from importlib.resources import files
from pathlib import Path

COMMIT="73cf201762f61ac0df4193b637dc128cb47ecd4e"
VERSION="1.0.0+git."+COMMIT[:12]


def record(kind):
    name="ecargo-evidence-"+kind
    namespace=name.replace("-","_")
    dist=md.distribution(name)
    assert dist.metadata["Name"]==name and dist.version==VERSION
    manifest=json.loads(files(namespace).joinpath("SOURCE_MANIFEST.json").read_bytes())
    assert manifest["source_commit"]==COMMIT
    n=0
    paths=[]
    for entry in dist.files:
        parts=entry.parts
        if not parts or parts[0]!=namespace:
            continue
        if "__pycache__" in parts:
            continue
        raw=dist.locate_file(entry).read_bytes()
        assert entry.hash.mode=="sha256"
        assert entry.hash.value==base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")
        assert entry.size==len(raw)
        paths.append(str(entry))
        n+=1
    assert len(paths)==len(set(paths))
    assert namespace+"/mcp_adapter.py" in paths
    return {"package_files_verified":n,"metadata_version":dist.version,"manifest_source_commit":COMMIT}


async def stdio():
    from mcp import Client, StdioServerParameters
    from ecargo_evidence_local.stdio_pack import parse_pack
    pack=files("ecargo_evidence_local").joinpath("synthetic.json")
    item=parse_pack(pack.read_bytes(),"local-demo")[0].evidence
    command=str(Path(sys.executable).parent/("ecargo-evidence-local.exe" if os.name=="nt" else "ecargo-evidence-local"))
    params=StdioServerParameters(command=command,args=["--pack",str(pack),"--principal","local-demo"],cwd=Path.cwd())
    rows=[]
    for mode,protocol,handshake in (("legacy","2025-11-25","initialize"),("auto","2026-07-28","discover")):
        async with Client(params,mode=mode,read_timeout_seconds=10) as client:
            assert client.server_info.version==VERSION
            assert client.protocol_version==protocol
            assert ("initialize" if client.session.initialize_result else "discover")==handshake
            listing=await client.list_tools()
            assert {t.name for t in listing.tools}=={"search","fetch"}
            got=await client.call_tool("search",{"query":item.doi})
            assert not got.is_error and got.structured_content=={"results":[item.listing()]}
            doc=await client.call_tool("fetch",{"id":item.id})
            assert not doc.is_error and doc.structured_content==item.document()
            rows.append({"handshake":handshake,"protocol":protocol,"version":VERSION,"synthetic_search_fetch_exact":True})
    return rows


def entrypoint_exit(kind):
    command=str(Path(sys.executable).parent/("ecargo-evidence-"+kind+(".exe" if os.name=="nt" else "")))
    args=[] if kind=="local" else ["--config","missing-fixture-config-not-present.json"]
    result=subprocess.run([command,*args],input=b"",capture_output=True,timeout=15)
    assert result.returncode==(0 if kind=="local" else 1)
    return {"exit":result.returncode,"stdout_empty":not result.stdout,"expected":True}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("kind",choices=("local","server"))
    a=p.parse_args()
    result=record(a.kind)
    if a.kind=="local":
        result["real_console_stdio"]=asyncio.run(stdio())
    result["entrypoint_exit"]=entrypoint_exit(a.kind)
    print(json.dumps(result,sort_keys=True))
