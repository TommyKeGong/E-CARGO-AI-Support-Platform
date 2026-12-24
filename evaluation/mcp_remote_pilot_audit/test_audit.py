"""Static offline review only. All authority documents below are fictional."""

from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parents[1] / "scripts" / "audit_mcp_remote_pilot.py"
SPEC = importlib.util.spec_from_file_location("audit_mcp_remote_pilot", SCRIPT)
audit_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit_module)


def fixture():
    return json.loads((HERE / "fictional-new-chatgpt.json").read_text(encoding="utf-8"))


def replace(obj, path, value):
    node = obj
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value


def valid_specific_callback():
    p = fixture()
    p["issuer_metadata"]["authorization_response_iss_parameter_supported"] = False
    client = p["client"]
    client["client_id"] = "https://chatgpt.com/oauth/fictional_connection/client.json"
    client["configured_redirect_uri"] = "https://chatgpt.com/connector/oauth/fictional_connection"
    client["registered_redirect_uris"] = [client["configured_redirect_uri"]]
    client["published_cimd"]["client_id"] = client["client_id"]
    client["published_cimd"]["redirect_uris"] = [client["configured_redirect_uri"]]
    return p


def valid_claude_provided():
    p = fixture()
    p["selected_host"] = "claude"
    client = p["client"]
    client.pop("published_cimd")
    client.update(
        registration_mode="provided",
        client_id="fictional-approved-client",
        configured_redirect_uri=audit_module.CLAUDE_REDIRECT,
        registered_redirect_uris=[audit_module.CLAUDE_REDIRECT],
        token_auth_method="client_secret_basic",
    )
    return p


