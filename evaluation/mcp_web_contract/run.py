"""Test-only RFC 9207 + protected MCP integration on real local TLS listeners.

The registered clients, identities, issuer, consent, and texts are entirely fictional.
This MUST NOT be installed as an identity provider or exposed to another machine.
"""
from __future__ import annotations

import argparse
import asyncio
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timedelta, timezone
from importlib.metadata import version
import ipaddress
import importlib.util
import json
import logging
from pathlib import Path
import secrets
import ssl
import tempfile
import threading
import time
import traceback
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

import httpx2
import jwt
import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from mcp import Client
from mcp.client.oauth import (
    AuthorizationFailedError, InMemoryOAuthStore, OAuthApp, RegisteredClient,
    ServerSettings, authorize_in_browser,
)
from mcp.client.streamable_http import streamable_http_client
from mcp.server.auth.provider import (
    AccessToken, AuthorizationCode, AuthorizeError, RefreshToken, TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyUrl
from starlette.responses import JSONResponse, PlainTextResponse, RedirectResponse
from starlette.routing import Route

# Reuse reviewed fixture infrastructure; never import a production configuration.
from app.evidence.local_preview import sample_releases
from app.evidence.protected import (
    READ_SCOPE, ResourcePolicy, VerifiedAccessTokens, protected_app,
)
from app.evidence.service import EvidenceService, MemoryRepository, Release

# The predecessor runner performs only CLI work under __main__.
_spec = importlib.util.spec_from_file_location("fixture_predecessor", Path(__file__).resolve().parents[1] / "mcp_oauth_flow/run.py")
_old = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_old)
Issuer, CapturedLogs, bound_socket = _old.Issuer, _old.CapturedLogs, _old.bound_socket

CLIENTS = {"fixture-A": "invented-reader-A", "fixture-B": "invented-reader-B"}
READERS = {subject: "principal-" + client for client, subject in CLIENTS.items()}
HEADERS = {"accept": "application/json, text/event-stream", "content-type": "application/json"}
BODY = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
MODES = (("legacy", "2025-11-25", "initialize"), ("auto", "2026-07-28", "discover"))


