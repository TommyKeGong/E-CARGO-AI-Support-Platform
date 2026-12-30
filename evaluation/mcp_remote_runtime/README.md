**December 30 reconciliation update:** see the independently rebuilt [native qualification report](NATIVE_REQUALIFICATION_REPORT.md) and its observed receipt. The historical section below is preserved as the original candidate evidence.

# Remote pilot runtime — local verification, 2026-12-24

Base: `b01991bf9cc605e559b7c139715a72633c1fdc4d` (the previous dual-user fixed-callback TLS rehearsal). Development isolated on `work/mcp-remote-pilot-20261224`. No external MCP hostname, real auth provider, real user account, model, database or tunnel was used.

Python 3.12.16 in an isolated virtualenv with the existing `evaluation/mcp_managed_runtime/dependency-freeze-linux-py312.txt`, official MCP SDK 2.4.1. Test-only pytest 9.2.0, Ruff 0.17.8. Packages downloaded from PyPI with the environment CA; no TLS verification bypass, source material or model download.

## Reproduce

```sh
PYTHONPATH=backend:evaluation/mcp_managed_runtime python -B -m unittest discover -s evaluation/mcp_remote_runtime -v
PYTHONPATH=backend python -B -m pytest -q -p no:cacheprovider backend/tests_mcp
PYTHONPATH=backend:evaluation/mcp_managed_runtime python -B -m unittest discover -s evaluation/mcp_managed_runtime -p test_config.py -v
ruff check backend/app/evidence/managed_runtime.py backend/app/evidence/recipient_access.py backend/app/evidence/remote_pilot_runtime.py evaluation/mcp_remote_runtime/test_remote.py
git diff --check
```

For loopback tests, test subprocesses must not use the environment's HTTP/SOCKS proxy. The initial full MCP run had 121 passes and three proxy-dependency failures; after removing upper/lower-case HTTP_PROXY, HTTPS_PROXY and ALL_PROXY only in the test child process, 124 passed (+27 subtests), two warnings about absent pytest-asyncio configuration. No proxy settings were altered globally. Earlier new-test failure was a mistaken expected URL string replacement, corrected before final run.

| Check | Result | Boundary |
| --- | --- | --- |
| Remote pilot focused unittest | 7 passed | Real TLS loopback listener + SDK server, mock introspection authority, synthetic memory store, operator fixture files, SQL compiled against PostgreSQL dialect; no native database or actual remote OAuth |
| Existing MCP regression | 124 passed, 27 subtests | Existing synthetic suite; no real commercial host |
| Existing managed config suite | 7 passed | Configuration/key/DSN validation only |
| Changed Python lint and whitespace | Passed | Not a whole-repository lint gate |

The new HTTPS origin adapter emits the canonical public resource in the real SDK's resource metadata and bearer challenge, not the loopback listener. Wrong Host, false forwarded host, wrong Origin and unavailable paths deny without invoking introspection; independent ASGI tests reject a non-loopback peer, HTTP transport and duplicate sensitive headers. The authorized fictional passage can be searched/fetched, wrong token audience or current reader withdrawal denies. The separate SQL test asserts the two evidence IDs appear as a bound filter along with the existing recipient-grant condition for ordinary, DOI-scoped and direct-ID reads. The mock SQL and memory-backed real socket tests are separate: they do not establish actual integrated database execution. The startup glue is asserted with mock preparation, and config validates actual temporary TLS files. No test credentials or certs are persisted.

**Decision:** source candidate only, not an installable wheel or a deployment. Next: actual gateway/issuer selection, dedicated native PostgreSQL two-excerpt test with real SQL, then approved host sign-in and live checks. The new one-reader limit is intentional for the first pilot, not a claim of multi-user readiness.
