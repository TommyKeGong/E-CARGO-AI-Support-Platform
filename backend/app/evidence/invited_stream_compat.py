"""Legacy standalone Streamable HTTP GET compatibility, with no session state.

POST remains the SDK transport. The optional GET stream has no server-initiated
messages; only SSE heartbeat comments, with a bounded lifetime and fresh access
check each interval. It cannot carry evidence or consume a retrieval slot.
"""
from __future__ import annotations
import asyncio
import json
from pathlib import Path
from threading import BoundedSemaphore
from urllib.parse import urlsplit

from mcp.server.streamable_http import check_accept_headers
from mcp.server.transport_security import TransportSecurityMiddleware, TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse, StreamingResponse


class StandaloneGetStream:
    LIMIT = 2
    INTERVAL = 2
    DURATION = 12

    def __init__(self, app, resource, active):
        self.app = app
        self.active = active
        self.slots = BoundedSemaphore(self.LIMIT)
        u = urlsplit(resource)
        self.transport = TransportSecurityMiddleware(TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[u.netloc], allowed_origins=[f"{u.scheme}://{u.netloc}"],
        ))

    async def __call__(self, scope, receive, send):
        if not (scope["type"] == "http" and scope["path"] == "/mcp" and scope["method"] == "GET"):
            return await self.app(scope, receive, send)
        request = Request(scope, receive)
        rejected = await self.transport.validate_request(request)
        if rejected is not None:
            return await rejected(scope, receive, send)
        if not check_accept_headers(request)[1]:
            return await JSONResponse({"jsonrpc":"2.0","id":"server-error","error":{"code":-32600,"message":"Not Acceptable: Client must accept text/event-stream"}}, status_code=406, headers={"Cache-Control":"no-store, private"})(scope, receive, send)
        if not await self.active():
            return await JSONResponse({"status":"unauthorized"}, status_code=401, headers={"Cache-Control":"no-store, private"})(scope, receive, send)
        if not self.slots.acquire(blocking=False):
            return await JSONResponse({"status":"temporarily_unavailable"}, status_code=503, headers={"Retry-After":"2","Cache-Control":"no-store, private"})(scope, receive, send)

        async def events():
            # No fake JSON-RPC response or deprecated endpoint event. This
            # read-only server has no unsolicited notification subscriptions.
            for _ in range(self.DURATION // self.INTERVAL):
                if not await self.active():
                    return
                yield b": keepalive\r\n\r\n"
                await asyncio.sleep(self.INTERVAL)
        try:
            return await StreamingResponse(events(), media_type="text/event-stream", headers={
                "Cache-Control": "no-store, private, no-transform",
                "X-Accel-Buffering": "no",
                "X-Content-Type-Options": "nosniff",
            })(scope, receive, send)
        finally:
            self.slots.release()


class AggregateTransportDiagnostics:
    """Bounded fixed-cardinality response counters; no request contents/IDs/time."""
    def __init__(self, app, target):
        self.app = app
        self.target = Path(target)
        self.data = {}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] != "/mcp":
            return await self.app(scope, receive, send)
        method = scope["method"] if scope["method"] in {"GET","POST","DELETE","HEAD","OPTIONS"} else "OTHER"
        has_json, has_sse = check_accept_headers(Request(scope))
        accept = "both" if has_json and has_sse else "json" if has_json else "sse" if has_sse else "other"

        async def counted(message):
            if message["type"] == "http.response.start":
                status = message["status"]
                # Only a finite set of protocol status buckets. No URLs, body,
                # token, account, request ID, timestamp or client/IP retained.
                label = str(status) if status in {200,202,400,401,403,404,405,406,409,413,415,429,500,503} else "other"
                key = f"{method}/{accept}/{label}"
                self.data[key] = min(1_000_000, self.data.get(key,0)+1)
                try:
                    # Atomically replace an operator-owned state-directory file.
                    tmp = self.target.with_suffix(".tmp")
                    tmp.write_text(json.dumps(self.data, sort_keys=True), encoding="utf-8")
                    tmp.replace(self.target)
                except OSError:
                    pass # observability must not change protocol behavior
            await send(message)
        return await self.app(scope, receive, counted)
