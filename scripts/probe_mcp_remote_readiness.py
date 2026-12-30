"""Anonymous public discovery preflight for the approved fictional remote MCP pilot.

No sign-in, registration, token, tool calls, redirects or deployment.
"""
import argparse
import http.client
import ipaddress
import json
import re
import socket
import ssl
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from audit_mcp_remote_pilot import _https, _matching_origin

PROFILE = "remote-pilot-public-discovery-v1"
RESOURCE = "https://mcp.kegong.dev/mcp"
SCOPE = "evidence:read"
CAP = 64 * 1024
METHODS = {"none", "private_key_jwt", "client_secret_basic", "client_secret_post"}
INITIALIZE = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
    "protocolVersion": "2025-11-25", "capabilities": {},
    "clientInfo": {"name": "ecargo-anonymous-readiness", "version": "1"},
}}).encode()


class Invalid(ValueError):
    pass


def need(condition, issue):
    if not condition:
        raise Invalid(issue)


def unique(pairs):
    result = {}
    for k, v in pairs:
        need(k not in result, "duplicate_json_field")
        result[k] = v
    return result


def bad_constant(_value):
    raise Invalid("invalid_json_constant")


def decode(raw):
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                          parse_constant=bad_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise Invalid("invalid_json") from None


def strings(value):
    return isinstance(value, list) and len(value) <= 64 and all(
        isinstance(x, str) and 0 < len(x) <= 1024 and x.isascii() for x in value
    ) and len(set(value)) == len(value)


def actual_url(value, fixture):
    p = _https(value)
    need(p is not None, "unsafe_https_url")
    if not fixture:
        need(not p.hostname.endswith((".invalid", ".test", ".example"))
             and not any(p.hostname == x or p.hostname.endswith("." + x)
                         for x in ("example.com", "example.net", "example.org")),
             "placeholder_url")
    return p


def issuer_discovery_urls(issuer):
    p = urlsplit(issuer)
    origin = p.scheme + "://" + p.netloc
    suffix = p.path.rstrip("/")
    return tuple(dict.fromkeys((
        origin + "/.well-known/oauth-authorization-server" + suffix,
        origin + "/.well-known/openid-configuration" + suffix,
        origin + suffix + "/.well-known/openid-configuration",
    )))


def validate(config, *, fixture=False):
    need(isinstance(config, dict) and set(config) == {
        "profile", "fictional_only", "resource", "resource_metadata_url",
        "issuer", "issuer_metadata_url", "registration_mode", "token_auth_method",
    } and config["profile"] == PROFILE and config["fictional_only"] is True,
        "unreviewed_profile_or_extra_fields")
    resource = actual_url(config["resource"], fixture)
    issuer = actual_url(config["issuer"], fixture)
    rm = actual_url(config["resource_metadata_url"], fixture)
    am = actual_url(config["issuer_metadata_url"], fixture)
    need(config["resource"] == ("https://mcp.example.invalid/mcp" if fixture else RESOURCE),
         "wrong_approved_test_resource")
    need(_matching_origin(resource, rm) and rm.path in (
        "/.well-known/oauth-protected-resource",
        "/.well-known/oauth-protected-resource/mcp",
    ), "unexpected_resource_metadata_url")
    need(_matching_origin(issuer, am) and
         config["issuer_metadata_url"] in issuer_discovery_urls(config["issuer"]),
         "unexpected_issuer_metadata_url")
    mode, method = config["registration_mode"], config["token_auth_method"]
    need(isinstance(mode, str) and mode in ("cimd", "dcr", "provided")
         and isinstance(method, str) and method in METHODS,
         "unsupported_client_registration")
    need(mode != "cimd" or method in ("none", "private_key_jwt"),
         "unsupported_cimd_method")


def public_addresses(host):
    # Pin actual socket to validated resolved address; no second DNS lookup.
    records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    ips = list(dict.fromkeys(r[4][0] for r in records))
    def allowed(ip):
        addr = ipaddress.ip_address(ip)
        return addr.is_global and not any((addr.is_multicast, addr.is_reserved,
                                           addr.is_unspecified, addr.is_loopback,
                                           addr.is_link_local))
    need(bool(ips) and all(allowed(ip) for ip in ips),
         "non_public_dns_resolution")
    return ips