class FixedCallbackFixture(Issuer):
    """Adapt only the synthetic consent/issuance fixture to two registrations."""

    def __init__(self, issuer, resource, callback):
        super().__init__(issuer, resource, callback)
        self.clients = {
            c: OAuthClientInformationFull(
                client_id=c, redirect_uris=[AnyUrl(callback)], token_endpoint_auth_method="none",
                grant_types=["authorization_code", "refresh_token"],
                response_types=["code"], scope=READ_SCOPE,
            )
            for c in CLIENTS
        }

    async def get_client(self, client_id):
        return self.clients.get(client_id)

    async def authorize(self, client, params):
        if params.resource != self.resource:
            raise AuthorizeError("invalid_target")
        assert str(params.redirect_uri) == self.callback and params.scopes == [READ_SCOPE]
        ticket = secrets.token_urlsafe(32)
        self.secret_values.append(ticket)
        self.pending[ticket] = (client.client_id, params, time.time() + 60)
        return self.issuer + "consent/" + ticket

    async def consent(self, request):
        ticket = request.path_params["ticket"]
        item = self.pending.get(ticket)
        if not item or item[2] < time.time():
            return PlainTextResponse("Not available", status_code=400)
        if request.method == "GET":
            return PlainTextResponse("Fictional consent only", headers={"Cache-Control": "no-store"})
        self.pending.pop(ticket)
        client, params, _ = item
        form = await request.form()
        if form.get("decision") != "approve":
            self.denied += 1
            location = construct_redirect_uri(
                self.callback, state=params.state, error="access_denied", iss=self.issuer
            )
        else:
            self.approved += 1
            code = secrets.token_urlsafe(32)
            self.secret_values.append(code)
            self.codes[code] = AuthorizationCode(
                code=code, scopes=params.scopes, expires_at=time.time() + 60,
                client_id=client, code_challenge=params.code_challenge,
                redirect_uri=params.redirect_uri, redirect_uri_provided_explicitly=True,
                resource=self.resource, subject=CLIENTS[client],
            )
            location = construct_redirect_uri(self.callback, code=code, state=params.state, iss=self.issuer)
        return RedirectResponse(location, status_code=303, headers={"Cache-Control": "no-store"})

    async def exchange_authorization_code(self, client, authorization_code):
        if self.codes.pop(authorization_code.code, None) is None:
            raise TokenError("invalid_grant")
        self.exchanges += 1
        return self.issue_for(client.client_id, authorization_code.scopes)

    async def exchange_refresh_token(self, client, refresh_token, scopes):
        if refresh_token.token not in self.refresh:
            raise TokenError("invalid_grant")
        self.withdraw(refresh_token.token)
        self.renewals += 1
        return self.issue_for(client.client_id, scopes)

    def issue_for(self, client, scopes):
        now = int(time.time())
        subject, jti = CLIENTS[client], secrets.token_urlsafe(24)
        access = jwt.encode(
            {"iss": self.issuer, "aud": self.resource, "sub": subject, "client_id": client,
             "jti": jti, "iat": now, "exp": now + 300, "scope": " ".join(scopes)},
            self.signer, algorithm="RS256", headers={"kid": "ephemeral", "typ": "at+jwt"},
        )
        refresh = secrets.token_urlsafe(32)
        self.secret_values.extend([jti, access, refresh])
        self.active.add(jti)
        self.access[access] = AccessToken(
            token=access, client_id=client, scopes=scopes, expires_at=now + 300,
            resource=self.resource, subject=subject,
        )
        self.refresh[refresh] = RefreshToken(
            token=refresh, client_id=client, scopes=scopes, resource=self.resource,
            expires_at=now + 600, subject=subject,
        )
        self.families[access] = self.families[refresh] = (access, refresh, jti)
        return OAuthToken(access_token=access, refresh_token=refresh, expires_in=300, scope=" ".join(scopes))

    def app(self):
        app = super().app()

        async def metadata(_request):
            # Explicit test metadata. Only pre-registration supported, no DCR or CIMD.
            return JSONResponse({
                "issuer": self.issuer,
                "authorization_endpoint": self.issuer + "authorize",
                "token_endpoint": self.issuer + "token",
                "revocation_endpoint": self.issuer + "revoke",
                "authorization_response_iss_parameter_supported": True,
                "code_challenge_methods_supported": ["S256"],
                "grant_types_supported": ["authorization_code", "refresh_token"],
                "response_types_supported": ["code"],
                "scopes_supported": [READ_SCOPE],
                "token_endpoint_auth_methods_supported": ["none"],
            })

        app.router.routes.insert(0, Route("/.well-known/oauth-authorization-server", metadata))
        return app


def temporary_tls(directory):
    now = datetime.now(timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Fictional local test CA")])
    ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name)
          .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(hours=1))
          .add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True)
          .sign(ca_key, hashes.SHA256()))
    leaf_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    leaf_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    leaf = (x509.CertificateBuilder().subject_name(leaf_name).issuer_name(ca_name)
            .public_key(leaf_key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(hours=1))
            .add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),critical=False)
            .sign(ca_key,hashes.SHA256()))
    cert = directory/"leaf.pem"
    key = directory/"leaf-key.pem"
    ca_path = directory/"ca.pem"
    cert.write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
    key.write_bytes(leaf_key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    ca_path.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    return cert, key, ssl.create_default_context(cafile=str(ca_path))


@contextmanager
def serve_tls(app, sock, cert, key):
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False, proxy_headers=False,
                                          log_config=None, ssl_certfile=str(cert), ssl_keyfile=str(key)))
    worker = threading.Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
    worker.start()
    try:
        for _ in range(200):
            if server.started:
                break
            time.sleep(0.025)
        assert server.started
        yield
    finally:
        server.should_exit = True
        worker.join(10)
        assert not worker.is_alive()


