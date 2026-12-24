"""Installed official SDK feasibility for exact closed output schema plus result metadata."""

from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
from contextlib import contextmanager
from typing import Annotated

import pydantic_core
import uvicorn
from app.evidence.mcp_adapter import Results
from mcp import Client
from mcp.server import MCPServer
from mcp.types import CallToolResult, TextContent
from pydantic import Field

KEY = "dev.kegong.ecargo/locations"
DATA = {
    "results": [
        {
            "id": "ev1_" + "a" * 64,
            "title": "Fictional duplicate title",
            "url": "https://example.invalid/source#page=1",
        }
    ]
}
META = {
    KEY: {
        "version": 1,
        "offset_unit": "normalized-page-codepoints",
        "locations": [
            {
                "id": DATA["results"][0]["id"],
                "physical_pdf_page": 1,
                "start": 0,
                "end": 10,
            }
        ],
    }
}


def server(opt):
    mcp = MCPServer("Synthetic feasibility", "WARNING")
    if not opt:

        @mcp.tool()
        async def search(
            query: Annotated[str, Field(min_length=1, max_length=512)],
        ) -> Results:
            """Synthetic fixture."""
            return Results.model_validate(DATA)
    else:

        @mcp.tool()
        async def search(
            query: Annotated[str, Field(min_length=1, max_length=512)],
        ) -> Annotated[CallToolResult, Results]:
            """Synthetic fixture."""
            model = Results.model_validate(DATA)
            return CallToolResult(
                content=[
                    TextContent(
                        type="text",
                        text=pydantic_core.to_json(model, fallback=str).decode(),
                    )
                ],
                structured_content=model.model_dump(mode="json", by_alias=True),
                _meta=META,
            )

    return mcp


@contextmanager
def wire(mcp):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        srv = uvicorn.Server(
            uvicorn.Config(
                mcp.streamable_http_app(
                    stateless_http=True, json_response=True, host="127.0.0.1"
                ),
                log_level="error",
                access_log=False,
                proxy_headers=False,
            )
        )
        th = threading.Thread(target=srv.run, kwargs={"sockets": [sock]}, daemon=True)
        th.start()
        try:
            for _ in range(200):
                if srv.started:
                    break
                time.sleep(0.02)
            assert srv.started
            yield f"http://127.0.0.1:{sock.getsockname()[1]}/mcp"
        finally:
            srv.should_exit = True
            th.join(10)
            assert not th.is_alive()


async def probe():
    out = []
    for mode in ("legacy", "auto"):
        observed = []
        for opt in (False, True):
            with wire(server(opt)) as url:
                async with Client(url, mode=mode, read_timeout_seconds=10) as client:
                    tools = (await client.list_tools()).tools
                    assert len(tools) == 1
                    got = await client.call_tool("search", {"query": "fixture"})
                    assert not got.is_error and got.structured_content == DATA
                    observed.append(
                        (
                            tools[0].model_dump(mode="json", by_alias=True),
                            got,
                            client.protocol_version,
                        )
                    )
        default, extended = observed
        assert default[0] == extended[0]
        assert default[1].content == extended[1].content
        assert default[1].structured_content == extended[1].structured_content
        assert (
            KEY not in (default[1].meta or {})
            and (extended[1].meta or {})[KEY] == META[KEY]
        )
        out.append(
            {
                "mode": mode,
                "protocol": extended[2],
                "same_schema": True,
                "content_exact": True,
                "structured_exact": True,
                "vendor_meta_preserved": True,
            }
        )
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    asyncio.run(probe())
