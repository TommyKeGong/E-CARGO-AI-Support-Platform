"""Run from clean cwd with official SDK and source or an installed wheel, no network/model."""

import argparse
import asyncio
import importlib
import json

from mcp import Client


async def probe(namespace, expected):
    a = importlib.import_module(namespace + ".mcp_adapter")
    s = importlib.import_module(namespace + ".service")
    item = s.Evidence(
        "synthetic",
        "synthetic-edition",
        "p1:0-12",
        "Invented title",
        "Amber fixture uses index cards.",
        "https://example.invalid/invented",
        1,
    )
    repository = s.MemoryRepository((s.Release(item, frozenset({"invented"}), True),))
    service = s.EvidenceService(repository, retrieval_mode="bm25")
    rows = []
    for mode, protocol, kind in (
        ("legacy", "2025-11-25", "initialize"),
        ("auto", "2026-07-28", "discover"),
    ):
        server = a.make_server(service, lambda: "invented")
        async with Client(server, mode=mode) as client:
            handshake = (
                client.session.initialize_result or client.session.discover_result
            )
            observed = "initialize" if client.session.initialize_result else "discover"
            assert handshake is not None and observed == kind
            assert client.protocol_version == protocol
            assert (
                client.server_info.version == expected
                and client.server_info.name == "E-CARGO Evidence"
            )
            listing = await client.list_tools()
            tools = {
                t.name: t.model_dump(mode="json", by_alias=True, exclude_none=True)
                for t in listing.tools
            }
            assert set(tools) == {"search", "fetch"}
            assert {
                name: set(tool["inputSchema"]["properties"])
                for name, tool in tools.items()
            } == {"search": {"query"}, "fetch": {"id"}}
            search = await client.call_tool("search", {"query": "amber"})
            assert not search.is_error and search.structured_content == {
                "results": [item.listing()]
            }
            fetch = await client.call_tool("fetch", {"id": item.id})
            assert not fetch.is_error and fetch.structured_content == item.document()
            rows.append(
                {
                    "handshake": kind,
                    "protocol": protocol,
                    "software_version": client.server_info.version,
                    "wire_schema_and_synthetic_result_exact": True,
                }
            )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--namespace",
        choices=("app.evidence", "ecargo_evidence_local", "ecargo_evidence_server"),
        required=True,
    )
    parser.add_argument("--expected", required=True)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(probe(args.namespace, args.expected)), sort_keys=True))