async def exercise(issuer, source, tls):
    endpoint = issuer.resource
    allowed = {issuer.issuer.rstrip("/"), endpoint.removesuffix("/mcp"), issuer.callback.rsplit("/",1)[0]}
    exchange_log, response_log = [], []
    checks = {}
    async def outbound(request):
        addr = urlsplit(str(request.url))
        assert f"{addr.scheme}://{addr.netloc}" in allowed
        if addr.path == "/token":
            data = parse_qs((await request.aread()).decode())
            assert data["resource"] == [endpoint]
            if data["grant_type"] == ["authorization_code"]:
                assert data["redirect_uri"] == [issuer.callback]
                assert len(data["code_verifier"][0]) >= 43
                issuer.secret_values.append(data["code_verifier"][0])
            exchange_log.append(data["grant_type"][0])
    async def inbound(response):
        addr = urlsplit(str(response.request.url))
        if addr.path.startswith("/.well-known/"):
            response_log.append((addr.path,response.status_code))

    def http_factory(**kwargs):
        return httpx2.AsyncClient(verify=tls,trust_env=False,timeout=12,follow_redirects=False,
                                  event_hooks={"request":[outbound],"response":[inbound]},**kwargs)

    @asynccontextmanager
    async def mcp_session(auth, mode):
        async with (http_factory(auth=auth) as http,
                    Client(streamable_http_client(endpoint,http_client=http),mode=mode,
                           read_timeout_seconds=12, cache=None) as client):
            yield client

    async with httpx2.AsyncClient(trust_env=False, timeout=3, follow_redirects=False) as untrusted:
        try:
            await untrusted.get(endpoint.removesuffix("/mcp")+"/.well-known/oauth-protected-resource/mcp")
            raise AssertionError("Unexpected implicit trust of private test CA")
        except httpx2.ConnectError:
            checks["private_ca_requires_explicit_trust"] = True

    async with http_factory() as raw:
        result = await raw.post(endpoint,headers=HEADERS,json=BODY)
        assert result.status_code == 401 and "location" not in result.headers
        assert endpoint.removesuffix("/mcp")+"/.well-known/oauth-protected-resource/mcp" in result.headers["www-authenticate"]
        meta = await raw.get(endpoint.removesuffix("/mcp")+"/.well-known/oauth-protected-resource/mcp")
        assert meta.json()["resource"] == endpoint and meta.json()["authorization_servers"] == [issuer.issuer]
        assert meta.json()["scopes_supported"] == [READ_SCOPE] and meta.status_code == 200
        checks["resource_challenge_and_scope"] = [401,200]
        assert (await raw.post(issuer.issuer+"register",json={})).status_code == 404

        def auth_for(client_id, decision):
            async def user_agent(start):
                assert start.startswith(issuer.callback.rsplit("/",1)[0]+"/")
                first = await raw.get(start)
                auth_url = first.headers["location"]
                assert first.status_code == 302 and auth_url.startswith(issuer.issuer+"authorize?")
                params = parse_qs(urlsplit(auth_url).query)
                assert params["client_id"] == [client_id] and params["redirect_uri"] == [issuer.callback]
                assert params["resource"] == [endpoint] and params["code_challenge_method"] == ["S256"]
                assert len(params["code_challenge"][0]) == 43
                issuer.secret_values.extend([params["state"][0],params["code_challenge"][0]])
                if decision == "approved":
                    wrong = {k:v[0] for k,v in params.items()}
                    wrong["redirect_uri"] = issuer.callback+"-not-registered"
                    bad = await raw.get(issuer.issuer+"authorize?"+urlencode(wrong))
                    assert bad.status_code == 400 and "location" not in bad.headers
                    checks["different_unregistered_callback_rejected"] = 400
                auth_response = await raw.get(auth_url)
                assert auth_response.status_code == 302
                consent_url = auth_response.headers["location"]
                assert consent_url.startswith(issuer.issuer+"consent/")
                assert (await raw.get(consent_url)).status_code == 200
                consent = await raw.post(consent_url,data={"decision":"deny" if decision.startswith("denied") else "approve"})
                target = consent.headers["location"]
                assert consent.status_code == 303 and target.startswith(issuer.callback+"?")
                parts = urlsplit(target)
                query = {k:v[0] for k,v in parse_qs(parts.query).items()}
                assert query["iss"] == issuer.issuer
                assert ("error" in query) == decision.startswith("denied")
                # Test a fictional misconfigured issuer response; no real endpoint contacted.
                if decision.endswith("missing_iss"):
                    query.pop("iss")
                elif decision.endswith("wrong_iss"):
                    query["iss"] = issuer.issuer.rstrip("/")+"/fictional-mismatch/"
                await raw.get(urlunsplit(parts._replace(query=urlencode(query))))

            async def handle(auth, challenge):
                await authorize_in_browser(auth,challenge,timeout=8,open_url=user_agent)
            return OAuthApp("Fictional fixed callback test",store=InMemoryOAuthStore(),
                server_settings={endpoint:ServerSettings(
                    client=RegisteredClient(issuer=issuer.issuer,client_id=client_id),
                    redirect_uri=issuer.callback,allow_fixed_redirect_uri=True,
                )},authorization_handler=handle,http_client_factory=http_factory,
            ).auth(endpoint,user_id=CLIENTS[client_id])

        for case, reason in (
            ("denied","access_denied"), ("denied_missing_iss","iss_missing"),
            ("denied_wrong_iss","iss_mismatch"), ("approved_missing_iss","iss_missing"),
            ("approved_wrong_iss","iss_mismatch"),
        ):
            a = auth_for("fixture-A",case)
            try:
                async with mcp_session(a,"legacy"):
                    raise AssertionError("Unexpected connection after invalid callback")
            except AuthorizationFailedError as err:
                assert err.reason == reason
            assert await a.get_tokens() is None and issuer.exchanges == 0
            checks[case] = reason

        a,b = (auth_for(c,"approved") for c in CLIENTS)
        for auth in (a,b):
            discovery = await auth.discover()
            assert discovery.resource == endpoint and discovery.authorization_server.issuer == issuer.issuer
            assert discovery.authorization_server.authorization_response_iss_parameter_supported
            assert tuple(discovery.authorization_server.code_challenge_methods_supported) == ("S256",)

        rows=[]
        async def read(auth,own,other,mode,protocol,handshake):
            async with mcp_session(auth,mode) as client:
                assert client.protocol_version == protocol
                assert ("initialize" if client.session.initialize_result else "discover") == handshake
                tools = (await client.list_tools()).tools
                assert {t.name for t in tools} == {"search","fetch"}
                for t in tools:
                    d=t.model_dump(mode="json",by_alias=True,exclude_none=True)
                    assert d["_meta"]["securitySchemes"] == [{"type":"oauth2","scopes":[READ_SCOPE]}]
                    assert d["annotations"]["readOnlyHint"] is True and d["annotations"]["destructiveHint"] is False
                phrase = "amber" if own == 0 else "green"
                own_e,other_e = source[own].evidence,source[other].evidence
                hit = await client.call_tool("search",{"query":phrase})
                assert not hit.is_error
                assert hit.structured_content["results"] == [own_e.listing()]
                fetched = await client.call_tool("fetch",{"id":hit.structured_content["results"][0]["id"]})
                assert not fetched.is_error and fetched.structured_content == own_e.document()
                assert len(fetched.content)==1 and json.loads(fetched.content[0].text)==own_e.document()
                hidden = await client.call_tool("fetch",{"id":other_e.id})
                unknown = await client.call_tool("fetch",{"id":"ev1_"+"0"*64})
                assert hidden.is_error and unknown.is_error
                assert hidden.content == unknown.content
                no_hit = await client.call_tool("search",{"query":"green" if own==0 else "amber"})
                assert not no_hit.is_error and no_hit.structured_content["results"]==[]
            rows.append({"protocol":protocol,"handshake":handshake,"reader":own,
                         "oauth_tool_descriptors":True,"search_fetch_exact":True,
                         "cross_reader_and_unknown_same_error":True,"tool_calls":5})

        for mode,protocol,handshake in MODES:
            await read(a,0,1,mode,protocol,handshake)
            await read(b,1,0,mode,protocol,handshake)
        assert issuer.exchanges == 2 and exchange_log == ["authorization_code","authorization_code"]
        checks["authorization_and_token_resource_and_callback_exact"] = True
        checks["S256_challenge_and_verifier_observed"] = True
        token_a = await a.get_tokens()
        token_b = await b.get_tokens()
        # Revocation through SDK (no account logout or real issuer).
        revoked = await a.delete_tokens(revoke=True)
        assert revoked is not False
        for name,tok,status in (("revoked_A",token_a,401),("unrelated_B",token_b,200)):
            result = await raw.post(endpoint,headers={**HEADERS,"Authorization":"Bearer "+tok.access_token},
                                    json=BODY)
            assert result.status_code == status
            if status == 200:
                assert {t["name"] for t in result.json()["result"]["tools"]} == {"search","fetch"}
            checks[name] = status
        async with http_factory() as fresh:
            denied = await fresh.post(endpoint,headers={**HEADERS,"Authorization":"Bearer "+token_a.access_token},json=BODY)
            assert denied.status_code == 401
        checks["fresh_http_client_revoked_A"] = 401
        await read(b,1,0,"auto","2026-07-28","discover")
        assert issuer.exchanges == 2
        checks["other_reader_new_session_after_revocation"] = True
        checks["token_revocation_count"] = issuer.revocations
        checks["metadata_request_count"] = len(response_log)
        assert ("/.well-known/oauth-authorization-server",200) in response_log
        return {"checks":checks,"sessions":rows,"tool_calls":sum(r["tool_calls"] for r in rows),
                "oauth_code_exchanges":issuer.exchanges,"external_network_requests":0,
                "model_calls":0,"real_accounts":0,"public_listeners":0}


