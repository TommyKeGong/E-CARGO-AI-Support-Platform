"""Loopback-only official MCP SDK OAuth acceptance test. Not an IdP or deployment."""

import argparse
import asyncio
import json
import logging
import secrets
import socket
import threading
import time
import traceback
from contextlib import asynccontextmanager, contextmanager
from importlib.metadata import version
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

import httpx2
import jwt
import uvicorn
from app.evidence.local_preview import sample_releases
from app.evidence.protected import (
    READ_SCOPE,
    ResourcePolicy,
    VerifiedAccessTokens,
    protected_app,
)
from app.evidence.service import EvidenceService, MemoryRepository, Release
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp import Client
from mcp.client.oauth import (
    AuthorizationFailedError,
    AuthorizationRequiredError,
    InMemoryOAuthStore,
    OAuthApp,
    RegisteredClient,
    ServerSettings,
    authorize_in_browser,
    issuer_hash,
)
from mcp.client.streamable_http import streamable_http_client
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizeError,
    RefreshToken,
    TokenError,
    construct_redirect_uri,
)
from mcp.server.auth.routes import create_auth_routes
from mcp.server.auth.settings import ClientRegistrationOptions, RevocationOptions
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyHttpUrl, AnyUrl
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse, RedirectResponse
from starlette.routing import Route

CLIENT = "fixture-pre-registered"
SUBJECT = "fixture-approved-reader"
PRINCIPAL = "fixture-reader"
HEADERS = {
    "accept": "application/json, text/event-stream",
    "content-type": "application/json",
}
BODY = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}


@contextmanager
def bound_socket():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        yield sock, f"http://127.0.0.1:{sock.getsockname()[1]}"


@contextmanager
def serving(app, sock):
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            log_level="error",
            access_log=False,
            proxy_headers=False,
            log_config=None,
        )
    )
    thread = threading.Thread(
        target=server.run, kwargs={"sockets": [sock]}, daemon=True
    )
    thread.start()
    try:
        for _ in range(200):
            if server.started:
                break
            time.sleep(0.025)
        assert server.started, "loopback server startup failed"
        yield
    finally:
        server.should_exit = True
        thread.join(10)
        assert not thread.is_alive(), "loopback server did not stop"


