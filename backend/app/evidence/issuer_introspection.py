"""Opt-in RFC 7662 verifier candidate; intentionally not wired to any live app."""

from __future__ import annotations

import json
import ssl
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import quote_plus, urlsplit

import anyio
import httpx2
from mcp.server.auth.provider import AccessToken

READ_SCOPE = "evidence:read"


def _https(value: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.query
        or parsed.fragment
        or parsed.username is not None
        or parsed.password is not None
        or any(c.isspace() or ord(c) < 32 for c in value)
        or parsed.port == 0
    ):
        raise ValueError("Explicit HTTPS endpoint required")
    return value


@dataclass(frozen=True)
class IntrospectionPolicy:
    issuer: str
    resource: str
    endpoint: str
    accepted_clients: frozenset[str]

    def __post_init__(self):
        for value in (self.issuer, self.resource, self.endpoint):
            _https(value)
        if urlsplit(self.resource).path != "/mcp":
            raise ValueError("Canonical resource required")
        # A separate introspection origin can be standardized but this narrow
        # candidate requires the administrator to verify and pin the same origin.
        if urlsplit(self.issuer).netloc != urlsplit(self.endpoint).netloc:
            raise ValueError("Issuer and introspection origin must match")
        if not self.accepted_clients or not all(_label(x) for x in self.accepted_clients):
            raise ValueError("Explicit accepted clients required")
        object.__setattr__(self, "accepted_clients", frozenset(self.accepted_clients))


def _label(value):
    return (
        isinstance(value, str)
        and 0 < len(value) <= 256
        and not any(ord(c) < 32 or c.isspace() for c in value)
    )


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate response member")
        result[key] = value
    return result


class IntrospectionVerifier:
    """Official SDK TokenVerifier contract for one explicitly pinned issuer.

    The mapping is operator-controlled and must bind issuer, subject AND approved
    receiving client. It is invoked freshly and must not return an external role
    string as a local principal. Normal per-excerpt recipient ACL remains required.
    The intentionally narrow response profile requires explicit iss/aud/exp/client/sub/scope.
    """

    def __init__(
        self,
        policy: IntrospectionPolicy,
        introspection_client_id: str,
        introspection_client_secret: str,
        reader_for: Callable[[str, str, str], str | None],
        *,
        enabled: bool = False,
        transport: httpx2.AsyncBaseTransport | None = None,
        ssl_context: ssl.SSLContext | None = None,
        now: Callable[[], float] = time.time,
    ):
        if (
            not _label(introspection_client_id)
            or not isinstance(introspection_client_secret, str)
            or not 1 <= len(introspection_client_secret) <= 4096
        ):
            raise ValueError("Explicit resource credentials required")
        if type(enabled) is not bool:
            raise ValueError("Explicit enable flag required")
        if ssl_context is not None and (
            not isinstance(ssl_context, ssl.SSLContext)
            or not ssl_context.check_hostname
            or ssl_context.verify_mode != ssl.CERT_REQUIRED
            or ssl_context.minimum_version < ssl.TLSVersion.TLSv1_2
            or transport is not None
        ):
            raise ValueError("Explicit verified TLS trust context required")
        self.policy = policy
        self._ssl_context = ssl_context
        # RFC 6749 section 2.3.1 requires form encoding for Basic client credentials.
        self._auth = httpx2.BasicAuth(
            quote_plus(introspection_client_id), quote_plus(introspection_client_secret)
        )
        self._reader_for = reader_for
        self._enabled = enabled
        self._transport = transport
        self._now = now

    async def _request(self, token):
        # Do not use environment proxies, cookies from other requests, or redirects.
        # No introspection response is cached or logged. Token only in POST body.
        with anyio.fail_after(8):
            async with httpx2.AsyncClient(
                auth=self._auth,
                transport=self._transport,
                verify=self._ssl_context if self._ssl_context is not None else True,
                timeout=3,
                trust_env=False,
                follow_redirects=False,
            ) as client:
                async with client.stream(
                    "POST",
                    self.policy.endpoint,
                    data={"token": token, "token_type_hint": "access_token"},
                    headers={
                        "Accept": "application/json",
                        "Accept-Encoding": "identity",
                        "Cache-Control": "no-store",
                    },
                ) as response:
                    if (
                        response.status_code != 200
                        or response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                        != "application/json"
                        or response.headers.get("content-encoding", "identity").lower()
                        != "identity"
                    ):
                        return None
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > 16384:
                            return None
                    return json.loads(body, object_pairs_hook=_unique_object)

    async def verify_token(self, token: str) -> AccessToken | None:
        if not self._enabled or not isinstance(token, str) or not 1 <= len(token) <= 8192:
            return None
        try:
            claims = await self._request(token)
            if not isinstance(claims, dict) or claims.get("active") is not True:
                return None
            if claims.get("iss") != self.policy.issuer:
                return None
            audience = claims.get("aud")
            if audience != self.policy.resource and audience != [self.policy.resource]:
                return None
            # A supplied resource field must not contradict the authoritative audience.
            if "resource" in claims and claims["resource"] != self.policy.resource:
                return None
            subject, client, scope = (claims.get(k) for k in ("sub", "client_id", "scope"))
            if (
                not _label(subject)
                or not _label(client)
                or client not in self.policy.accepted_clients
            ):
                return None
            if not isinstance(scope, str) or len(scope) > 2048 or READ_SCOPE not in scope.split():
                return None
            token_type = claims.get("token_type")
            if not isinstance(token_type, str) or token_type.casefold() != "bearer":
                return None
            now = self._now()
            exp = claims.get("exp")
            if type(exp) is not int or exp <= now:
                return None
            for key in ("iat", "nbf"):
                if key in claims and (type(claims[key]) is not int or claims[key] > now):
                    return None
            principal = self._reader_for(self.policy.issuer, subject, client)
            if not _label(principal):
                return None
            return AccessToken(
                token=token,
                client_id=client,
                subject=subject,
                scopes=scope.split(),
                resource=self.policy.resource,
                expires_at=exp,
                claims={"evidence_principal": principal},
            )
        except Exception:  # noqa: BLE001 -- fail closed, no authority/callback details
            # Do not disclose response, credentials, token or request details.
            return None
