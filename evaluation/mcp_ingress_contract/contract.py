"""Opt-in, unintegrated external canonical identity / private POSIX ingress contract."""

from __future__ import annotations

import os
import re
import socket
import stat
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from app.evidence.protected import protected_app
from starlette.responses import JSONResponse


@dataclass(frozen=True)
class Ingress:
    resource: str
    socket_path: Path
    dedicated_service_uid: int

    @classmethod
    def read(cls, raw):
        if (
            type(raw) is not dict
            or set(raw)
            != {
                "profile",
                "canonical_resource",
                "private_socket",
                "dedicated_service_uid",
            }
            or raw["profile"] != "owner-only-uds-v1"
        ):
            raise ValueError("Explicit private ingress configuration required")
        resource = raw["canonical_resource"]
        path = raw["private_socket"]
        uid = raw["dedicated_service_uid"]
        if (
            type(resource) is not str
            or type(path) is not str
            or type(uid) is not int
            or uid < 1
        ):
            raise ValueError("Invalid ingress types")
        uri = urlsplit(resource)
        # No implicit port, userinfo, IP literal, wildcard, case alias, or trailing slash.
        labels = uri.netloc.split(".")
        if (
            uri.scheme != "https"
            or len(labels) < 2
            or not all(
                re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                for label in labels
            )
            or not re.fullmatch(r"[a-z][a-z0-9-]*", labels[-1])
            or len(uri.netloc) > 253
            or resource != f"https://{uri.netloc}/mcp"
        ):
            raise ValueError("Exact canonical HTTPS DNS authority and /mcp required")
        p = Path(path)
        if (
            not p.is_absolute()
            or str(p) != path
            or ".." in p.parts
            or p.suffix != ".sock"
        ):
            raise ValueError("Absolute explicit private socket required")
        return cls(resource, p, uid)

    @property
    def authority(self):
        return urlsplit(self.resource).netloc

    @property
    def origin(self):
        return f"https://{self.authority}"

    def validate_parent(self):
        if os.name != "posix" or not hasattr(socket, "AF_UNIX"):
            raise ValueError("POSIX private socket profile unavailable")
        if os.geteuid() != self.dedicated_service_uid:
            raise ValueError("Dedicated service UID mismatch")
        parent = self.socket_path.parent
        info = parent.lstat()
        if (
            parent.resolve(strict=True) != parent
            or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != self.dedicated_service_uid
            or stat.S_IMODE(info.st_mode) != 0o700
        ):
            raise ValueError(
                "Operator-owned exact 0700 private socket directory required"
            )
        if os.path.lexists(self.socket_path):
            raise ValueError("Socket path already exists; operator review required")


@contextmanager
def private_listener(config):
    """Bind only private AF_UNIX; never start a server or follow forwarding metadata."""
    config.validate_parent()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        created = False
        try:
            listener.bind(str(config.socket_path))
            created = True
            os.chmod(config.socket_path, 0o600)
            info = config.socket_path.lstat()
            if (
                not stat.S_ISSOCK(info.st_mode)
                or info.st_uid != config.dedicated_service_uid
                or stat.S_IMODE(info.st_mode) != 0o600
            ):
                raise ValueError("Private socket ownership/mode mismatch")
            listener.listen(8)
            yield listener
        finally:
            if created:
                config.socket_path.unlink(missing_ok=True)


class ExactIngressEnvelope:
    """No authority rewriting or proxy-header trust; preserve SDK authentication/security."""

    def __init__(self, app, config):
        self.app = app
        self.config = config

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        fields = scope.get("headers", ())
        hosts = [v for k, v in fields if k.lower() == b"host"]
        origins = [v for k, v in fields if k.lower() == b"origin"]
        forwarded = any(
            k.lower() == b"forwarded" or k.lower().startswith(b"x-forwarded-")
            for k, v in fields
        )
        if (
            hosts != [self.config.authority.encode("ascii")]
            or origins not in ([], [self.config.origin.encode("ascii")])
            or forwarded
        ):
            await JSONResponse({"error": "Invalid ingress envelope"}, status_code=403)(
                scope, receive, send
            )
            return
        await self.app(scope, receive, send)


def candidate_app(config, service, verifier):
    """Factory only; caller must separately validate and supply the private listener."""
    if verifier.policy.resource != config.resource:
        raise ValueError("Canonical verifier audience mismatch")
    if urlsplit(verifier.policy.issuer).scheme != "https":
        raise ValueError("HTTPS authorization issuer required")
    # No authentication logic here. SDK factory uses explicit audience, issuer, host,
    # origin and read scope, not scope['scheme'] or proxy headers.
    return ExactIngressEnvelope(protected_app(service, verifier), config)


@contextmanager
def prepare_candidate(raw_config, service, verifier):
    """The deployment preparation entry: no app/listener is yielded without actual private bind.

    No ASGI server is started by this contract. The future operator integration must use
    ONLY the returned socket as prebound ASGI listener with proxy headers disabled.
    """
    config = Ingress.read(raw_config)
    with private_listener(config) as listener:
        yield candidate_app(config, service, verifier), listener
