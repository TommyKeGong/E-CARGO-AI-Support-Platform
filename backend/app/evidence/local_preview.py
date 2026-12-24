"""Run a synthetic-only MCP preview; no database, model, secrets or outside host."""

from __future__ import annotations

import argparse
from contextlib import asynccontextmanager

import uvicorn
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Mount, Route

from .mcp_adapter import make_server
from .service import Evidence, EvidenceService, MemoryRepository, Release

READER = "loopback-synthetic-preview"
PREFIX = "127.0.0.1"


def sample_releases(port: int) -> tuple[Release, ...]:
    # Entirely invented and intentionally unrelated to the E-CARGO book or papers.
    data = (
        ("alpha", "Synthetic fixture: Alder", "The Alder fixture uses amber index cards.", True),
        ("birch", "Synthetic fixture: Birch", "The Birch fixture uses green dividers.", True),
        (
            "sealed",
            "Unreleased synthetic item",
            "Teal folders belong to the sealed fixture.",
            False,
        ),
    )
    return tuple(
        Release(
            Evidence(key, "sample-v1", key, title, body, f"http://{PREFIX}:{port}/sample/{key}"),
            frozenset({READER}),
            permitted,
        )
        for key, title, body, permitted in data
    )


def preview_app(port: int):
    if not 1 <= port <= 65535:
        raise ValueError("Invalid port")
    repo = MemoryRepository(sample_releases(port))
    service = EvidenceService(repo)
    sdk = make_server(service, lambda: READER)
    mcp = sdk.streamable_http_app(
        stateless_http=True, json_response=True, max_request_body_size=32768, host=PREFIX
    )

    async def source(request):
        item = next(
            (r for r in repo.visible(READER) if r.locator == request.path_params["key"]), None
        )
        if not item:
            return PlainTextResponse("Evidence unavailable", status_code=404)
        return PlainTextResponse(f"{item.title}\n{item.text}")

    @asynccontextmanager
    async def lifespan(_):
        async with mcp.router.lifespan_context(mcp):
            yield

    app = Starlette(routes=[Route("/sample/{key}", source), Mount("/", app=mcp)], lifespan=lifespan)

    async def loopback_only(scope, receive, send):
        if scope["type"] == "http":
            headers = dict(scope["headers"])
            expected = f"{PREFIX}:{port}".encode()
            if (
                (scope.get("client") or (None,))[0] != PREFIX
                or headers.get(b"host") != expected
                or headers.get(b"origin") not in (None, b"http://" + expected)
            ):
                await PlainTextResponse("Not available", status_code=403)(scope, receive, send)
                return
        await app(scope, receive, send)

    return loopback_only


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    port = parser.parse_args().port
    uvicorn.run(
        preview_app(port),
        host=PREFIX,
        port=port,
        access_log=False,
        proxy_headers=False,
        log_level="warning",
    )
