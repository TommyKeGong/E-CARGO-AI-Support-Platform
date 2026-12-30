"""Shared canonical TLS loopback transport guard; no database imports."""
from __future__ import annotations
import ipaddress,re,ssl
from urllib.parse import urlsplit
from starlette.responses import JSONResponse

def _dns_https(value, *, resource=False):
    if not isinstance(value, str) or not value.isascii() or not 1 <= len(value) <= 1024:
        raise ValueError("Explicit canonical HTTPS DNS endpoint required")
    url = urlsplit(value)
    host = url.hostname or ""
    labels = host.split(".")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("DNS endpoint required")
    if (
        url.scheme != "https"
        or url.netloc != host
        or len(host) > 253
        or len(labels) < 2
        or labels[-1].isdigit()
        or host.endswith((".localhost", ".local", ".internal"))
        or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)
        or not re.fullmatch(r"(?:/[A-Za-z0-9._~-]+)*", url.path)
        or any(part in (".", "..") for part in url.path.split("/"))
        or value != f"https://{host}{url.path}"
        or (resource and url.path != "/mcp")
    ):
        raise ValueError("Invalid canonical HTTPS DNS endpoint")
    return url


class RemoteOriginGuard:
    """Verify actual private transport and canonical Host, not forwarded claims.

    A local proxy must preserve the public Host and verify the loopback TLS cert.
    This guard is not a substitute for bearer verification or a host firewall.
    """

    def __init__(self, app, resource):
        self.app = app
        self.host = _dns_https(resource, resource=True).netloc.encode("ascii")
        self.origin = b"https://" + self.host

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            return
        headers = scope.get("headers", ())
        hosts = [v for k, v in headers if k.lower() == b"host"]
        origins = [v for k, v in headers if k.lower() == b"origin"]
        auth = [v for k, v in headers if k.lower() == b"authorization"]
        peer = scope.get("client")
        path = scope.get("path", "")
        status = None
        if (
            scope.get("scheme") != "https"
            or not peer
            or peer[0] != "127.0.0.1"
            or hosts != [self.host]
            or origins not in ([], [self.origin])
            or len(auth) > 1
        ):
            status = 400
        elif not (
            path == "/mcp"
            or path
            in (
                "/.well-known/oauth-protected-resource",
                "/.well-known/oauth-protected-resource/mcp",
            )
            or re.fullmatch(r"/mcp/receipts/ev1_[0-9a-f]{64}", path)
        ):
            status = 404
        if status is not None:
            await JSONResponse(
                {"status": "unavailable"},
                status_code=status,
                headers={"Cache-Control": "no-store, private"},
            )(scope, receive, send)
            return
        await self.app(scope, receive, send)


def server_config(app, settings):
    from uvicorn import Config

    managed = settings.managed
    config = Config(
        app,
        host="127.0.0.1",
        port=settings.listen_port,
        ssl_certfile=str(managed.server_certificate),
        ssl_keyfile=str(managed.server_private_key),
        ssl_version=ssl.PROTOCOL_TLS_SERVER,
        log_level="warning",
        access_log=False,
        proxy_headers=False,
        server_header=False,
    )
    config.load()
    config.ssl.minimum_version = ssl.TLSVersion.TLSv1_2
    return config