@dataclass
class Response:
    status: int
    headers: list
    body: bytes

    def header(self, name):
        vals = [v for k, v in self.headers if k.lower() == name.lower()]
        need(len(vals) <= 1, "ambiguous_header")
        return vals[0] if vals else None


def request(url, method, *, context=None, connect=None):
    """No proxy or redirects; test context/socket dependency never exposed by CLI."""
    p = urlsplit(url)
    ctx = ssl.create_default_context() if context is None else context
    raw = (socket.create_connection((public_addresses(p.hostname)[0], 443), timeout=5)
           if connect is None else connect(p.hostname))
    connection = http.client.HTTPSConnection(p.hostname, timeout=5, context=ctx)
    response = None
    try:
        connection.sock = ctx.wrap_socket(raw, server_hostname=p.hostname)
        headers = {"Accept": "application/json, text/event-stream",
                   "User-Agent": "ecargo-readiness/1", "Connection": "close"}
        body = None
        if method == "POST":
            headers["Content-Type"] = "application/json"
            body = INITIALIZE
        connection.request(method, p.path or "/", body=body, headers=headers)
        response = connection.getresponse()
        lengths = response.headers.get_all("Content-Length") or []
        encodings = response.headers.get_all("Transfer-Encoding") or []
        need(len(lengths) <= 1 and len(encodings) <= 1 and not (lengths and encodings),
             "ambiguous_http_framing")
        data = b""
        if method == "GET" and response.status == 200:
            need(response.length is None or response.length <= CAP, "metadata_too_large")
            data = response.read(CAP + 1)
            need(len(data) <= CAP and response.length in (None, 0), "invalid_metadata_length")
        return Response(response.status, response.getheaders(), data)
    finally:
        if response is not None:
            response.close()
        connection.close()
        raw.close()


def challenge(value):
    # Narrow E-CARGO Bearer challenge. No raw header returned.
    need(isinstance(value, str) and len(value) <= 4096, "missing_bearer_challenge")
    match = re.match(r"(?i)^Bearer[ \t]+", value)
    need(match is not None, "missing_bearer_challenge")
    rest = value[match.end():]
    fields = {}
    while rest:
        m = re.match(r'([A-Za-z_]+)[ \t]*=[ \t]*(?:"([^"\\\r\n]*)"|([A-Za-z0-9_.:-]+))[ \t]*', rest)
        need(m is not None, "malformed_bearer_challenge")
        key = m.group(1).lower()
        need(key not in fields, "duplicate_challenge_field")
        fields[key] = m.group(2) if m.group(2) is not None else m.group(3)
        rest = rest[m.end():]
        if rest:
            need(rest.startswith(","), "malformed_bearer_challenge")
            rest = rest[1:].lstrip()
            need(bool(rest), "malformed_bearer_challenge")
    return fields


def metadata(response):
    need(response.status == 200, "public_metadata_not_200")
    need(response.header("Location") is None, "unexpected_location_header")
    mime = response.header("Content-Type") or ""
    need(mime.split(";", 1)[0].strip().lower() == "application/json",
         "metadata_not_json")
    obj = decode(response.body)
    need(isinstance(obj, dict), "metadata_not_object")
    return obj