class StaticRemoteProfile(unittest.TestCase):
    def consistent(self, p):
        with patch("socket.socket", side_effect=AssertionError("no sockets allowed")):
            r = audit_module.audit(p)
        self.assertEqual("static_profile_consistent_not_connected", r["static_status"])
        self.assertEqual([], r["issues"])
        self.assertEqual(0, r["network_requests"])
        self.assertEqual("not_checked", r["actual_host"])
        self.assertEqual({"not_verified"}, set(r["runtime_gates"].values()))
        return r

    def rejected(self, p, issue):
        r = audit_module.audit(p)
        self.assertNotEqual("static_profile_consistent_not_connected", r["static_status"])
        self.assertIn(issue, r["issues"])
        self.assertEqual({"not_verified"}, set(r["runtime_gates"].values()))
        return r

    def test_supported_synthetic_new_host_profiles(self):
        p = fixture()
        self.consistent(p)
        # Published list methods are capabilities; singular value is a preference,
        # not the only allowed method when an intersection is explicitly advertised.
        public_client = copy.deepcopy(p)
        public_client["client"]["token_auth_method"] = "none"
        self.consistent(public_client)
        legacy_client = copy.deepcopy(p)
        legacy_client["client"]["published_cimd"].pop("token_endpoint_auth_methods_supported")
        self.consistent(legacy_client)
        self.consistent(valid_specific_callback())
        self.consistent(valid_claude_provided())
        dcr = valid_claude_provided()
        dcr["client"]["registration_mode"] = "dcr"
        self.consistent(dcr)
        root = fixture()
        url = "https://mcp.example.invalid/.well-known/oauth-protected-resource"
        root["metadata_url"] = url
        root["challenge"]["resource_metadata"] = url
        self.consistent(root)

    def test_reject_mismatched_exact_resource_authority_and_challenge(self):
        rows = [
            (("resource",), "http://mcp.example.invalid/mcp", "canonical_https_mcp_on_standard_port"),
            (("resource",), "https://mcp.example.invalid:8443/mcp", "canonical_https_mcp_on_standard_port"),
            (("resource",), "https://mcp.example.invalid/mcp/", "canonical_https_mcp_on_standard_port"),
            (("resource",), "https://127.0.0.1/mcp", "canonical_https_mcp_on_standard_port"),
            (("resource",), "https://user:secret@mcp.example.invalid/mcp",
             "canonical_https_mcp_on_standard_port"),
            (("resource",), "https://mcp.example.invalid/mcp?x=y", "canonical_https_mcp_on_standard_port"),
            (("case_kind",), "operator_public_projection", "placeholder_is_not_actual_operator_projection"),
            (("resource_metadata","resource"), "https://mcp.example.invalid", "protected_resource_exact_audience"),
            (("resource_metadata","authorization_servers"), ["https://issuer.example.invalid/tenant",
             "https://other.example.invalid"], "single_explicit_authorization_server"),
            (("resource_metadata","scopes_supported"), ["evidence:read","evidence:write"],
             "protected_resource_read_only_scope"),
            (("resource_metadata","scopes_supported"), ["evidence:read","offline_access"],
             "protected_resource_read_only_scope"),
            (("metadata_url",), "https://elsewhere.example.invalid/.well-known/oauth-protected-resource",
             "protected_metadata_public_same_resource_origin"),
            (("challenge","status"), 302, "anonymous_mcp_challenge_must_be_bearer_401"),
            (("challenge","scheme"), "Basic", "anonymous_mcp_challenge_must_be_bearer_401"),
            (("challenge","resource_metadata"), "https://mcp.example.invalid/wrong",
             "challenge_discovery_url_exact"),
            (("challenge","scope"), ["evidence:write"], "challenge_read_only_scope"),
            (("issuer_metadata","issuer"), "https://issuer.example.invalid/tenant/",
             "authorization_metadata_issuer_exact"),
        ]
        for path, value, issue in rows:
            with self.subTest(path=path, issue=issue):
                p = fixture()
                replace(p, path, value)
                self.rejected(p, issue)

    def test_reject_missing_or_mismatched_issuer_capabilities(self):
        rows = [
            (("issuer_metadata","authorization_endpoint"), "https://other.example.invalid/authorize",
             "authorization_endpoint_pinned_same_issuer_origin"),
            (("issuer_metadata","token_endpoint"), "https://issuer.example.invalid:443/token",
             "token_endpoint_pinned_same_issuer_origin"),
            (("issuer_metadata","introspection_endpoint"), "http://issuer.example.invalid/introspect",
             "introspection_endpoint_pinned_same_issuer_origin"),
            (("issuer_metadata","response_types_supported"), ["token"],
             "response_types_supported_required_value_missing"),
            (("issuer_metadata","grant_types_supported"), ["client_credentials"],
             "grant_types_supported_required_value_missing"),
            (("issuer_metadata","code_challenge_methods_supported"), ["plain"],
             "code_challenge_methods_supported_required_value_missing"),
            (("issuer_metadata","introspection_endpoint_auth_methods_supported"), ["none"],
             "introspection_endpoint_auth_methods_supported_required_value_missing"),
            (("issuer_metadata","scopes_supported"), ["profile"], "scopes_supported_required_value_missing"),
            (("issuer_metadata","token_endpoint_auth_methods_supported"), ["none"],
             "selected_client_auth_method_not_supported"),
            (("issuer_metadata","authorization_response_iss_parameter_supported"), "true",
             "authorization_response_iss_parameter_supported_must_be_boolean"),
            (("issuer_metadata","client_id_metadata_document_supported"), False,
             "issuer_must_advertise_cimd"),
        ]
        for path, value, issue in rows:
            with self.subTest(path=path):
                p = fixture()
                replace(p, path, value)
                self.rejected(p, issue)

    def test_reject_client_profile_and_registration_mismatch(self):
        rows = [
            (("selected_host",), "any", "select_exactly_one_supported_host"),
            (("client","registration_mode"), "api_key", "choose_registration_mode"),
            (("client","client_id"), "*", "exact_registered_client_id"),
            (("client","token_auth_method"), "client_secret_basic", "chatgpt_cimd_auth_method"),
            (("client","registered_redirect_uris"), ["https://chatgpt.com/*"],
             "registered_single_exact_callback"),
            (("client","configured_redirect_uri"), "https://chatgpt.com/connector/oauth/other",
             "chatgpt_new_stable_callback_requires_exact_issuer_mode"),
            (("client","selected_scopes"), ["evidence:read","evidence:write"],
             "client_request_read_only_scope"),
            (("client","recipient_profile"), "principal-only", "recipient_bound_profile_required"),
            (("client","planned_excerpt_limit"), 3, "exactly_two_excerpts_for_first_pilot"),
            (("client","published_cimd","client_id"), "https://chatgpt.com/oauth/different/client.json",
             "cimd_document_client_id_matches"),
            (("client","published_cimd","redirect_uris"), ["https://chatgpt.com/connector/oauth/other"],
             "cimd_document_lists_exact_callback"),
            (("client","published_cimd","token_endpoint_auth_methods_supported"), ["none"],
             "selected_method_in_client_and_issuer_intersection"),
            (("client","published_cimd","jwks_uri"), "https://other.example.invalid/jwks",
             "signed_cimd_jwks_pinned_to_document_origin"),
        ]
        for path, value, issue in rows:
            with self.subTest(path=path):
                p = fixture()
                replace(p, path, value)
                self.rejected(p, issue)
        specific = valid_specific_callback()
        specific["client"]["client_id"] = "https://chatgpt.com/oauth/another/client.json"
        specific["client"]["published_cimd"]["client_id"] = specific["client"]["client_id"]
        self.rejected(specific, "chatgpt_cimd_matches_callback_mode")
        declared = fixture()
        declared["issuer_metadata"]["authorization_response_iss_parameter_supported"] = False
        self.rejected(declared, "chatgpt_callback_specific_redirect_required")
        dcr = valid_claude_provided()
        dcr["client"]["registration_mode"] = "dcr"
        dcr["issuer_metadata"].pop("registration_endpoint")
        self.rejected(dcr, "dcr_needs_reviewed_registration_endpoint")
        claude = valid_claude_provided()
        claude["client"]["configured_redirect_uri"] = "https://claude.ai/wrong"
        claude["client"]["registered_redirect_uris"] = ["https://claude.ai/wrong"]
        self.rejected(claude, "claude_own_client_callback_exact")

    def test_unknown_fields_duplicate_oversize_and_no_output_of_inputs(self):
        p = fixture()
        p["client"]["client_secret"] = "fictional-canary-do-not-print"
        r = self.rejected(p, "unexpected_or_missing_public_fields")
        self.assertNotIn("canary", json.dumps(r))
        runtime_injection = fixture()
        runtime_injection["runtime_gates"] = {"arbitrary": "passed"}
        self.rejected(runtime_injection, "unexpected_or_missing_public_fields")
        with tempfile.TemporaryDirectory(prefix="mcp-review-fixture-") as folder:
            f = Path(folder) / "malformed.json"
            for data in (
                b'{"profile":"duplicate","profile":"fictional-canary-do-not-print"}',
                b'{' + b' ' * audit_module.MAX_BYTES + b'}',
                b'{"not_a_json_constant": NaN}',
                b'\xff\xfe'
            ):
                f.write_bytes(data)
                process = subprocess.run(
                    [sys.executable, "-I", "-B", str(SCRIPT), "--public-projection", str(f)],
                    capture_output=True, text=True, timeout=15,
                )
                self.assertEqual(2, process.returncode)
                self.assertNotIn("canary", process.stdout + process.stderr)
                self.assertEqual("unreadable_oversize_or_invalid_projection",
                                 json.loads(process.stdout)["issues"][0])

    def test_actual_cli_local_only_summary(self):
        no_input = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT)],
                                  capture_output=True, text=True, timeout=15)
        self.assertEqual(2, no_input.returncode)
        self.assertEqual("not_configured", json.loads(no_input.stdout)["static_status"])
        p = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), "--public-projection",
                            str(HERE / "fictional-new-chatgpt.json")],
                           capture_output=True, text=True, timeout=15)
        self.assertEqual(0, p.returncode, p.stderr)
        self.assertEqual(self.consistent(fixture()), json.loads(p.stdout))
        self.assertNotIn("example.invalid", p.stdout)
        self.assertNotIn("chatgpt.com", p.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
