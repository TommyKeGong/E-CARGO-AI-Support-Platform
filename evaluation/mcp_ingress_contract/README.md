# MRIngress: optional, unintegrated external canonical ingress contract

This is an engineering-only future option, **not enabled, listening, deployed, verified
on a public URL or connectable by a commercial host**. Existing loopback and
local HTTPS runtime settings are unchanged. N2 already tested local TLS/mTLS;
this task does not repeat it or change a gateway, DNS, certificate, Cloudflare,
IdP, browser, production app or existing service. No native PG or licensed
evidence is used here.

Official references: [MCP Authorization specification](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization)
defines canonical resource identity and protected resource metadata; [Python SDK
authorization](https://py.sdk.modelcontextprotocol.io/run/authorization/) explains
the resource URL, bearer verification and audience binding; [MCP Streamable HTTP
transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)
requires Origin validation. [Uvicorn settings](https://www.uvicorn.org/settings/)
describes UNIX socket binding and proxy header options.

## Explicit configuration only

```json
{
  "profile": "owner-only-uds-v1",
  "canonical_resource": "https://mcp.example.invalid/mcp",
  "private_socket": "/run/example-mcp/mcp.sock",
  "dedicated_service_uid": 12345
}
```

The DNS name and uid above are examples, not real infrastructure. The separate
canonical HTTPS URL is the exact SDK resource identity, token audience and
metadata origin even when an explicitly authorized gateway reaches the backend
over a local Unix-domain socket. No forwarded headers define identity; the gateway
must preserve exactly the approved Host and optional allowable Origin and strip
all Forwarded and X-Forwarded-* headers. The wrapper rejects them instead of
rewriting them. OAuth issuer, key/registry, scopes, evidence grants and revocation
must still use the existing candidate service and SDK; this module adds no auth
issuer or alternative token verification.

The proposed POSIX operator model requires a non-root **dedicated service UID**
used only for the backend and the specifically authorized gateway service. Filesystem
DAC restricts the pathname to that service account, with exact 0700 parent and 0600
socket. The deployment team must provision the directory in a protected parent,
isolate the service account and ensure no unrelated process shares it; this does
not establish isolation between processes sharing the UID, or against root. A
different-UID gateway, Windows, systemd socket activation, container UID mapping
and cross-host gateways are not implemented or qualified. Use standard reviewed
mTLS or appropriate OS-managed ACLs if such a deployment is required, rather than
weakening this profile. A label, local TCP bind, header, or configuration assertion
alone is not proof of gateway authentication.

`prepare_candidate` validates explicit configuration and requires the actual
private socket bind before yielding a candidate app and listener. It does not start
an ASGI server. Future integration must hand **only** that listener to its supervised
ASGI runtime, disable proxy header handling, verify no alternate listeners exist,
and use audited gateway TLS/identity configuration. `candidate_app` is a
factory for in-process contract verification, not an independent deployment
entry. Existing runtime integration, real native PG, actual dedicated gateway UID
isolation, externally trusted TLS, DNS, OAuth issuer and commercial host acceptance
remain unvalidated.

Run from isolated repo root:

```sh
PYTHONPATH=backend ../.venv/bin/python -B -m pytest -p no:cacheprovider -q -rs evaluation/mcp_ingress_contract/test_contract.py
```

The installed SDK was actually invoked in process: reserved canonical HTTPS
metadata and anonymous 401 challenge agree, incorrect Host/Origin and forwarded
headers rejected. The protected evidence repository was empty synthetic storage.
The actual Unix bind/connect acceptance test was attempted but denied by this
sandbox (EPERM), so local private socket transport is **not empirically qualified**.
The incomplete configuration tests do not open any network listener.
