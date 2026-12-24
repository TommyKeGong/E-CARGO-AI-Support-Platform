# MRDescriptor1: advertise already-enforced OAuth scopes in protected tool descriptors

**Why:** the [OpenAI official authentication instructions](https://developers.openai.com/plugins/build/auth)
(section on triggering auth UI) specify per-tool security declarations along with
protected-resource metadata; this is a distinct interface concern from
authorization itself. The actual previous adapter advertised only read-only
annotations and input/output schemas, without an OAuth security declaration.
The installed official Python MCP 2.4.1 decorator accepts `meta`. The new
protected-tool descriptors use `_meta.securitySchemes` with OAuth2 and
exactly the SDK's existing `auth.required_scopes`. Both normal and optional
location search, and fetch, use it. The tool implementation, schema, authorization
middleware, receipt policy, scope, issuer, lookup, SQL, and stdio configuration
are unchanged. No mixed/noauth tool or new unauthenticated discovery path is added.
This is not a full tool-level login/challenge implementation: the existing
protected transport continues to send HTTP401/403 before an unauthorized tool
runs. It is an already-required OAuth metadata declaration, not proof that
ChatGPT has actually displayed a linking UI.

## Actual before/after

The same runner was executed before any source change (base 158b4fa) and
after it in a new dedicated Linux Python 3.12.16 environment with MCP 2.4.1.
The first baseline attempt stopped in optional-descriptor import because the
isolated venv had no SQLAlchemy. The repository's exact SQLAlchemy 2.1.10 and
pgvector 0.5.1 Python dependencies were installed from official PyPI only
into that venv; pip check passed. No PG process/database created. Frozen
baseline then completed; the tool change was made, then the independent
candidate execution completed. Actual stdout metadata-only receipts:

- [before.json](before.json) SHA-256 `88cab86d46ed87d9d0a0e3a551bbb61de0de9268aeb680afa0165d81e3dcee72`
- [after.json](after.json) SHA-256 `990703bce55efa04b40360e4f5acfa6fe9132a82576d692e359afeffd359c685`
- [comparison.json](comparison.json), recomputed from the preceding receipts (not new runtime calls).

Both runs made 24 exact tool calls, six genuine SDK sessions:
2 actual local stdio subprocesses (legacy/current), 2 protected SDK ASGI
sessions (legacy/current), and 2 protected sessions exercising the optional
location-descriptor branch (legacy/current, deliberately no-op location stub,
not a native SQL location test). Actual protocol revisions 2025-11-25 and
2026-07-28. All six baseline and candidate canonical descriptor hashes
after removing only the new declaration, and complete tool-result hashes,
matched per corresponding session. Both stdio receipts were fully equal.
Protected sessions all returned unchanged anonymous 401, lack-of-scope 403,
withdrawn token 401 and protected-resource discovery 200. Before, no
`securitySchemes`; after, both protected tool descriptors advertised
`oauth2` with `evidence:read` only. No network-serving listener, real
issuer, external request during tests, actual host, model or real document.

Use an isolated source checkout with the exact
[dependency freeze](dependency-freeze-linux-py312.txt) to reproduce:

```sh
python -m venv /new/isolated/venv
/new/isolated/venv/bin/python -m pip --isolated install --index-url https://pypi.org/simple --only-binary=:all: -r evaluation/mcp_tool_auth_descriptor/dependency-freeze-linux-py312.txt
/new/isolated/venv/bin/python -m pip check
PYTHONPATH=backend /new/isolated/venv/bin/python -B evaluation/mcp_tool_auth_descriptor/run.py --expect candidate
python -I -B evaluation/mcp_tool_auth_descriptor/compare.py
```

For an actual baseline re-run, use this exact reviewed test runner, frozen
synthetic sample and dependencies in a separate clean checkout of
`158b4fa236353a18c6cd8638a86dd2a1203bb5d6`, with `--expect before`
and its source backend. Do not overwrite recorded results or reinterpret
the current source as the older baseline.

The previously released 73cf201 trial/operator wheels are retained unchanged.
This source revision does not silently change those signed-off snapshots or
retroactively inherit their test receipts. The user may still run the existing
local trial; real hosted OAuth, identity, HTTPS, client selection, source
transfer and authentic model-level use remain separately unverified. The
SOAK2 runtime, if rebuilt exactly, is the independent earlier 73cf201
operator wheel, **not** this source change.
