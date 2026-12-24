# Fixed callback / issuer identification / read-only tool integration

This experiment closes one narrowly scoped gap between the prior [OAuth flow](../mcp_oauth_flow/run.py) (one registration, issuer-hash callback, no advertised RFC 9207 support) and [descriptor experiment](../mcp_tool_auth_descriptor/README.md) (signed fixture bearer, no live OAuth exchange): a complete **synthetic** S256 flow through real HTTPS loopback listeners followed by BOTH current and earlier MCP tool-list handshakes.

- SDK 2.4.1, Windows CPython 3.12.14. No external requests, databases, models or real accounts. Test-only issuer extends the existing fixture; the resource uses the current protected adapter and MemoryRepository. Production authentication code and managed wheels were not changed.
- A temporary CA and IP-SAN certificate were created for the actual issuer and resource listeners on 127.0.0.1; the HTTP callback listener is SDK-managed and also loopback-only. Default trust refused the private CA; configured TLS uses the temporary CA without disabling hostname validation.
- Both explicitly configured test registrations point to the same fixed callback. Issuer discovery declares authorization-response issuer identification and S256. The SDK requires explicit opt-in to a fixed path; we used only this known, locally generated issuer and checked exact metadata and actual authorization/token-request resource and registered callback. There is no trust bypass of any real issuer.
- Tested consent denial, absent issuer on both successful and denied redirects, incorrect issuer on both successful and denied redirects, wrong unregistered callback, valid consent, scopes, other-reader/unknown-ID rejection, exact fetched text, both handshake styles, token withdrawal and continued access for the unaffected user. The returned issuer of all fixture consent redirects was checked before deliberately simulating the invalid variants in the test client.

## Observed

Two independent complete runs created fresh certificates, keys, listener ports and authorizations. Their redacted JSON receipts were byte-identical. Per run: two accepted code exchanges, all five invalid/denied callback variations rejected without code exchange, 19 discovery HTTP responses observed, 5 official SDK sessions, 25 actual tool calls. The legacy initialize flow negotiated 2025-11-25; the modern discovery flow negotiated 2026-07-28. Both tools declare read-only `evidence:read` in their OAuth metadata, and search/fetch responses match the fixed allowed fixtures. Unknown and other-reader IDs return equal error content; other-reader keyword search has no results. A revoked token was refused using both the existing and a fresh HTTP client; another reader still listed tools and completed a new SDK read session. Actual test logs were checked for generated fixture credentials. Temporary certificates were deleted and both servers stopped.

The fixture deliberately couples registered client IDs to invented readers; it does NOT implement a real user identity service or prove the recipient-bound SQL runtime has been tested in this integrated flow. Prior managed tests separately exercise introspection/SQL recipient grants. This test does NOT involve a real OpenAI connector, stable HTTPS ChatGPT callback, CIMD, DCR, actual hosted login UI, public PKI, source rights, or publisher URLs. Local fixed callback paths simulate the shape of the flow, not the hosted OpenAI identity. Before a real pilot, select an approved identity provider and client registration mode, register the exact callback from the OpenAI management UI, and validate the selected live provider's metadata and redirect behavior.

## Reproduce

Use the prior locked isolated SDK venv from the OAuth fixture, same Python 3.12/MCP2.4.1 versions. See [observed dependencies](../mcp_oauth_flow/requirements-linux-py312.txt) (Linux freeze; Windows additionally used pywin32). From a clean checkout:

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'backend')
& $Py -B evaluation/mcp_web_contract/run.py --synthetic-only --out .\fresh-web-contract.json
```

`$Py` is the path to the reviewed test venv interpreter. The opt-in command starts only loopback listeners, generates temporary test TLS/signing keys and performs synthetic consent. It must never be deployed as an OAuth issuer. The [observed JSON](observed.json) records statuses, not URLs, secrets or user data. See [OpenAI authentication](https://developers.openai.com/plugins/build/auth) and [connection test guide](https://developers.openai.com/plugins/deploy/connect-chatgpt).