class Issuer:
    """SDK authorization/token/revocation handlers own protocol checks.

    Only fixture identity, explicit consent, in-memory grants, and library-signed JWT
    issuance are provided here. No passwords, real accounts, DCR, or persistence.
    """

    def __init__(self, issuer, resource, callback):
        self.issuer, self.resource, self.callback = issuer, resource, callback
        self.signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.client = OAuthClientInformationFull(
            client_id=CLIENT,
            redirect_uris=[AnyUrl(callback)],
            token_endpoint_auth_method="none",
            grant_types=["authorization_code", "refresh_token"],
            response_types=["code"],
            scope=READ_SCOPE,
        )
        self.pending = {}
        self.codes = {}
        self.access = {}
        self.refresh = {}
        self.families = {}
        self.active = set()
        self.secret_values = []
        self.approved = self.denied = self.exchanges = self.renewals = (
            self.revocations
        ) = 0

    async def get_client(self, client_id):
        return self.client if client_id == CLIENT else None

    async def register_client(self, client_info):
        raise NotImplementedError

    async def authorize(self, client, params):
        if params.resource != self.resource:
            raise AuthorizeError("invalid_target")
        # SDK has already checked the pre-registered URI and scope.
        assert str(params.redirect_uri) == self.callback and params.scopes == [
            READ_SCOPE
        ]
        ticket = secrets.token_urlsafe(32)
        self.secret_values.append(ticket)
        self.pending[ticket] = (params, time.time() + 60)
        return self.issuer + "consent/" + ticket

    async def consent(self, request):
        ticket = request.path_params["ticket"]
        item = self.pending.get(ticket)
        if not item or item[1] < time.time():
            return PlainTextResponse("Not available", status_code=400)
        if request.method == "GET":
            # A GET never grants permission. Fixture user-agent must explicitly POST.
            return PlainTextResponse(
                "Fixture consent required: approve or deny",
                headers={"Cache-Control": "no-store"},
            )
        self.pending.pop(ticket)
        params, _ = item
        form = await request.form()
        if form.get("decision") != "approve":
            self.denied += 1
            uri = construct_redirect_uri(
                self.callback, state=params.state, error="access_denied"
            )
        else:
            self.approved += 1
            code = secrets.token_urlsafe(32)
            self.secret_values.append(code)
            self.codes[code] = AuthorizationCode(
                code=code,
                scopes=params.scopes,
                expires_at=time.time() + 60,
                client_id=CLIENT,
                code_challenge=params.code_challenge,
                redirect_uri=params.redirect_uri,
                redirect_uri_provided_explicitly=True,
                resource=self.resource,
                subject=SUBJECT,
            )
            uri = construct_redirect_uri(
                self.callback, code=code, state=params.state, iss=self.issuer
            )
        return RedirectResponse(
            uri, status_code=303, headers={"Cache-Control": "no-store"}
        )

    async def load_authorization_code(self, client, authorization_code):
        return self.codes.get(authorization_code)

    async def exchange_authorization_code(self, client, authorization_code):
        if self.codes.pop(authorization_code.code, None) is None:
            raise TokenError("invalid_grant")
        self.exchanges += 1
        return self.issue(authorization_code.scopes)

    async def load_refresh_token(self, client, refresh_token):
        return self.refresh.get(refresh_token)

    async def exchange_refresh_token(self, client, refresh_token, scopes):
        if refresh_token.token not in self.refresh:
            raise TokenError("invalid_grant")
        self.withdraw(refresh_token.token)
        self.renewals += 1
        return self.issue(scopes)

    async def load_access_token(self, token):
        return self.access.get(token)

    async def revoke_token(self, token):
        self.withdraw(token.token)
        self.revocations += 1

    def withdraw(self, token):
        access, refresh, jti = self.families.pop(token)
        for v in (access, refresh):
            self.families.pop(v, None)
        self.access.pop(access, None)
        self.refresh.pop(refresh, None)
        self.active.discard(jti)

    def issue(self, scopes):
        now = int(time.time())
        jti = secrets.token_urlsafe(24)
        access = jwt.encode(
            {
                "iss": self.issuer,
                "aud": self.resource,
                "sub": SUBJECT,
                "client_id": CLIENT,
                "jti": jti,
                "iat": now,
                "exp": now + 300,
                "scope": " ".join(scopes),
            },
            self.signer,
            algorithm="RS256",
            headers={"kid": "ephemeral", "typ": "at+jwt"},
        )
        refresh = secrets.token_urlsafe(32)
        self.secret_values.extend([jti, access, refresh])
        self.active.add(jti)
        self.access[access] = AccessToken(
            token=access,
            client_id=CLIENT,
            scopes=scopes,
            expires_at=now + 300,
            resource=self.resource,
            subject=SUBJECT,
        )
        self.refresh[refresh] = RefreshToken(
            token=refresh,
            client_id=CLIENT,
            scopes=scopes,
            resource=self.resource,
            expires_at=now + 600,
            subject=SUBJECT,
        )
        self.families[access] = self.families[refresh] = (access, refresh, jti)
        return OAuthToken(
            access_token=access,
            refresh_token=refresh,
            expires_in=300,
            scope=" ".join(scopes),
        )

    def app(self):
        routes = create_auth_routes(
            self,
            AnyHttpUrl(self.issuer),
            client_registration_options=ClientRegistrationOptions(
                enabled=False, valid_scopes=[READ_SCOPE]
            ),
            revocation_options=RevocationOptions(enabled=True),
        )
        return Starlette(
            routes=[
                *routes,
                Route("/consent/{ticket}", self.consent, methods=["GET", "POST"]),
            ]
        )


