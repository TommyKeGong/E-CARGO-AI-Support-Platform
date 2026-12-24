"""Review a *copied, public-field-only* remote MCP pilot profile offline.

This is a narrow first-pilot contract, not a universal OAuth conformance test,
a network probe, proof of publisher/recipient rights, or a deployment tool.
No URL is visited, no client/issuer is registered, no secrets are accepted,
and results never contain inputs. A consistent result means only that the
provided public projections are mutually compatible with the reviewed profile.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

MAX_BYTES = 32768
SCOPE = "evidence:read"
PROFILE = "remote-pilot-introspection-v1"
METHODS = ("none", "private_key_jwt", "client_secret_basic", "client_secret_post")
CALLBACK_SEG = r"[A-Za-z0-9_-]{1,128}"
OPENAI_ORIGIN = "https://chatgpt.com"
CLAUDE_REDIRECT = "https://claude.ai/api/mcp/auth_callback"

# These are mandatory *live* checks even if every static field is present.
# No caller can mark them as passed using arbitrary booleans in this file.
RUNTIME_GATES = (
    "account_and_workspace_allows_selected_connector",
    "public_tls_and_private_origin_verified",
    "actual_issuer_pkce_and_resource_indicator_flow",
    "authoritative_access_token_issuer_audience_scope_client_subject_expiry",
    "issuer_confirms_access_token_not_id_or_refresh_token",
    "exact_recipient_and_reader_binding_independently_reviewed",
    "exact_versioned_excerpts_and_transfer_rights_approved_separately",
    "recipient_bound_sql_and_current_grants_verified_in_running_candidate",
    "actual_selected_host_search_fetch_and_exact_citation",
    "old_and_new_sessions_deny_after_withdrawal",
    "operational_logging_and_rollback_reviewed",
)


def _exact_fields(value, required, optional=()):
    return isinstance(value, dict) and set(required) <= value.keys() <= (
        set(required) | set(optional)
    )


def _string(value):
    return isinstance(value, str) and 0 < len(value) <= 1024


def _list(value):
    return (
        isinstance(value, list)
        and 0 < len(value) <= 64
        and all(_string(x) for x in value)
        and len(set(value)) == len(value)
    )


def _label(value):
    return (
        _string(value)
        and len(value) <= 256
        and value != "*"
        and value.isascii()
        and all(c.isprintable() and not c.isspace() for c in value)
    )


def _https(value):
    """Narrow ASCII DNS HTTPS endpoint; *does not* prove DNS or TLS."""
    if (
        not _string(value)
        or not value.isascii()
        or any(c.isspace() or not c.isprintable() for c in value)
        or any(c in value for c in "\\\"<>^\x60{}|")
    ):
        return None
    try:
        p = urlsplit(value)
        if (
            p.scheme != "https"
            or not p.hostname
            or p.username is not None
            or p.password is not None
            or p.query
            or p.fragment
            or "?" in value
            or "#" in value
            or p.port not in (None, 443)
            or len(p.hostname) > 253
        ):
            return None
        try:
            ipaddress.ip_address(p.hostname)
            return None
        except ValueError:
            pass
        labels = p.hostname.split(".")
        if (
            len(labels) < 2
            or any(
                not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", x)
                for x in labels
            )
            or labels[-1].isdigit()
            or p.hostname.endswith((".localhost", ".local", ".internal"))
        ):
            return None
        if p.netloc not in (p.hostname, p.hostname + ":443"):
            return None
        if p.path and (
            not p.path.startswith("/")
            or "//" in p.path
            or any(x in (".", "..") for x in p.path.split("/"))
            or "%" in p.path
        ):
            return None
        return p
    except (ValueError, AttributeError):
        return None


def _matching_origin(a, b):
    """Match the current verifier's deliberately exact same-origin requirement."""
    return bool(a and b and a.netloc == b.netloc)


def _public_fields_only(obj):
    if not isinstance(obj, dict) or not _exact_fields(
        obj,
        ("profile", "case_kind", "selected_host", "resource", "issuer",
         "metadata_url", "resource_metadata", "challenge", "issuer_metadata",
         "client"),
    ):
        return False
    for key, required, optional in (
        ("resource_metadata", ("resource", "authorization_servers", "scopes_supported"), ()),
        ("challenge", ("status", "scheme", "resource_metadata", "scope"), ()),
        ("issuer_metadata", (
            "issuer", "authorization_endpoint", "token_endpoint",
            "introspection_endpoint", "response_types_supported",
            "grant_types_supported", "token_endpoint_auth_methods_supported",
            "introspection_endpoint_auth_methods_supported",
            "code_challenge_methods_supported", "scopes_supported",
        ), ("authorization_response_iss_parameter_supported", "client_id_metadata_document_supported",
             "registration_endpoint")),
        ("client", (
            "registration_mode", "client_id", "configured_redirect_uri",
            "registered_redirect_uris", "token_auth_method", "selected_scopes",
            "recipient_profile", "planned_excerpt_limit",
        ), ("published_cimd",)),
    ):
        if not _exact_fields(obj.get(key), required, optional):
            return False
    cimd = obj["client"].get("published_cimd")
    if "published_cimd" in obj["client"] and not _exact_fields(
        cimd, ("client_id", "redirect_uris"),
        ("token_endpoint_auth_methods_supported", "token_endpoint_auth_method", "jwks_uri"),
    ):
        return False
    # Field names alone do not make a string safe. The operator must copy
    # only public fields, not hide secrets in a permitted string value. There
    # are no supported credential, raw-header or token fields; values are
    # never echoed or serialized into a runtime configuration.
    return True


