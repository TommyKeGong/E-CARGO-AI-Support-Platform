"""Bounded local mutual-TLS reverse proxy prototype; never a public deployment."""
from __future__ import annotations
import hmac
import re
import ssl
from urllib.parse import urlsplit

import httpx2
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse,Response
from starlette.routing import Route

MAX_BODY=32768
MAX_RESPONSE=1048576
MARKER=b"x-local-mcp-proxy"
FORWARD={"authorization","accept","content-type","mcp-protocol-version","mcp-session-id","mcp-method","mcp-name","last-event-id"}
RETURN={"content-type","www-authenticate","mcp-protocol-version","mcp-session-id","cache-control","allow","vary","referrer-policy","x-content-type-options","x-frame-options","cross-origin-resource-policy","content-security-policy"}
PRM="/.well-known/oauth-protected-resource/mcp"
MCP="/mcp"
RECEIPT=re.compile(r"^/mcp/receipts/ev1_[0-9a-f]{64}$")

def _authority(resource):
    u=urlsplit(resource)
    if u.scheme!="https" or u.hostname!="127.0.0.1" or not u.port or resource!=f"https://127.0.0.1:{u.port}/mcp":
        raise ValueError("Explicit loopback TLS resource required")
    return u.netloc, f"{u.scheme}://{u.netloc}",u.port

def allowed_path(path,method):
    if path==MCP:return method in {"GET","POST","DELETE"}
    return method=="GET" and (path in {PRM,"/healthz"} or RECEIPT.fullmatch(path) is not None)

def trusted_upstream(app,resource,marker,trace):
    authority,origin,port=_authority(resource)
    async def wrapped(scope,receive,send):
        if scope["type"]!="http":
            await app(scope,receive,send);return
        h=scope["headers"]
        markers=[v for k,v in h if k==MARKER]
        hosts=[v for k,v in h if k==b"host"]
        origins=[v for k,v in h if k==b"origin"]
        if not (
            len(markers)==1 and hmac.compare_digest(markers[0],marker)
            and scope["scheme"]=="https" and scope.get("client",(None,))[0]=="127.0.0.1"
            and hosts==[authority.encode()] and origins in ([],[origin.encode()])
            and not scope["query_string"] and allowed_path(scope["path"],scope["method"])
            and not any(k==b"forwarded" or k.startswith(b"x-forwarded-") for k,_ in h)
        ):
            await PlainTextResponse("Unavailable",status_code=403)(scope,receive,send);return
        trace["upstream_accepted"]+=1
        clean=dict(scope)
        # This is a fixed in-process operator setting, never a caller-derived origin.
        clean["scheme"]="https";clean["server"]=("127.0.0.1",port)
        clean["headers"]=[(k,v) for k,v in h if k!=MARKER]
        await app(clean,receive,send)
    return wrapped

def frontend(resource,backend_origin,upstream_context:ssl.SSLContext,marker,trace):
    authority,origin,_=_authority(resource)
    _authority(backend_origin+"/mcp")
    assert upstream_context.check_hostname and upstream_context.verify_mode==ssl.CERT_REQUIRED
    async def forward(request):
        h=request.scope["headers"]
        hosts=[v for k,v in h if k==b"host"]
        origins=[v for k,v in h if k==b"origin"]
        # Require fixed TLS authority/origin, no forwarding trust, and exact paths.
        # Never collapse repeated security-sensitive fields into an ambiguous value.
        duplicated=any(sum(k==name for k,_ in h)>1 for name in
                       (b"authorization",b"content-type",b"mcp-protocol-version",b"mcp-session-id"))
        if (
            duplicated or request.scope["scheme"]!="https" or not request.client
            or request.client.host!="127.0.0.1"
            or hosts!=[authority.encode()] or origins not in ([],[origin.encode()])
            or request.scope["query_string"] or not allowed_path(request.url.path,request.method)
        ):
            return PlainTextResponse("Unavailable",status_code=403)
        body=bytearray()
        async for part in request.stream():
            if len(body)+len(part)>MAX_BODY:return PlainTextResponse("Unavailable",status_code=413)
            body.extend(part)
        headers={k:v for k,v in request.headers.items() if k.lower() in FORWARD}
        headers["Host"]=authority
        if origins:headers["Origin"]=origin
        headers[MARKER.decode()]=marker.decode()
        # A pinned local mTLS peer; no caller-supplied upstream, redirect or trust env.
        transport=httpx2.AsyncHTTPTransport(verify=upstream_context,trust_env=False,retries=0)
        async with httpx2.AsyncClient(transport=transport,trust_env=False,follow_redirects=False,timeout=8) as client:
            try:
                async with client.stream(request.method,backend_origin+request.url.path,
                                         headers=headers,content=bytes(body)) as result:
                    if 300<=result.status_code<400:return PlainTextResponse("Unavailable",status_code=502)
                    # Only bounded JSON/HTML/metadata; no long-lived event forwarding.
                    data=bytearray()
                    async for part in result.aiter_bytes():
                        if len(data)+len(part)>MAX_RESPONSE:return PlainTextResponse("Unavailable",status_code=502)
                        data.extend(part)
                    trace["front_forwarded"]+=1
                    return Response(bytes(data),status_code=result.status_code,
                                    headers={k:v for k,v in result.headers.items() if k.lower() in RETURN})
            except httpx2.HTTPError:
                return PlainTextResponse("Service unavailable",status_code=503,headers={"Cache-Control":"no-store"})
    return Starlette(routes=[
        Route(MCP,forward,methods=["GET","POST","DELETE"]),
        Route(PRM,forward,methods=["GET"]),
        Route("/healthz",forward,methods=["GET"]),
        Route("/mcp/receipts/{item_id}",forward,methods=["GET"]),
    ])
