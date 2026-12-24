# Private cross-SDK wire compatibility fixture

Only two fictional (not real scholarly) passages. No database or encoder is
required. This exercises the actual protected MCP protocol adapter. It is not
a hosted provider test and never invokes a model. No user credentials or external
endpoint can be supplied. Each Python run creates its own loopback resource
and ephemeral signer/access token, passes the token to Node in stdin only,
and shuts down the test listener. Child environment contains only PATH and
locale, Node client transport fetch refuses another origin/redirect.

Use the dedicated Python project MCP SQL/test environment (MCP 2.4.1; includes
cryptography, PyJWT, HTTPX2 and uvicorn). Node v24.24.0 / npm 11.21.3 were used.
From this test directory install the exact official SDKs via the lockfile:

```sh
npm ci --ignore-scripts --no-audit --no-fund
```

The historical SDK is an alias of the official 1.17.4 package, **only** for
isolated backward-compatibility testing. Do not use it as a production dependency.
The lockfile was checked to contain only public official npm registry URLs and
package integrity values; no credentials. The packages were installed without
lifecycle scripts. Then from the repository root, in the Python environment:

```sh
for flavor in legacy v1 v2; do
  PYTHONPATH=backend python evaluation/mcp_host_compat/run.py --sdk "$flavor" \
    --receipt "evaluation/mcp_host_compat/observed-$flavor.json"
done
```

Each run independently checks five tool calls under the real protected
Streamable HTTP adapter: search, fetch, unavailable DOI, inaccessible known ID,
unknown ID. It also checks tool list schemas/annotations, old/new protocol
negotiation, anonymous 401, and OAuth protected-resource metadata 200. This
tests matching structured results and JSON text fallback. Actual commercial
AI host login, actual model invocation, answer quality or real citations are
not tested. See [host matrix](../../docs/mcp-host-compatibility.md).
