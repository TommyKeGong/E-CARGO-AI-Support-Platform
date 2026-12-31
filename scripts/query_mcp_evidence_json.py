"""Read-only machine-readable evidence CLI for an explicit local approved STDIO pack.

The reusable read_once function accepts an already authenticated official MCP
Client. It never opens an evidence DB, issues grants, generates answers, or
implements a competing retrieval engine. This CLI configures only the existing
local STDIO transport; remote hosts must establish their own OAuth session.
"""
from __future__ import annotations
import argparse,asyncio,json,logging,re,sys,tempfile
from pathlib import Path
from try_mcp_local_evidence import validate_listing

async def read_once(client,query,selection=0):
    if not isinstance(query,str) or not 1<=len(query.strip())<=512 or len(query)>512 or type(selection) is not int or not 0<=selection<=5:
        raise ValueError("Bounded query and result selection required")
    sr=await client.call_tool("search",{"query":query})
    if sr.is_error:return {"status":"search_unavailable","results":[],"evidence":None}
    data=sr.structured_content
    if not isinstance(data,dict) or set(data)!={"results"} or not isinstance(data["results"],list) or len(data["results"])>5:raise ValueError("Unexpected listing shape")
    rows=[validate_listing(r) for r in data["results"]]
    if len({r["id"] for r in rows})!=len(rows):raise ValueError("Duplicate listing ID")
    if not rows:return {"status":"no_visible_results","results":[],"evidence":None}
    if selection==0:return {"status":"listed_not_answered","results":rows,"evidence":None}
    if selection>len(rows):return {"status":"selection_outside_results","results":rows,"evidence":None}
    selected=rows[selection-1]
    fr=await client.call_tool("fetch",{"id":selected["id"]})
    if fr.is_error:return {"status":"evidence_unavailable","results":rows,"evidence":None}
    d=fr.structured_content
    if not isinstance(d,dict) or set(d)!={"id","title","url","text","metadata"} or any(d.get(k)!=v for k,v in selected.items()) or not isinstance(d["text"],str) or not 1<=len(d["text"])<=3600:raise ValueError("Unexpected evidence envelope")
    m=d["metadata"]
    if not isinstance(m,dict) or not {"edition","locator","pdf_page"}<=set(m) or not set(m)<={"edition","locator","pdf_page","doi","isbn","attribution","license_url"} or not isinstance(m["edition"],str) or not re.fullmatch(r"[0-9a-f]{64}",m["edition"]) or type(m["pdf_page"]) is not int or m["pdf_page"]<1:raise ValueError("Missing exact evidence provenance")
    if any(not isinstance(v,str) or not v for k,v in m.items() if k!="pdf_page") or (("attribution" in m)!=("license_url" in m)):raise ValueError("Invalid evidence provenance")
    return {"status":"exact_evidence_not_answered","results":rows,"evidence":d}
def main():
    p=argparse.ArgumentParser(allow_abbrev=False,description=__doc__);p.add_argument("--pack",type=Path,required=True);p.add_argument("--principal",required=True);p.add_argument("--query",required=True);p.add_argument("--select",type=int,choices=range(6),default=0);a=p.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        # Source developer diagnostic; no database connection or arbitrary
        # command/URL configuration. The existing server independently validates
        # the fixed operator bindings and transfer flags on every call.
        if not a.pack.is_absolute() or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}",a.principal):raise ValueError("Explicit local bindings required")
        from mcp import Client,StdioServerParameters
        backend=Path(__file__).resolve().parents[1]/"backend"
        async def run(tmp):
            params=StdioServerParameters(command=sys.executable,args=["-B","-m","app.evidence.stdio_pack","--pack",str(a.pack),"--principal",a.principal],cwd=tmp,env={"PYTHONPATH":str(backend),"PYTHONDONTWRITEBYTECODE":"1","PYTHONUTF8":"1"})
            async with Client(params,read_timeout_seconds=15) as c:return await read_once(c,a.query,a.select)
        with tempfile.TemporaryDirectory(prefix="ecargo-evidence-json-") as tmp:r=asyncio.run(run(tmp))
        print(json.dumps(r,ensure_ascii=True,sort_keys=True));return 0 if r["status"] in {"no_visible_results","listed_not_answered","exact_evidence_not_answered"} else 1
    except (Exception,KeyboardInterrupt):
        print(json.dumps({"status":"unavailable_or_invalid","results":[],"evidence":None}));return 2
if __name__=="__main__":raise SystemExit(main())