class CapturedLogs(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(self.format(record))


async def exercise(issuer, endpoint, source, receipt):
    trace = receipt["observed"]
    origin = issuer.issuer.rstrip("/")
    callback_origin = issuer.callback.rsplit("/", 2)[0]
    permitted_origins = {origin, endpoint.removesuffix("/mcp"), callback_origin}
    events = []

    # The SDK sends discovery and OAuth requests through this client. Capture only
    # path/status and comparison booleans; never request URL queries, body or headers.
    async def outbound(request):
        addr = urlsplit(str(request.url))
        assert f"{addr.scheme}://{addr.netloc}" in permitted_origins
        if addr.path == "/token":
            data = parse_qs((await request.aread()).decode())
            assert data.get("resource") == [endpoint], (
                "token request resource indicator differs"
            )
            events.append(("token", data["grant_type"][0]))
            if data["grant_type"] == ["authorization_code"]:
                assert data["redirect_uri"] == [issuer.callback]
                assert len(data["code_verifier"][0]) >= 43
                issuer.secret_values.append(data["code_verifier"][0])

    async def inbound(response):
        path = urlsplit(str(response.request.url)).path
        if path.startswith("/.well-known/"):
            events.append((path, response.status_code))
        elif path == "/revoke":
            events.append(("revocation", response.status_code))

    def http_factory():
        return httpx2.AsyncClient(
            trust_env=False,
            timeout=10,
            follow_redirects=False,
            event_hooks={"request": [outbound], "response": [inbound]},
        )

    @asynccontextmanager
    async def mcp_client(auth):
        async with (
            httpx2.AsyncClient(
                auth=auth,
                trust_env=False,
                timeout=12,
                follow_redirects=False,
                event_hooks={"request": [outbound], "response": [inbound]},
            ) as transport_http,
            Client(
                streamable_http_client(endpoint, http_client=transport_http),
                read_timeout_seconds=12,
            ) as client,
        ):
            yield client

    async with http_factory() as http:
        anonymous = await http.post(endpoint, headers=HEADERS, json=BODY)
        assert anonymous.status_code == 401
        assert (
            endpoint.removesuffix("/mcp") + "/.well-known/oauth-protected-resource/mcp"
            in anonymous.headers["www-authenticate"]
        )
        trace["anonymous_401_discovery_challenge"] = True
        assert (await http.post(origin + "/register", json={})).status_code == 404
        trace["dynamic_registration_disabled"] = True

        # Official SDK browser callback listener, with the synthetic local user-agent
        # driven explicitly by test case selection. Real browser/account not exercised.
        async def user_agent(start_url, decision):
            assert start_url.startswith(callback_origin + "/")
            start = await http.get(start_url)
            assert start.status_code == 302
            auth_url = start.headers["location"]
            assert auth_url.startswith(origin + "/authorize?")
            params = parse_qs(urlsplit(auth_url).query)
            assert params["code_challenge_method"] == ["S256"]
            assert len(params["code_challenge"][0]) == 43
            assert params["redirect_uri"] == [issuer.callback]
            assert params["resource"] == [endpoint]
            assert params["client_id"] == [CLIENT]
            issuer.secret_values.extend(
                [params["state"][0], params["code_challenge"][0]]
            )
            if decision == "approved":
                # Ordinary incorrectly configured registered redirect URI.
                changed = {k: v[0] for k, v in params.items()}
                changed["redirect_uri"] = issuer.callback + "-other"
                wrong_callback = await http.get(
                    origin + "/authorize?" + urlencode(changed)
                )
                assert (
                    wrong_callback.status_code == 400
                    and "location" not in wrong_callback.headers
                )
                trace["unregistered_redirect_uri_rejected"] = 400
            auth_reply = await http.get(auth_url)
            assert auth_reply.status_code == 302
            consent_url = auth_reply.headers["location"]
            assert consent_url.startswith(origin + "/consent/")
            assert (await http.get(consent_url)).status_code == 200
            if decision == "missing":
                return  # No POST; SDK callback deadline must expire.
            consent = await http.post(
                consent_url,
                data={"decision": "deny" if decision == "denied" else "approve"},
            )
            assert consent.status_code == 303
            target = consent.headers["location"]
            assert target.startswith(issuer.callback + "?")
            if decision == "callback_mismatch":
                # Ordinary local route misconfiguration: same origin, different callback path.
                addr = urlsplit(target)
                target = urlunsplit(addr._replace(path=addr.path + "-other"))
            assert (await http.get(target)).status_code == 200

        def configured(decision):
            async def handle(auth, challenge):
                await authorize_in_browser(
                    auth,
                    challenge,
                    timeout=0.8 if decision == "missing" else 8,
                    open_url=lambda start_url: user_agent(start_url, decision),
                )

            return OAuthApp(
                "Fixture-only client",
                store=InMemoryOAuthStore(),
                server_settings={
                    endpoint: ServerSettings(
                        client=RegisteredClient(issuer=issuer.issuer, client_id=CLIENT),
                        redirect_uri=issuer.callback.replace(
                            issuer_hash(issuer.issuer), "{issuer_hash}"
                        ),
                    )
                },
                authorization_handler=handle,
                http_client_factory=http_factory,
            ).auth(endpoint, user_id="fixture-user")

        # Missing approval, explicit denial and mismatched callback never exchange a code.
        for decision, reason in (
            ("missing", "expired"),
            ("denied", "access_denied"),
            ("callback_mismatch", "redirect_uri_mismatch"),
        ):
            auth = configured(decision)
            try:
                async with mcp_client(auth):
                    raise AssertionError("unapproved flow opened an MCP client")
            except AuthorizationFailedError as err:
                assert err.reason == reason, (
                    f"unexpected auth failure class: {err.reason}"
                )
            assert await auth.get_tokens() is None
            assert issuer.exchanges == 0
            trace[decision + "_blocked"] = reason

        auth = configured("approved")
        discovery = await auth.discover()
        assert discovery.resource == endpoint
        assert discovery.authorization_server.issuer == issuer.issuer
        assert "S256" in discovery.authorization_server.code_challenge_methods_supported
        assert discovery.authorization_server.registration_endpoint is None
        assert discovery.authorization_server.revocation_endpoint == origin + "/revoke"
        trace["sdk_discovery_exact_resource_issuer_and_pkce"] = True

        async def sdk_read():
            async with mcp_client(auth) as client:
                tools = (await client.list_tools()).tools
                assert {t.name for t in tools} == {"search", "fetch"}
                result = await client.call_tool("search", {"query": "amber"})
                assert not result.is_error
                hits = result.structured_content["results"]
                assert len(hits) == 1 and hits[0]["id"] == source[0].evidence.id
                fetched = await client.call_tool("fetch", {"id": hits[0]["id"]})
                assert not fetched.is_error
                assert fetched.structured_content["text"] == source[0].evidence.text
                hidden = await client.call_tool("fetch", {"id": source[1].evidence.id})
                assert hidden.is_error

        await sdk_read()
        assert issuer.exchanges == 1
        trace["official_sdk_search_fetch_and_acl"] = True
        tokens = await auth.get_tokens()
        assert tokens is not None and tokens.refresh_token
        # Decode through PyJWT's normal signature/issuer/audience validation.
        claims = jwt.decode(
            tokens.access_token,
            issuer.signer.public_key(),
            algorithms=["RS256"],
            audience=endpoint,
            issuer=issuer.issuer,
            options={"strict_aud": True},
        )
        assert claims["aud"] == endpoint and claims["client_id"] == CLIENT
        trace["signed_canonical_audience"] = True
        refreshed = await auth.refresh()
        assert (
            refreshed.access_token != tokens.access_token
            and refreshed.refresh_token != tokens.refresh_token
        )
        assert issuer.renewals == 1
        await sdk_read()
        trace["sdk_refresh_and_read"] = True

        old = await http.post(
            endpoint,
            headers={**HEADERS, "Authorization": "Bearer " + tokens.access_token},
            json=BODY,
        )
        assert old.status_code == 401
        trace["previous_access_withdrawn_after_rotation"] = 401
        assert await auth.delete_tokens(revoke=True)
        assert await auth.get_tokens() is None and issuer.revocations == 1
        denied = await http.post(
            endpoint,
            headers={**HEADERS, "Authorization": "Bearer " + refreshed.access_token},
            json=BODY,
        )
        assert denied.status_code == 401
        trace["sdk_revocation_next_bearer_denied"] = 401
        try:
            await auth.get_access_token()
            raise AssertionError("revoked session provided a token")
        except AuthorizationRequiredError:
            trace["reauthorization_required_after_revocation"] = True
        # Standard refresh grant using the withdrawn fixture refresh token, no account.
        old_refresh = await http.post(
            origin + "/token",
            data={
                "grant_type": "refresh_token",
                "client_id": CLIENT,
                "refresh_token": refreshed.refresh_token,
                "resource": endpoint,
            },
        )
        assert (
            old_refresh.status_code == 400
            and old_refresh.json()["error"] == "invalid_grant"
        )
        trace["withdrawn_refresh_denied"] = 400

    assert ("/.well-known/oauth-protected-resource/mcp", 200) in events
    assert ("/.well-known/oauth-authorization-server", 200) in events
    assert ("token", "authorization_code") in events
    assert ("token", "refresh_token") in events
    assert ("revocation", 200) in events
    trace["sdk_protocol_requests_observed"] = True
    trace["approval_count"] = issuer.approved
    trace["denial_count"] = issuer.denied
    trace["authorization_code_exchanges"] = issuer.exchanges
    trace["refresh_exchanges"] = issuer.renewals
    trace["revocations"] = issuer.revocations


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--approve-synthetic-fixture",
        action="store_true",
        required=True,
        help="Permit only the explicitly synthetic local consent test.",
    )
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    receipt = {
        "scope": "official SDK loopback HTTP; synthetic fixture only; no real account",
        "versions": {
            p: version(p)
            for p in ("mcp", "httpx2", "PyJWT", "cryptography", "starlette", "uvicorn")
        },
        "observed": {},
        "external_hosts": 0,
        "model_calls": 0,
    }
    capture = CapturedLogs()
    logger = logging.getLogger()
    old_handlers, old_level = logger.handlers[:], logger.level
    # Do not output HTTP request details or diagnostic exceptions containing URLs.
    logger.handlers = [capture]
    logger.setLevel(logging.WARNING)
    try:
        with (
            bound_socket() as (as_sock, as_origin),
            bound_socket() as (rs_sock, rs_origin),
        ):
            issuer_url = as_origin + "/"
            endpoint = rs_origin + "/mcp"
            with bound_socket() as (_, cb_origin):
                callback = cb_origin + "/" + issuer_hash(issuer_url) + "/callback"
            issuer = Issuer(issuer_url, endpoint, callback)
            policy = ResourcePolicy(
                issuer_url,
                endpoint,
                {"ephemeral": issuer.signer.public_key()},
                frozenset({CLIENT}),
            )
            verifier = VerifiedAccessTokens(
                policy,
                lambda i, s: PRINCIPAL if (i, s) == (issuer_url, SUBJECT) else None,
                lambda s, c, j: (s, c) == (SUBJECT, CLIENT) and j in issuer.active,
            )
            source = sample_releases(rs_sock.getsockname()[1])
            repo = MemoryRepository(
                (
                    Release(source[0].evidence, frozenset({PRINCIPAL}), True),
                    Release(source[1].evidence, frozenset({"other-reader"}), True),
                )
            )
            with (
                serving(issuer.app(), as_sock),
                serving(protected_app(EvidenceService(repo), verifier), rs_sock),
            ):
                asyncio.run(exercise(issuer, endpoint, source, receipt))
            assert not any(
                v in line for v in issuer.secret_values for line in capture.lines
            )
            receipt["observed"]["no_fixture_credentials_in_captured_logs"] = True
    finally:
        logger.handlers, logger.level = old_handlers, old_level
    receipt["observed"]["both_servers_stopped"] = True
    args.out.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print("OAuth fixture assertions passed; sanitized receipt written.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 - sanitize every CLI failure
        # No exception payload, headers, request URLs, credentials, or locals in output.
        location = traceback.extract_tb(error.__traceback__)[-1]
        raise SystemExit(
            f"OAuth fixture failed: {type(error).__name__} at line {location.lineno}"
        ) from None
