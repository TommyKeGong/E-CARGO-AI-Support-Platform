"""Offline, provider-specific managed-edge discovery compatibility checker.

Read an operator-prepared redacted receipt only; no network/authentication or
registration. A pass describes static advertised capabilities, never a host
login, host-bound identity, live authorization, or approval of content access.
Does not alter the stricter independent introspection profile.
"""
from __future__ import annotations
import argparse,json,re
from pathlib import Path
from urllib.parse import urlsplit
from probe_mcp_remote_readiness import decode,need,Invalid,strings,challenge,actual_url

PROFILE="managed-cloudflare-edge-discovery-v1"
CF_PATH="/.well-known/cloudflare-access-protected-resource/"
HOST_MODES={"chatgpt":{"dcr","cimd","provided"},"claude":{"dcr","cimd","provided"},"codex":{"dcr","cimd","provided"}}
def check(doc):
    need(isinstance(doc,dict) and set(doc)=={"profile","fixture_only","endpoint","resource_pin","resource_metadata_url","issuer","issuer_metadata_url","resource_metadata","issuer_metadata","anonymous_get","anonymous_post","host","registration_mode","token_auth_method","callback_uri","approved_redirect_uris","static_client_reviewed","account_entitlement_reviewed","host_specific_body_scope_requested"} and doc["profile"]==PROFILE and doc["fixture_only"] is True,"wrong_or_nonfixture_profile")
    ep,resource,rm,iss,am=(doc[k] for k in ("endpoint","resource_pin","resource_metadata_url","issuer","issuer_metadata_url"))
    e=actual_url(ep,True);i=actual_url(iss,True);actual_url(rm,True);actual_url(am,True)
    root="https://"+e.netloc
    need(ep==root+"/mcp" and resource in {ep,root,root+"/"},"noncanonical_endpoint_or_resource_pin")
    need(re.fullmatch(r"https://[a-z0-9-]+\.cloudflareaccess\.com",iss) is not None,"wrong_managed_issuer")
    need(rm in {root+CF_PATH,root+"/.well-known/oauth-protected-resource",root+"/.well-known/oauth-protected-resource/mcp"} and am==iss+"/.well-known/oauth-authorization-server","unapproved_discovery_url")
    for key in ("anonymous_get","anonymous_post"):
        r=doc[key]
        need(isinstance(r,dict) and set(r)=={"status","www_authenticate"} and type(r["status"]) is int and r["status"]==401,"anonymous_request_not_401")
        fields=challenge(r["www_authenticate"])
        need(fields.get("resource_metadata")==rm,"challenge_metadata_pin_mismatch")
    r,a=doc["resource_metadata"],doc["issuer_metadata"]
    need(isinstance(r,dict) and r.get("resource")==resource and r.get("authorization_servers")==[iss],"resource_issuer_metadata_pin_mismatch")
    need(isinstance(a,dict) and a.get("issuer")==iss,"issuer_metadata_pin_mismatch")
    for key,suffix in (("authorization_endpoint","authorization"),("token_endpoint","token")):
        need(a.get(key)==iss+"/cdn-cgi/access/oauth/"+suffix,"noncanonical_managed_endpoint")
    def has(k,v):
        return strings(a.get(k)) and v in a[k]
    need(has("response_types_supported","code") and has("grant_types_supported","authorization_code") and has("code_challenge_methods_supported","S256"),"code_or_s256_not_advertised")
    host,mode,method=doc["host"],doc["registration_mode"],doc["token_auth_method"]
    need(isinstance(host,str) and host in HOST_MODES and isinstance(mode,str) and mode in HOST_MODES[host],"unsupported_host_or_registration")
    need(isinstance(method,str) and method in {"none","private_key_jwt","client_secret_basic","client_secret_post"} and has("token_endpoint_auth_methods_supported",method),"token_auth_method_not_advertised")
    if host=="chatgpt":need(method in {"none","private_key_jwt"},"chatgpt_method_not_supported")
    if mode=="dcr":need(a.get("registration_endpoint")==iss+"/cdn-cgi/access/oauth/registration","exact_dcr_not_advertised")
    elif mode=="cimd":need(a.get("client_id_metadata_document_supported") is True and method in {"none","private_key_jwt"},"cimd_not_advertised")
    else:need(doc["static_client_reviewed"] is True,"static_client_not_reviewed")
    callback=doc["callback_uri"]
    need(isinstance(callback,str) and strings(doc["approved_redirect_uris"]) and callback in doc["approved_redirect_uris"],"exact_callback_not_approved")
    if host=="chatgpt":
        stable="https://chatgpt.com/connector_platform_oauth_redirect"
        specific=re.fullmatch(r"https://chatgpt\.com/connector/oauth/[A-Za-z0-9_-]{1,128}",callback)
        need(bool(specific) or (callback==stable and a.get("authorization_response_iss_parameter_supported") is True),"chatgpt_callback_requires_exact_id_or_issuer_support")
    elif host=="claude":
        need(callback=="https://claude.ai/api/mcp/auth_callback","claude_callback_unreviewed")
    else:
        need(re.fullmatch(r"http://(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?/callback(?:/[A-Za-z0-9_-]{1,128})?",callback) is not None,"codex_callback_unreviewed")
    need(type(doc["account_entitlement_reviewed"]) is bool and type(doc["host_specific_body_scope_requested"]) is bool and type(doc["static_client_reviewed"]) is bool,"invalid_review_flags")
    need(not doc["host_specific_body_scope_requested"],"managed_edge_assertion_does_not_prove_external_host_identity")
    return {"profile":PROFILE,"fixture_static_metadata_ready":True,"host":host,"registration_mode":mode,"root_resource_metadata":resource!=ep,"account_entitlement_reviewed":doc["account_entitlement_reviewed"],"evidence_read_oauth_scope_advertised":strings(a.get("scopes_supported")) and "evidence:read" in a["scopes_supported"],"refresh_advertised":has("grant_types_supported","refresh_token"),"rfc9207_advertised":a.get("authorization_response_iss_parameter_supported") is True,"cimd_advertised":a.get("client_id_metadata_document_supported") is True,"public_network_checked":False,"actual_host_entitlement_verified":False,"real_oauth_flow_verified":False,"external_host_identity_verified":False,"content_access_authorized":False}
def main():
    p=argparse.ArgumentParser(allow_abbrev=False);p.add_argument("--fixture",required=True,type=Path);a=p.parse_args()
    try:
        if a.fixture.stat().st_size>64*1024:raise Invalid("fixture_too_large")
        r=check(decode(a.fixture.read_bytes()))
    except (Invalid,ValueError,OSError,TypeError,KeyError):
        print(json.dumps({"fixture_static_metadata_ready":False,"reason":"invalid_or_unreviewed_compatibility_metadata","actual_host_entitlement_verified":False,"content_access_authorized":False}));return 2
    print(json.dumps(r,sort_keys=True));return 0
if __name__=="__main__":raise SystemExit(main())
