"""Read-only, access-checked HTML receipts for an immutable released passage.

This is a child route of the existing protected MCP resource, not a sign-in page.
It accepts the already verified authorization context only. No bearer URL, cookie,
raw source file/neighbor/fallback route, external asset, or URI fetch is needed.
"""

from __future__ import annotations

from hashlib import sha256
from html import escape
from threading import BoundedSemaphore
from urllib.parse import urlsplit

import anyio
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.middleware.bearer_auth import RequireAuthMiddleware
from mcp.server.auth.routes import build_resource_metadata_url
from pydantic import AnyHttpUrl
from starlette.requests import Request
from starlette.responses import HTMLResponse, PlainTextResponse

from .protected import READ_SCOPE

STANDARD = {
    "Cache-Control": "no-store, private",
    "Vary": "Authorization",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Content-Security-Policy": (
        "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
    ),
}


def render(doc: dict, *, publisher_link: bool = True) -> str:
    meta = doc["metadata"]

    def e(value):
        return escape(str(value), quote=True)

    table = "".join(
        f"<dt>{name}</dt><dd>{e(value)}</dd>"
        for name, value in (
            ("Evidence ID", doc["id"]),
            ("Edition", meta["edition"]),
            ("Physical page (pinned edition)", meta.get("pdf_page", "Not recorded")),
            ("Evidence locator", meta["locator"]),
            ("Excerpt SHA-256", sha256(doc["text"].encode("utf-8")).hexdigest()),
            ("DOI", meta.get("doi") or "Not recorded"),
            ("ISBN", meta.get("isbn") or "Not recorded"),
            ("Attribution", meta.get("attribution") or "Not recorded"),
            ("License", meta.get("license_url") or ("Not an open license; only recipient-authorized limited excerpt" if meta.get("sharing_basis") else "Not recorded")),
        )
    )
    # Canonical citation URLs are validated by Evidence; render as escaped HTTPS
    # only, never redirect or fetch a publisher server. URLs cannot carry bearers.
    publish = doc["url"]
    source = (
        f'<a href="{e(publish)}" rel="noreferrer noopener external">Publisher source</a>. '
        "The publisher may serve a different revision; the page above refers to the pinned edition."
        if urlsplit(publish).scheme == "https"
        else "No public publisher link."
    )
    if not publisher_link:
        source = "This page displays only the retrieved excerpt; bibliographic DOI is listed above."
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>Evidence receipt</title></head><body><main><h1>Evidence receipt</h1>"
        f"<h2>{e(doc['title'])}</h2><blockquote>{e(doc['text'])}</blockquote>"
        f"<dl>{table}</dl><p>{source}</p></main></body></html>"
    )


def add_receipts(app, service, resource: str, *, access_context=None):
    """Apply SDK authorization middleware to this route on its existing protected ASGI app."""
    endpoint = urlsplit(resource)
    expected_origin = f"{endpoint.scheme}://{endpoint.netloc}"
    slots = BoundedSemaphore(4)

    async def page(scope, receive, send):
        token = get_access_token()
        principal = (token.claims or {}).get("evidence_principal") if token else None
        if (
            not token
            or token.resource != resource
            or READ_SCOPE not in token.scopes
            or not principal
        ):
            out = PlainTextResponse("Evidence unavailable", status_code=404)
        elif access_context is not None and (principal := access_context(token)) is None:
            out = PlainTextResponse("Evidence unavailable", status_code=404)
        elif not slots.acquire(blocking=False):
            out = PlainTextResponse("Service unavailable", status_code=503)
        else:
            try:
                doc = await anyio.to_thread.run_sync(
                    service.fetch, principal, scope["path_params"]["item_id"]
                )
                out = HTMLResponse(render(doc))
            except LookupError:
                out = PlainTextResponse("Evidence unavailable", status_code=404)
            except Exception:
                out = PlainTextResponse("Service unavailable", status_code=503)
            finally:
                slots.release()
        await out(scope, receive, send)

    auth = RequireAuthMiddleware(
        page,
        [READ_SCOPE],
        build_resource_metadata_url(AnyHttpUrl(resource)),
        scopes_supported=[READ_SCOPE],
    )

    class Guard:
        async def __call__(self, scope, receive, send):
            async def private_send(message):
                if message["type"] == "http.response.start":
                    message = {
                        **message,
                        "headers": [
                            *message.get("headers", []),
                            *((k.lower().encode(), v.encode()) for k, v in STANDARD.items()),
                        ],
                    }
                await send(message)

            request = Request(scope)
            if request.headers.get("host") != endpoint.netloc or request.headers.get(
                "origin"
            ) not in (None, expected_origin):
                await PlainTextResponse("Not available", status_code=403)(
                    scope, receive, private_send
                )
            elif scope.get("query_string"):
                await PlainTextResponse("Parameters not accepted", status_code=400)(
                    scope, receive, private_send
                )
            else:
                await auth(scope, receive, private_send)

    app.add_route(endpoint.path + "/receipts/{item_id}", Guard(), methods=["GET"])
