"""Protected resource factory; never starts a listener or supplies production secrets."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from types import MappingProxyType
from urllib.parse import urlsplit

import anyio
import jwt
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings

from .mcp_adapter import make_server
from .service import EvidenceService

READ_SCOPE = "evidence:read"


def _url(value: str, *, resource: bool) -> str:
    u = urlsplit(value)
    loopback = u.hostname == "127.0.0.1" and u.scheme == "http"
    if (
        not (loopback or (u.scheme == "https" and u.hostname))
        or u.query
        or u.fragment
        or u.username is not None
        or u.password is not None
        or any(c.isspace() for c in value)
        or (resource and u.path != "/mcp")
    ):
        raise ValueError("Invalid trusted endpoint configuration")
    return value


@dataclass(frozen=True)
class ResourcePolicy:
    issuer: str
    resource: str
    trusted_public_keys: Mapping[str, RSAPublicKey]
    accepted_clients: frozenset[str]

    def __post_init__(self):
        _url(self.issuer, resource=False)
        _url(self.resource, resource=True)
        if not self.trusted_public_keys or not self.accepted_clients:
            raise ValueError("Explicit trusted keys and registered clients required")
        if not all(
            isinstance(k, str) and k and isinstance(v, RSAPublicKey)
            for k, v in self.trusted_public_keys.items()
        ):
            raise ValueError("Trusted RSA verification keys required")
        object.__setattr__(
            self, "trusted_public_keys", MappingProxyType(dict(self.trusted_public_keys))
        )
        object.__setattr__(self, "accepted_clients", frozenset(self.accepted_clients))


class VerifiedAccessTokens:
    """RS256 access-token profile using standard PyJWT, fixed issuer/key set and exact audience.

    The authorization server, key rotation, consent and signing are outside the resource
    server. Resolve principals from verified issuer+subject on every request; no auth cache.
    The owner-provided activity check can consult revocation/client status by jti.
    """

    def __init__(
        self,
        policy: ResourcePolicy,
        principal_for: Callable[[str, str], str | None],
        token_active: Callable[[str, str, str], bool],
    ):
        self.policy = policy
        self.principal_for = principal_for
        self.token_active = token_active

    async def verify_token(self, token: str) -> AccessToken | None:
        if not isinstance(token, str) or not 1 <= len(token) <= 8192:
            return None
        try:
            header = jwt.get_unverified_header(token)
            # Untrusted metadata selects only a PRECONFIGURED local key, never a URL.
            if str(header.get("typ", "")).lower() != "at+jwt" or header.get("alg") != "RS256":
                return None
            key_id = header.get("kid")
            if not isinstance(key_id, str) or key_id not in self.policy.trusted_public_keys:
                return None
            claims = jwt.decode(
                token,
                self.policy.trusted_public_keys[key_id],
                algorithms=["RS256"],
                issuer=self.policy.issuer,
                audience=self.policy.resource,
                options={
                    "require": ["iss", "aud", "sub", "exp", "iat", "client_id", "jti"],
                    "strict_aud": True,
                },
            )
            subject, client_id, jti = (claims[k] for k in ("sub", "client_id", "jti"))
            if not all(isinstance(v, str) and 0 < len(v) <= 256 for v in (subject, client_id, jti)):
                return None
            if client_id not in self.policy.accepted_clients:
                return None
            scope = claims.get("scope", "")
            if not isinstance(scope, str) or len(scope) > 2048:
                return None
            principal = self.principal_for(claims["iss"], subject)
            if (
                not isinstance(principal, str)
                or not 1 <= len(principal) <= 256
                or self.token_active(subject, client_id, jti) is not True
            ):
                return None
            return AccessToken(
                token=token,
                client_id=client_id,
                subject=subject,
                scopes=scope.split(),
                resource=self.policy.resource,
                expires_at=int(claims["exp"]),
                claims={"evidence_principal": principal},
            )
        except (jwt.PyJWTError, ValueError, TypeError):
            return None


def protected_app(
    service: EvidenceService,
    verifier: VerifiedAccessTokens,
    *,
    available_sources=None,
    access_context=None,
    listing_locations=None,
    public_bibliography=None,
    related_evidence_guidance=False,
    streaming_post=False,
):
    policy = verifier.policy
    if listing_locations is not None and access_context is None:
        raise ValueError("Listing locations requires recipient-bound access")

    def request_principal():
        token = get_access_token()
        if token is None or READ_SCOPE not in token.scopes or token.resource != policy.resource:
            return None
        if access_context is not None:
            return access_context(token)
        return (token.claims or {}).get("evidence_principal")

    async def read_catalog():
        token = get_access_token()
        context = request_principal()
        if token is None or context is None:
            return {"sources": []}
        principal = (token.claims or {}).get("evidence_principal")
        if not principal:
            return {"sources": []}
        if access_context is not None:
            # The opt-in catalog still checks its own principal/client permission;
            # the exact evidence anchor must also pass the recipient-bound fetch.
            return await anyio.to_thread.run_sync(
                partial(
                    available_sources.read,
                    service,
                    principal,
                    token.client_id,
                    token.resource,
                    access_context=context,
                )
            )
        return await anyio.to_thread.run_sync(
            available_sources.read, service, principal, token.client_id, token.resource
        )

    async def read_locations(context, result):
        # The canonical search must succeed independently. Optional location
        # authorization is fresh and fail-closed, never a fallback for search.
        token = get_access_token()
        if token is None or context is None:
            return []
        try:
            verified = await verifier.verify_token(token.token)
            fresh = access_context(verified)
            if fresh != context:
                return []
            positions = await anyio.to_thread.run_sync(
                listing_locations.read, service.repository, fresh, result
            )
            # A token revoked during the internal recheck yields no extension.
            latest = await verifier.verify_token(token.token)
            if access_context(latest) != fresh:
                return []
            return positions
        except Exception:
            # Malformed/withdrawn optional metadata, recipient or DB failure
            # never leaks error details and never changes the base search list.
            return []

    sdk = make_server(
        service,
        request_principal,
        auth=AuthSettings(
            issuer_url=policy.issuer,
            resource_server_url=policy.resource,
            required_scopes=[READ_SCOPE],
            scopes_supported=[READ_SCOPE],
            validate_token_resource=True,
        ),
        token_verifier=verifier,
        read_available_sources=read_catalog if available_sources is not None else None,
        read_listing_locations=read_locations if listing_locations is not None else None,
        **({"public_bibliography": public_bibliography} if public_bibliography is not None else {}),
        **({"related_evidence_guidance": True} if related_evidence_guidance else {}),
    )
    # Factory only; no built-in token issuer, login, raw corpus routes, or public listener.
    # A deployment must configure HTTPS proxy, canonical trusted host/origins and issuer.
    uri = urlsplit(policy.resource)
    transport = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[uri.netloc],
        allowed_origins=[f"{uri.scheme}://{uri.netloc}"],
    )
    app = sdk.streamable_http_app(
        stateless_http=True,
        json_response=not streaming_post,
        max_request_body_size=32768,
        host=uri.hostname,
        transport_security=transport,
    )
    if available_sources is not None or access_context is not None or public_bibliography is not None:
        # Legacy wire revisions do not carry cache hints. HTTP no-store is
        # defense-in-depth for opt-in responses, not a promise about host caches.
        class PrivateCatalogCacheControl:
            def __init__(self, app):
                self.app = app

            async def __call__(self, scope, receive, send):
                if scope["type"] != "http":
                    await self.app(scope, receive, send)
                    return

                async def private_send(message):
                    if message["type"] == "http.response.start":
                        headers = message.get("headers", [])
                        vary = {
                            v.strip().lower()
                            for k, value in headers
                            if k == b"vary"
                            for v in value.split(b",")
                            if v.strip()
                        }
                        vary.add(b"authorization")
                        message = {
                            **message,
                            "headers": [
                                (k, v) for k, v in headers if k not in (b"cache-control", b"vary")
                            ]
                            + [
                                (b"cache-control", b"no-store, private"),
                                (b"vary", b", ".join(sorted(vary))),
                            ],
                        }
                    await send(message)

                await self.app(scope, receive, private_send)

        app.add_middleware(PrivateCatalogCacheControl)
    return app
