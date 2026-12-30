# MRPreflight1: offline remote pilot compatibility review

This is **not a new public endpoint** or a login tool. It packages the
private-first-pilot constraints in a standard-library reviewer for curated
public metadata projections. It does not claim OAuth-wide conformance or
support every standards-valid issuer. No network or model is used by the
reviewer, real host is never contacted, and no credentials or deployment
configuration are consumed or produced. All values in the checked example
authority, registration and issuer metadata are fictional.

See [the operator guide](../../docs/mcp-remote-pilot-audit.zh.md) for the
approved next steps and [MRJoin1](../mcp_managed_issuer/RECIPIENT-JOIN.md)
for the still-unintegrated actual SQL and simulated issuer candidate.
This adds no route, DB migration, public listener, auth bypass, or default
configuration to the validated runtime. It is separate from the local stdio
trial and does not configure that trial.

## Actual checks

```sh
python -I -B scripts/audit_mcp_remote_pilot.py
python -I -B scripts/audit_mcp_remote_pilot.py --public-projection evaluation/mcp_remote_pilot_audit/fictional-new-chatgpt.json
python -I -B evaluation/mcp_remote_pilot_audit/test_audit.py
```

No-input returns 2. The fictional profile returns 0 and explicitly
identifies its input as fictional. Six standard-library unittest methods
passed, including 7 mutually consistent fictional variants, 45 static
mismatch subcases, unauthorized additional fields, duplicate/oversize
invalid JSON and successful CLI output with no copied values. The method
selection tests include the OpenAI CIMD plural capability list and legacy
singular preference. Static consistency is deliberately not a runtime pass.

The optional actual integration check requires a clean Python 3.12
environment with the pinned dependencies (the [recorded freeze](dependency-freeze-linux-py312.txt)
is the observed Linux environment, not an OS-wide requirements file):

```sh
python -m venv /path/to/new-venv
/path/to/new-venv/bin/python -m pip --isolated install --index-url https://pypi.org/simple --only-binary=:all: -r evaluation/mcp_remote_pilot_audit/dependency-freeze-linux-py312.txt
/path/to/new-venv/bin/python -m pip check
PYTHONPATH=backend /path/to/new-venv/bin/python -B evaluation/mcp_remote_pilot_audit/test_sdk_projection.py
```

The isolated environment installed official MCP 2.4.1, PyJWT 2.15.1,
cryptography 51.0.1 and dependencies from official PyPI; pip check succeeded.
Actual protected resource ASGI calls through installed SDK (not hand-written
mock resource JSON): RFC9728 metadata GET returned 200, anonymous MCP POST
returned 401 with matching Bearer discovery and scope. Their actual
projections matched the fixed synthetic profile. The authorization-server
and host metadata remained simulated. No listener, PostgreSQL, source
text, host, real IdP, key use, commercial model or external request in the
SDK check. The re-run's raw stdout is [sdk-observed.json](sdk-observed.json).
Every subsequent real deployment/identity/source-rights gate remains
`not_verified` regardless of a consistent file.


## December 30 public-discovery preflight

See [operator readiness and decision gates](../../docs/mcp-remote-operator-readiness.md).
The new script is an explicit, credential-free, bounded HTTPS public
discovery diagnostic, not the previous copied-field audit, issuer login,
or a deployment.

    python -B evaluation/mcp_remote_pilot_audit/test_live_discovery.py

Eleven new tests passed with actual ephemeral localhost TLS, 19 diagnostic
invocations and 34 HTTP receipts; four CLI opt-in/negative controls.
The existing six static audits also passed. No genuine remote HTTPS probe
because the approved test hostname did not resolve and no issuer or
account entitlement is confirmed.