def probe(config, *, transport=request, fixture=False):
    receipt = {"profile": PROFILE, "status": "not_ready", "checks": [],
               "network_requests": 0, "actual_host_connection": "not_verified",
               "account_entitlement": "not_verified", "authorization": "not_verified",
               "token_resource_binding": "not_verified", "tool_access": "not_verified",
               "credentials_sent": False, "tool_calls": 0}

    def get(name, method):
        receipt["network_requests"] += 1
        return transport(config[name], method)

    def passed(name):
        receipt["checks"].append(name)

    try:
        validate(config, fixture=fixture)
        passed("explicit_profile_valid")
        auth = get("resource", "POST")
        need(auth.status == 401, "anonymous_mcp_not_401")
        need(auth.header("Location") is None, "unexpected_location_header")
        fields = challenge(auth.header("WWW-Authenticate"))
        need(fields.get("resource_metadata") == config["resource_metadata_url"],
             "challenge_metadata_url_mismatch")
        need(fields.get("scope") == SCOPE, "challenge_scope_mismatch")
        passed("anonymous_401_exact_bearer_discovery")
        rm = metadata(get("resource_metadata_url", "GET"))
        need(rm.get("resource") == config["resource"], "resource_metadata_mismatch")
        need(rm.get("authorization_servers") == [config["issuer"]], "issuer_not_exactly_pinned")
        scopes = rm.get("scopes_supported")
        need(strings(scopes) and SCOPE in scopes, "resource_scope_missing")
        bearer = rm.get("bearer_methods_supported")
        need(bearer is None or (strings(bearer) and "header" in bearer), "header_bearer_missing")
        passed("public_resource_metadata_exact")
        am = metadata(get("issuer_metadata_url", "GET"))
        need(am.get("issuer") == config["issuer"], "issuer_metadata_mismatch")
        issuer = actual_url(config["issuer"], fixture)
        for field in ("authorization_endpoint", "token_endpoint", "introspection_endpoint"):
            target = actual_url(am.get(field), fixture)
            need(_matching_origin(issuer, target), field + "_wrong_origin")
        for field, expected in (
            ("response_types_supported", "code"), ("grant_types_supported", "authorization_code"),
            ("code_challenge_methods_supported", "S256"), ("scopes_supported", SCOPE),
            ("token_endpoint_auth_methods_supported", config["token_auth_method"]),
            ("introspection_endpoint_auth_methods_supported", "client_secret_basic"),
        ):
            values = am.get(field)
            need(strings(values) and expected in values, field + "_missing")
        mode = config["registration_mode"]
        if mode == "cimd":
            need(am.get("client_id_metadata_document_supported") is True, "cimd_not_advertised")
        elif mode == "dcr":
            endpoint = actual_url(am.get("registration_endpoint"), fixture)
            need(_matching_origin(issuer, endpoint), "registration_wrong_origin")
        passed("issuer_metadata_pkce_and_selected_client_mode")
        receipt["issuer_identification_advertised"] = (
            am.get("authorization_response_iss_parameter_supported") is True
        )
        receipt["refresh_token_advertised"] = (
            "refresh_token" in am["grant_types_supported"] and "offline_access" in am["scopes_supported"]
        )
        receipt["status"] = "public_discovery_ready_not_connected"
    except Invalid as error:
        receipt["issue"] = str(error)
    except (OSError, ssl.SSLError, http.client.HTTPException):
        receipt["issue"] = "dns_tls_or_transport_failed"
    except (TypeError, KeyError, ValueError, AttributeError):
        receipt["issue"] = "malformed_public_metadata"
    return receipt


class Parser(argparse.ArgumentParser):
    def error(self, _message):
        self.exit(2, "Invalid public probe arguments. No network request made.\n")


def main():
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--config", required=True, type=Path)
    p.add_argument("--probe-approved-fictional-remote", required=True, action="store_true")
    args = sys.argv[1:]
    for name in ("--config", "--probe-approved-fictional-remote"):
        if sum(x.split("=", 1)[0] == name for x in args) > 1:
            p.error("Repeated option")
    a = p.parse_args()
    try:
        need(a.config.is_file() and not a.config.is_symlink() and
             0 < a.config.stat().st_size <= 8192, "invalid_public_config")
        with a.config.open("rb") as stream:
            raw = stream.read(8193)
        need(len(raw) <= 8192, "invalid_public_config")
        config = decode(raw)
        result = probe(config)
    except Exception:
        result = {"status": "not_ready", "issue": "invalid_public_config", "network_requests": 0}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "public_discovery_ready_not_connected" else 1


if __name__ == "__main__":
    raise SystemExit(main())