def main(out):
    assert version("mcp") == "2.4.1"
    capture=CapturedLogs()
    logger=logging.getLogger()
    old_handlers,old_level=logger.handlers[:],logger.level
    logger.handlers=[capture]
    logger.setLevel(logging.WARNING)
    try:
        with tempfile.TemporaryDirectory(prefix="ecargo-oauth-fixture-") as workspace:
            cert,key,tls=temporary_tls(Path(workspace))
            with bound_socket() as (as_sock,as_origin),bound_socket() as (rs_sock,rs_origin):
                issuer_url=as_origin.replace("http:","https:")+"/"
                endpoint=rs_origin.replace("http:","https:")+"/mcp"
                with bound_socket() as (_,cb_origin):
                    callback=cb_origin+"/fictional_stable_callback"
                issuer=FixedCallbackFixture(issuer_url,endpoint,callback)
                policy=ResourcePolicy(issuer_url,endpoint,{"ephemeral":issuer.signer.public_key()},frozenset(CLIENTS))
                verifier=VerifiedAccessTokens(policy,
                    lambda i,s:READERS.get(s) if i==issuer_url else None,
                    lambda s,c,j:CLIENTS.get(c)==s and j in issuer.active)
                source=sample_releases(rs_sock.getsockname()[1])
                repo=MemoryRepository(tuple(Release(source[i].evidence,frozenset({READERS[s]}),True)
                                            for i,s in enumerate(CLIENTS.values())))
                with serve_tls(issuer.app(),as_sock,cert,key), serve_tls(
                    protected_app(EvidenceService(repo),verifier),rs_sock,cert,key):
                    receipt=asyncio.run(exercise(issuer,source,tls))
                assert not any(v in line for v in issuer.secret_values for line in capture.lines)
            receipt["no_fixture_credentials_in_captured_logs"]=True
            receipt["loopback_tls_listeners_stopped"]=True
        receipt["temporary_tls_removed"]=not Path(workspace).exists()
    finally:
        logger.handlers,logger.level=old_handlers,old_level
    receipt["sdk"]=version("mcp")
    receipt["scope"]="actual loopback TLS + official SDK fixed callback and JWT fixture; no commercial host"
    out.write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print("Fictional web contract verified; sanitized JSON saved.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--synthetic-only",action="store_true",required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    try:
        main(args.out)
    except Exception as err:
        locations=[(Path(frame.filename).name,frame.lineno) for frame in traceback.extract_tb(err.__traceback__)[-7:]]
        raise SystemExit(f"Fixture failed: {type(err).__name__} at {locations}") from None
