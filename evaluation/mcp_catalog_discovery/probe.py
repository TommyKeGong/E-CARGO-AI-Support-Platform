"""Measure the unchanged adapter's catalog behavior with official MCP and fictional data only."""
import argparse
import asyncio
import importlib.util
import json
from pathlib import Path
from importlib.metadata import version
from mcp import Client


async def probe(url, mode):
    async with Client(url, mode=mode, read_timeout_seconds=10) as c:
        h = c.session.initialize_result or c.session.discover_result
        listed = await c.session.list_resources()
        templates = await c.session.list_resource_templates()
        tools = await c.list_tools()
        concrete = await c.call_tool("search", {"query":"10.5555/other birch"})
        assert not listed.resources and not templates.resource_templates
        assert set(x.name for x in tools.tools) == {"search","fetch"}
        assert not concrete.is_error and len(concrete.structured_content["results"]) == 1
        return {
            "protocol":c.protocol_version, "mode":mode,
            "resource_capability_advertised": h.capabilities.resources is not None,
            "listed_count":len(listed.resources), "template_count": len(templates.resource_templates),
            "tools": sorted(x.name for x in tools.tools), "known_fixture_search_results":1,
        }


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    spec=importlib.util.spec_from_file_location(
        "n1_wire", Path(__file__).resolve().parent.parent/"mcp_client_guidance/run.py")
    wire=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wire)
    with wire.wire() as url:
        results=[asyncio.run(probe(url,m)) for m in ("legacy","auto")]
    with args.out.open("x") as f:
        json.dump({"sdk":version("mcp"), "fixture":"synthetic_loopback","results":results,
                   "production_changes":False,"commercial_host_calls":0,"generation_calls":0},f,indent=2)
        f.write("\n")
