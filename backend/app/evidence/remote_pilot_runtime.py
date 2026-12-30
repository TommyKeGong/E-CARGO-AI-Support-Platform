"""Opt-in, isolated two-excerpt HTTPS pilot behind a separately reviewed gateway.

Not an issuer or deployment tool. No automatic tunnel, client registration or
production credentials. Only a TLS loopback listener; the canonical resource is
public DNS, and bearer verification remains mandatory regardless of the proxy.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import re
import ssl
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from starlette.responses import JSONResponse

from . import managed_runtime as local

PROFILE = "managed-issuer-remote-pilot-v1"
DATABASE_ENV = "ECARGO_MCP_REMOTE_PILOT_DATABASE_URL"
SECRET_ENV = "ECARGO_MCP_REMOTE_PILOT_INTROSPECTION_SECRET"
_FIELDS = local._FIELDS | {"listen_port", "approved_item_ids"}


@dataclass(frozen=True)
class RemoteSettings:
    managed: local.ManagedSettings
    listen_port: int
    approved_item_ids: frozenset[str]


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


def read_settings(config_path, *, enabled=False):
    if enabled is not True:
        raise ValueError("Explicit remote-pilot enablement required")
    config_path = Path(config_path)
    root = local._private_directory(config_path.parent)
    if config_path.is_symlink() or not config_path.is_file():
        raise ValueError("Invalid private pilot configuration")
    doc = local._object(config_path)
    if (
        set(doc) != _FIELDS
        or doc["profile"] != PROFILE
        or doc["recipient_profile"] != local.RECIPIENT
        or doc["retrieval_mode"] != "bm25"
    ):
        raise ValueError("Exact remote-pilot profile required")
    resource = _dns_https(doc["resource"], resource=True)
    issuer = _dns_https(doc["issuer"])
    endpoint = _dns_https(doc["introspection_endpoint"])
    if issuer.netloc != endpoint.netloc or issuer.netloc == resource.netloc or not endpoint.path:
        raise ValueError("Separately pinned issuer origin required")
    port = doc["listen_port"]
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("Explicit unprivileged loopback port required")
    clients = doc["clients"]
    resource_id = doc["introspection_client_id"]
    if (
        not isinstance(clients, list)
        or len(clients) != 1
        or not local._id(clients[0])
        or not local._id(resource_id)
        or resource_id in clients
    ):
        raise ValueError("One exact receiving client and separate verifier required")
    ids = doc["approved_item_ids"]
    if (
        not isinstance(ids, list)
        or len(ids) != 2
        or not all(isinstance(x, str) and re.fullmatch(r"ev1_[0-9a-f]{64}", x) for x in ids)
        or len(set(ids)) != 2
    ):
        raise ValueError("Exactly two versioned evidence IDs required")
    for key, pattern in (
        ("db_role", r"mcp_managed_reader_remote_[a-z0-9_]{1,37}"),
        ("db_name", r"mcp_managed_pilot_remote_[a-z0-9_]{1,38}"),
    ):
        if not isinstance(doc[key], str) or not re.fullmatch(pattern, doc[key]):
            raise ValueError("Dedicated remote-pilot role and database required")
    files = tuple(
        local._local_file(root, doc[key])
        for key in ("reader_map", "issuer_ca", "server_certificate", "server_private_key")
    )
    if len(set(files)) != len(files) or config_path.resolve() in files:
        raise ValueError("Distinct private operator files required")
    managed = local.ManagedSettings(
        doc["resource"],
        doc["issuer"],
        doc["introspection_endpoint"],
        frozenset(clients),
        resource_id,
        *files,
        doc["db_role"],
        doc["db_name"],
    )
    return RemoteSettings(managed, port, frozenset(ids))


def _read_single_reader(settings):
    bindings = local.read_reader_map(settings)
    if len(bindings) > 1:
        raise ValueError("At most one current pilot reader")
    return bindings


def validate_files(settings):
    _read_single_reader(settings.managed)
    return local.validate_files(settings.managed)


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


def build_remote_candidate(config_path, *, enabled=False):
    try:
        settings = read_settings(config_path, enabled=enabled)
        trust = validate_files(settings)
        secret = local._issuer_secret(env_name=SECRET_ENV)
        prepared = local._prepare_managed(
            settings.managed,
            trust,
            secret,
            reader_loader=_read_single_reader,
            database_env=DATABASE_ENV,
            approved_item_ids=settings.approved_item_ids,
        )
        return RemoteOriginGuard(prepared.app, settings.managed.resource), settings
    except Exception:
        raise RuntimeError("Remote MCP pilot unavailable") from None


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--enable-remote-pilot", action="store_true")
    parser.add_argument("--validate-config-only", action="store_true")
    args = parser.parse_args()
    try:
        if args.validate_config_only:
            settings = read_settings(args.config, enabled=args.enable_remote_pilot)
            validate_files(settings)
            print(json.dumps({"status": "remote_pilot_configuration_reviewed_not_started"}))
            return 0
        app, settings = build_remote_candidate(args.config, enabled=args.enable_remote_pilot)
        config = server_config(app, settings)
    except Exception:
        parser.exit(1, "Remote MCP pilot unavailable; inspect private configuration locally.\n")
    from uvicorn import Server

    Server(config).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
