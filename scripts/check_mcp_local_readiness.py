"""Opt-in, anonymous, read-only probe of one local protected MCP HTTP endpoint."""

from __future__ import annotations

import argparse
import http.client
import json
import re
from urllib.parse import urlsplit

MAX_BODY = 16384


def valid_issuer(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        return bool(
            len(value) <= 512
            and value.isascii()
            and not any(c.isspace() or ord(c) < 32 for c in value)
            and parsed.hostname
            and parsed.username is None
            and parsed.password is None
            and not parsed.query
            and not parsed.fragment
            and (
                parsed.scheme == "https"
                or (parsed.scheme == "http" and parsed.hostname == "127.0.0.1")
            )
            and parsed.port != 0
        )
    except ValueError:
        return False


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def request(port, path, *, read_json):
    # HTTPConnection does not interpret proxy environment variables or redirects.
    # The host, three paths and methods are fixed; the caller supplies only port.
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        connection.request(
            "GET",
            path,
            headers={
                "Accept": "application/json, text/event-stream",
                "Connection": "close",
            },
        )
        response = connection.getresponse()
        status = response.status
        if not read_json:
            # Read only the challenge header, not any response body.
            return status, response.headers.get_all("WWW-Authenticate", [])
        if status != 200:
            return status, None
        if (
            response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
            != "application/json"
        ):
            return status, None
        raw = response.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            return status, None
        return status, json.loads(raw, object_pairs_hook=unique_object)
    except (OSError, http.client.HTTPException, UnicodeError, ValueError):
        return None, None
    finally:
        connection.close()


def challenge_matches(headers, metadata):
    # Strictly recognize the protected candidate's RFC 9728 Bearer challenge.
    # Do not parse or print arbitrary token-like headers.
    if not isinstance(headers, list) or len(headers) != 1:
        return False
    challenge = headers[0]
    if not isinstance(challenge, str) or len(challenge) > 2048:
        return False
    if not re.match(r"^Bearer\s+", challenge, re.IGNORECASE):
        return False
    matches = re.findall(
        r'(?:^|[,\s])resource_metadata="([^"\r\n]+)"(?:\s*,|\s*$)',
        challenge,
        re.IGNORECASE,
    )
    return matches == [metadata]


def check(port=None, issuer=None):
    result = {
        "target": "not_configured",
        "health": "not_checked",
        "metadata": "not_checked",
        "anonymous_challenge": "not_checked",
        "status": "not_checked",
        "login": "not_checked",
        "search": "not_checked",
        "corpus_permission": "not_checked",
        "public_availability": "not_checked",
    }
    if port is None and issuer is None:
        return result
    if (
        type(port) is not int
        or not 1 <= port <= 65535
        or not isinstance(issuer, str)
        or not valid_issuer(issuer)
    ):
        result["status"] = "invalid_configuration"
        return result
    result["target"] = "explicit_loopback_http"
    base = f"http://127.0.0.1:{port}"
    resource = base + "/mcp"
    metadata_path = "/.well-known/oauth-protected-resource/mcp"
    hs, health = request(port, "/healthz", read_json=True)
    ms, metadata = request(port, metadata_path, read_json=True)
    cs, headers = request(port, "/mcp", read_json=False)
    result["health"] = (
        "ready_reported"
        if hs == 200 and health == {"status": "ready"}
        else "not_ready_or_unavailable"
    )
    result["metadata"] = (
        "resource_and_issuer_match"
        if ms == 200
        and isinstance(metadata, dict)
        and metadata.get("resource") == resource
        and metadata.get("authorization_servers") == [issuer]
        else "missing_or_mismatched"
    )
    result["anonymous_challenge"] = (
        "bearer_401_matches"
        if cs == 401 and challenge_matches(headers, base + metadata_path)
        else "missing_or_mismatched"
    )
    result["status"] = (
        "anonymous_local_readiness_verified"
        if (result["health"], result["metadata"], result["anonymous_challenge"])
        == ("ready_reported", "resource_and_issuer_match", "bearer_401_matches")
        else "anonymous_local_readiness_not_verified"
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--port", type=int, help="explicit port on 127.0.0.1 (HTTP only)"
    )
    parser.add_argument(
        "--issuer", help="expected public issuer URI; compared locally, never contacted"
    )
    args = parser.parse_args()
    result = check(args.port, args.issuer)
    print(json.dumps(result, sort_keys=True))
    return (
        0
        if result["status"] == "anonymous_local_readiness_verified"
        else (2 if result["status"] in {"invalid_configuration", "not_checked"} else 1)
    )


if __name__ == "__main__":
    raise SystemExit(main())