def audit(plan):
    result = {
        "static_status": "public_metadata_projection_invalid",
        "issues": [],
        "actual_host": "not_checked",
        "input_kind": "not_provided_or_invalid",
        "network_requests": 0,
        "runtime_gates": {x: "not_verified" for x in RUNTIME_GATES},
    }
    if not _public_fields_only(plan):
        result["issues"] = ["unexpected_or_missing_public_fields"]
        return result

    issues = result["issues"]

    def require(condition, issue):
        if not condition:
            issues.append(issue)

    require(plan["profile"] == PROFILE, "choose_exact_reviewed_profile")
    kind_recognized = plan["case_kind"] in ("fictional_fixture", "operator_public_projection")
    require(kind_recognized, "declare_fixture_or_operator_projection")
    if kind_recognized:
        result["input_kind"] = plan["case_kind"]
    host = plan["selected_host"]
    require(host in ("chatgpt", "claude"), "select_exactly_one_supported_host")
    resource, issuer = _https(plan["resource"]), _https(plan["issuer"])
    require(bool(resource and resource.path == "/mcp"), "canonical_https_mcp_on_standard_port")
    require(bool(issuer), "explicit_https_issuer")
    # Reserved test domains remain usable only in marked synthetic examples.
    if plan["case_kind"] == "operator_public_projection":
        require(all(p and not p.hostname.endswith((".invalid", ".test", ".example"))
                    and not any(p.hostname == name or p.hostname.endswith("." + name)
                                for name in ("example.com", "example.net", "example.org"))
                    for p in (resource, issuer)), "placeholder_is_not_actual_operator_projection")
    metadata = _https(plan["metadata_url"])
    require(bool(_matching_origin(resource, metadata) and metadata.path in (
        "/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/mcp"
    )), "protected_metadata_public_same_resource_origin")
    rm = plan["resource_metadata"]
    require(rm["resource"] == plan["resource"], "protected_resource_exact_audience")
    require(rm["authorization_servers"] == [plan["issuer"]], "single_explicit_authorization_server")
    require(rm["scopes_supported"] == [SCOPE], "protected_resource_read_only_scope")
    ch = plan["challenge"]
    require(type(ch["status"]) is int and ch["status"] == 401 and ch["scheme"] == "Bearer",
            "anonymous_mcp_challenge_must_be_bearer_401")
    require(ch["resource_metadata"] == plan["metadata_url"], "challenge_discovery_url_exact")
    require(ch["scope"] == [SCOPE], "challenge_read_only_scope")

    am = plan["issuer_metadata"]
    require(am["issuer"] == plan["issuer"], "authorization_metadata_issuer_exact")
    for field in ("authorization_endpoint", "token_endpoint", "introspection_endpoint"):
        p = _https(am[field])
        # A narrower pinned-authority profile, not an RFC requirement on every endpoint.
        require(_matching_origin(issuer, p), field + "_pinned_same_issuer_origin")
    for field, required in (
        ("response_types_supported", "code"),
        ("grant_types_supported", "authorization_code"),
        ("code_challenge_methods_supported", "S256"),
        ("scopes_supported", SCOPE),
        ("introspection_endpoint_auth_methods_supported", "client_secret_basic"),
    ):
        require(_list(am[field]) and required in am[field], field + "_required_value_missing")
    methods = am["token_endpoint_auth_methods_supported"]
    require(_list(methods), "token_endpoint_auth_methods_explicit")
    for field in ("authorization_response_iss_parameter_supported",
                  "client_id_metadata_document_supported"):
        require(field not in am or type(am[field]) is bool, field + "_must_be_boolean")
    if "registration_endpoint" in am:
        require(_matching_origin(issuer, _https(am["registration_endpoint"])),
                "registration_endpoint_pinned_same_issuer_origin")

    client = plan["client"]
    mode, cid, method = (client["registration_mode"], client["client_id"],
                         client["token_auth_method"])
    require(mode in ("provided", "cimd", "dcr"), "choose_registration_mode")
    require(_label(cid), "exact_registered_client_id")
    require(method in METHODS and _list(methods) and method in methods,
            "selected_client_auth_method_not_supported")
    redirect = client["configured_redirect_uri"]
    require(bool(_https(redirect)), "manual_copy_of_exact_https_callback_required")
    require(client["registered_redirect_uris"] == [redirect], "registered_single_exact_callback")
    require(client["selected_scopes"] == [SCOPE], "client_request_read_only_scope")
    require(client["recipient_profile"] == "recipient-bound-v1", "recipient_bound_profile_required")
    require(type(client["planned_excerpt_limit"]) is int and client["planned_excerpt_limit"] == 2,
            "exactly_two_excerpts_for_first_pilot")

    identified = am.get("authorization_response_iss_parameter_supported") is True
    callback_match = None
    if host == "chatgpt":
        # Applies to a *new* first pilot. Old published connections that retain
        # the stable redirect are outside this intentionally narrow contract.
        if identified:
            require(redirect == OPENAI_ORIGIN + "/connector_platform_oauth_redirect",
                    "chatgpt_new_stable_callback_requires_exact_issuer_mode")
        elif isinstance(redirect, str):
            callback_match = re.fullmatch(OPENAI_ORIGIN.replace(".", r"\.")
                                          + r"/connector/oauth/(" + CALLBACK_SEG + ")", redirect)
            require(bool(callback_match), "chatgpt_callback_specific_redirect_required")
        else:
            require(False, "chatgpt_callback_specific_redirect_required")
    elif host == "claude" and mode == "provided":
        require(redirect == CLAUDE_REDIRECT, "claude_own_client_callback_exact")

    if mode == "dcr":
        require(_matching_origin(issuer, _https(am.get("registration_endpoint"))),
                "dcr_needs_reviewed_registration_endpoint")
        # The client still must be exactly registered and recipient-attested;
        # an advertised endpoint is not permission for open registration.
    if mode == "cimd":
        require(am.get("client_id_metadata_document_supported") is True,
                "issuer_must_advertise_cimd")
        require(bool(_https(cid)), "cimd_client_id_must_be_https_document")
        if host == "chatgpt":
            require(method in ("none", "private_key_jwt"), "chatgpt_cimd_auth_method")
            expected_id = (
                OPENAI_ORIGIN + "/oauth/client.json" if identified else
                (OPENAI_ORIGIN + "/oauth/" + callback_match.group(1) + "/client.json"
                 if callback_match else None)
            )
            require(cid == expected_id, "chatgpt_cimd_matches_callback_mode")
        cimd = client.get("published_cimd")
        require(isinstance(cimd, dict), "copy_reviewed_public_cimd_metadata")
        if isinstance(cimd, dict):
            require(cimd["client_id"] == cid, "cimd_document_client_id_matches")
            require(_list(cimd["redirect_uris"]) and redirect in cimd["redirect_uris"],
                    "cimd_document_lists_exact_callback")
            if "token_endpoint_auth_methods_supported" in cimd:
                advertised = cimd["token_endpoint_auth_methods_supported"]
                require(_list(advertised) and method in advertised,
                        "selected_method_in_client_and_issuer_intersection")
            else:
                require(cimd.get("token_endpoint_auth_method") == method,
                        "selected_method_in_legacy_client_metadata")
            if method == "private_key_jwt":
                require(bool(_matching_origin(_https(cid), _https(cimd.get("jwks_uri")))),
                        "signed_cimd_jwks_pinned_to_document_origin")
    else:
        require("published_cimd" not in client, "non_cimd_profile_has_no_cimd_projection")

    result["static_status"] = (
        "static_profile_incomplete_or_mismatched" if issues else
        "static_profile_consistent_not_connected"
    )
    return result


def _unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate")
        out[key] = value
    return out


def _invalid_constant(_constant):
    raise ValueError("invalid constant")


def read_projected_file(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("regular local projection file required")
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("oversize")
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique,
                      parse_constant=_invalid_constant)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-projection", help="explicit curated local JSON; no OAuth secrets")
    args = parser.parse_args()
    if not args.public_projection:
        result = audit(None)
        result["static_status"] = "not_configured"
    else:
        try:
            result = audit(read_projected_file(args.public_projection))
        except (OSError, ValueError, UnicodeError, RecursionError):
            result = audit(None)
            result["issues"] = ["unreadable_oversize_or_invalid_projection"]
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    if result["static_status"] == "static_profile_consistent_not_connected":
        return 0
    return 2 if result["static_status"] in (
        "not_configured", "public_metadata_projection_invalid"
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
