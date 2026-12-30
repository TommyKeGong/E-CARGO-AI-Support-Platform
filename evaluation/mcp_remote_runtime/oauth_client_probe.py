"""Official MCP OAuth client only; executed in the freshly installed wheel venv.

All network destinations are predeclared fixture loopback ports. No real
browser, account, source app, model or external host.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import ssl
from contextlib import asynccontextmanager
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

import anyio
import httpx2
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

RESOURCE = "https://mcp.example.invalid/mcp"
ISSUER = "https://issuer.example.invalid/academic"
CLIENT = "client-a"
SCOPE = "evidence:read"
HDR = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}
BODY = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
SOFTWARE = "1.0.0+git.c1ad0f9de026"


async def exercise(config):
    assert importlib.util.find_spec("app") is None
    assert version("mcp") == "2.4.1"
    callback = config["callback"]
    callback_origin = f"http://127.0.0.1:{urlsplit(callback).port}"
    assert callback == callback_origin + "/" + issuer_hash(ISSUER) + "/callback"
    assert len(config["items"]) == 3
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_verify_locations(cafile=config["client_ca"])
    assert ctx.check_hostname and ctx.verify_mode == ssl.CERT_REQUIRED
    actual_connect = anyio.connect_tcp
    mappings = {
        "mcp.example.invalid": config["resource_port"],
        "issuer.example.invalid": config["issuer_port"],
    }
    dials = {key: 0 for key in mappings}
    events = []
    completed_code_requests = []
    result = {
        "checks": {},
        "sdk_tool_calls": 0,
        "receipt_calls": 0,
        "actual_client_sdk": "2.4.1",
        "canonical_https_verified": True,
        "no_source_imports": True,
    }
    check = result["checks"]

    async def map_tcp(remote_host, remote_port, **kwargs):
        if remote_host in mappings and remote_port == 443:
            dials[remote_host] += 1
            return await actual_connect("127.0.0.1", mappings[remote_host], **kwargs)
        if remote_host == "127.0.0.1" and remote_port == urlsplit(callback).port:
            return await actual_connect(remote_host, remote_port, **kwargs)
        raise AssertionError("Non-fixture transport refused")

    async def outbound(request):
        u = urlsplit(str(request.url))
        assert (u.scheme, u.hostname) in {
            ("https", "mcp.example.invalid"),
            ("https", "issuer.example.invalid"),
            ("http", "127.0.0.1"),
        }
        if u.path == "/academic/token":
            data = parse_qs((await request.aread()).decode())
            events.append(("token", data.get("grant_type", [""])[0]))
            if (
                data.get("grant_type") == ["authorization_code"]
                and data.get("resource") == [RESOURCE]
                and data.get("code_verifier") != ["z" * 64]
            ):
                completed_code_requests.append({k: v[0] for k, v in data.items()})
        elif u.path == "/academic/revoke":
            events.append(("revoke-request", request.method))
        elif u.path.startswith("/.well-known/"):
            events.append((u.path, "request"))

    async def inbound(response):
        u = urlsplit(str(response.request.url))
        if u.path.startswith("/.well-known/") or u.path in (
            "/academic/token",
            "/academic/revoke",
        ):
            events.append((u.path, response.status_code))

    def http_factory(auth=None):
        return httpx2.AsyncClient(
            auth=auth,
            verify=ctx,
            trust_env=False,
            timeout=10,
            follow_redirects=False,
            event_hooks={"request": [outbound], "response": [inbound]},
        )

    @asynccontextmanager
    async def mcp_client(auth):
        async with (
            http_factory(auth) as transport,
            Client(
                streamable_http_client(RESOURCE, http_client=transport),
                mode="auto",
                cache=None,
                read_timeout_seconds=12,
            ) as client,
        ):
            assert client.server_info.version == SOFTWARE
            yield client

    with patch.object(anyio, "connect_tcp", map_tcp):
        async with http_factory() as http:
            for body in (
                BODY,
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "search", "arguments": {"query": "amber"}},
                },
            ):
                anonymous = await http.post(RESOURCE, headers=HDR, json=body)
                assert (
                    anonymous.status_code == 401
                    and RESOURCE.removesuffix("/mcp")
                    + "/.well-known/oauth-protected-resource/mcp"
                    in anonymous.headers["www-authenticate"]
                )
            check["anonymous_list_and_search_refused"] = True
            assert (await http.post(ISSUER + "/register", json={})).status_code == 404
            check["dynamic_registration_disabled"] = True

            async def user_agent(start_url, decision):
                assert start_url.startswith(callback_origin + "/")
                start = await http.get(start_url)
                assert start.status_code == 302
                auth_url = start.headers["location"]
                assert auth_url.startswith(ISSUER + "/authorize?")
                params = parse_qs(urlsplit(auth_url).query)
                assert params["code_challenge_method"] == ["S256"]
                assert len(params["code_challenge"][0]) == 43
                assert params["redirect_uri"] == [callback] and params["resource"] == [
                    RESOURCE
                ]
                assert params["client_id"] == [CLIENT] and params["scope"] == [SCOPE]
                if decision == "approved":
                    for key, value, label, error in (
                        (
                            "redirect_uri",
                            callback + "-other",
                            "unregistered_redirect_refused",
                            None,
                        ),
                        (
                            "resource",
                            "https://other.example.invalid/mcp",
                            "wrong_resource_authorization_refused",
                            "invalid_target",
                        ),
                        (
                            "scope",
                            "unrelated:read",
                            "wrong_scope_authorization_refused",
                            "invalid_scope",
                        ),
                    ):
                        modified = {k: v[0] for k, v in params.items()}
                        modified[key] = value
                        r = await http.get(ISSUER + "/authorize?" + urlencode(modified))
                        if error is None:
                            assert r.status_code == 400 and "location" not in r.headers
                        else:
                            assert r.status_code == 302
                            assert parse_qs(urlsplit(r.headers["location"]).query)[
                                "error"
                            ] == [error]
                        check[label] = True
                auth_reply = await http.get(auth_url)
                assert auth_reply.status_code == 302
                consent_url = auth_reply.headers["location"]
                assert consent_url.startswith(ISSUER + "/consent/")
                view = await http.get(consent_url)
                assert view.status_code == 200
                if decision == "missing":
                    return
                consent = await http.post(
                    consent_url,
                    data={"decision": "deny" if decision == "denied" else "approve"},
                )
                assert consent.status_code == 303
                target = consent.headers["location"]
                assert target.startswith(callback + "?")
                address = urlsplit(target)
                args = {k: v[0] for k, v in parse_qs(address.query).items()}
                if decision == "callback_mismatch":
                    target = urlunsplit(address._replace(path=address.path + "-other"))
                elif decision == "issuer_mismatch":
                    args["iss"] = "https://other.example.invalid/issuer"
                    target = urlunsplit(address._replace(query=urlencode(args)))
                elif decision == "approved":
                    # The SDK's real authorization code is not yet exchanged.
                    # The wrong resource and wrong verifier must both refuse it,
                    # leaving the correct SDK exchange able to complete.
                    for resource, label, error in (
                        (
                            "https://other.example.invalid/mcp",
                            "wrong_resource_token_refused",
                            "invalid_target",
                        ),
                        (RESOURCE, "wrong_pkce_verifier_refused", "invalid_grant"),
                    ):
                        wrong = await http.post(
                            ISSUER + "/token",
                            data={
                                "grant_type": "authorization_code",
                                "client_id": CLIENT,
                                "code": args["code"],
                                "redirect_uri": callback,
                                "code_verifier": "z" * 64,
                                "resource": resource,
                            },
                        )
                        assert (
                            wrong.status_code == 400 and wrong.json()["error"] == error
                        )
                        check[label] = True
                assert (await http.get(target)).status_code == 200

            def configured(decision):
                async def handle(auth, challenge):
                    await authorize_in_browser(
                        auth,
                        challenge,
                        timeout=0.8 if decision == "missing" else 9,
                        open_url=lambda start: user_agent(start, decision),
                    )

                return OAuthApp(
                    "Fictional official MCP client",
                    store=InMemoryOAuthStore(),
                    server_settings={
                        RESOURCE: ServerSettings(
                            client=RegisteredClient(issuer=ISSUER, client_id=CLIENT),
                            redirect_uri=callback.replace(
                                issuer_hash(ISSUER), "{issuer_hash}"
                            ),
                        )
                    },
                    authorization_handler=handle,
                    http_client_factory=http_factory,
                ).auth(RESOURCE, user_id="fictional-user")

            for decision, reason in (
                ("missing", "expired"),
                ("denied", "access_denied"),
                ("callback_mismatch", "redirect_uri_mismatch"),
                ("issuer_mismatch", "iss_mismatch"),
            ):
                auth = configured(decision)
                try:
                    async with mcp_client(auth):
                        raise AssertionError(
                            "Unapproved authorization gave a tool session"
                        )
                except AuthorizationFailedError as exc:
                    assert exc.reason == reason, (decision, exc.reason)
                assert await auth.get_tokens() is None
                check[decision + "_blocked"] = reason
            auth = configured("approved")
            discovery = await auth.discover()
            assert (
                discovery.resource == RESOURCE
                and discovery.authorization_server.issuer == ISSUER
            )
            assert (
                "S256"
                in discovery.authorization_server.code_challenge_methods_supported
            )
            assert discovery.authorization_server.registration_endpoint is None
            assert (
                discovery.authorization_server.revocation_endpoint == ISSUER + "/revoke"
            )
            assert discovery.authorization_server.authorization_response_iss_parameter_supported
            check["sdk_discovery_exact_canonical_issuer_and_resource"] = True

            async def sdk_read():
                async with mcp_client(auth) as client:
                    assert {t.name for t in (await client.list_tools()).tools} == {
                        "search",
                        "fetch",
                    }
                    r = await client.call_tool("search", {"query": "amber"})
                    result["sdk_tool_calls"] += 1
                    allowed = config["items"][:2]
                    assert not r.is_error and {
                        x["id"] for x in r.structured_content["results"]
                    } == {x["id"] for x in allowed}
                    tokens = await auth.get_tokens()
                    assert tokens and tokens.access_token
                    for item in allowed:
                        r = await client.call_tool("fetch", {"id": item["id"]})
                        result["sdk_tool_calls"] += 1
                        d = r.structured_content
                        assert (
                            not r.is_error
                            and d["id"] == item["id"]
                            and d["text"] == item["text"]
                        )
                        assert (
                            d["metadata"]["edition"] == item["edition"]
                            and d["metadata"]["locator"] == item["locator"]
                        )
                        assert (
                            d["metadata"]["pdf_page"] == 1
                            and d["metadata"]["receipt_url"]
                            == RESOURCE + "/receipts/" + item["id"]
                        )
                        page = await http.get(
                            d["metadata"]["receipt_url"],
                            headers={"Authorization": "Bearer " + tokens.access_token},
                        )
                        result["receipt_calls"] += 1
                        assert page.status_code == 200 and item["text"] in page.text
                    third = config["items"][2]
                    hidden = await client.call_tool("fetch", {"id": third["id"]})
                    result["sdk_tool_calls"] += 1
                    assert hidden.is_error
                    page = await http.get(
                        RESOURCE + "/receipts/" + third["id"],
                        headers={"Authorization": "Bearer " + tokens.access_token},
                    )
                    result["receipt_calls"] += 1
                    assert page.status_code == 404 and third["text"] not in page.text

            await sdk_read()
            check["official_sdk_authorization_and_exact_two_items"] = True
            assert len(completed_code_requests) == 1
            # The previous exact good code/verifier pair is now consumed.
            replay = await http.post(ISSUER + "/token", data=completed_code_requests[0])
            assert (
                replay.status_code == 400 and replay.json()["error"] == "invalid_grant"
            )
            check["authorization_code_replay_refused"] = True
            tokens = await auth.get_tokens()
            assert tokens and tokens.refresh_token
            refreshed = await auth.refresh()
            assert (
                refreshed.access_token != tokens.access_token
                and refreshed.refresh_token != tokens.refresh_token
            )
            await sdk_read()
            check["official_sdk_refresh_rotation_and_read"] = True
            old = await http.post(
                RESOURCE,
                headers={**HDR, "Authorization": "Bearer " + tokens.access_token},
                json=BODY,
            )
            assert old.status_code == 401
            check["rotated_access_token_refused"] = True
            assert await auth.delete_tokens(revoke=True)
            assert await auth.get_tokens() is None
            for url, method, body in (
                (RESOURCE, "POST", BODY),
                (RESOURCE + "/receipts/" + config["items"][0]["id"], "GET", None),
            ):
                headers = {**HDR, "Authorization": "Bearer " + refreshed.access_token}
                r = await http.request(method, url, headers=headers, json=body)
                assert r.status_code == 401
            check["revoked_token_next_tool_and_receipt_refused"] = True
            try:
                await auth.get_access_token()
                raise AssertionError("Revoked SDK token remained")
            except AuthorizationRequiredError:
                check["reauthorization_required_after_sdk_revoke"] = True
            old_refresh = await http.post(
                ISSUER + "/token",
                data={
                    "grant_type": "refresh_token",
                    "client_id": CLIENT,
                    "refresh_token": refreshed.refresh_token,
                    "resource": RESOURCE,
                },
            )
            assert (
                old_refresh.status_code == 400
                and old_refresh.json()["error"] == "invalid_grant"
            )
            check["revoked_refresh_refused"] = True
    assert ("/.well-known/oauth-protected-resource/mcp", 200) in events
    assert ("/.well-known/oauth-authorization-server/academic", 200) in events
    assert ("token", "authorization_code") in events and (
        "token",
        "refresh_token",
    ) in events
    assert ("/academic/revoke", 200) in events
    result["observed_discovery_pkce_refresh_revocation"] = True
    result["canonical_dials"] = dials
    result["token_http_calls"] = sum(
        e[0] == "/academic/token" and isinstance(e[1], int) for e in events
    )
    result["actual_sdk_wire_version"] = SOFTWARE
    result["external_hosts"] = 0
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--fixture", type=Path, required=True)
    a = p.parse_args()
    output = asyncio.run(exercise(json.loads(a.fixture.read_text())))
    print(json.dumps(output, sort_keys=True))
