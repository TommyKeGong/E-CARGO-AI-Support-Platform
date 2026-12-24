# Open the exact evidence, not just the paper

The protected candidate's `fetch` result has two different links:

- `url` is the canonical **publisher link**. It helps locate the paper; the publisher may update its PDF or redirect visitors. Its `#page=N` is not a guarantee about the version served today.
- `metadata.receipt_url` is an **authorized evidence receipt** on the same MCP resource, e.g. `/mcp/receipts/{evidence_id}`. The HTML contains the exact released excerpt, title, edition, physical PDF page (1-based; may differ from printed pagination), locator, DOI/ISBN where available, UTF-8 text SHA-256, attribution and license. For the licensed fixture, the edition is the entire pinned PDF's SHA-256. It is not a copy of the full paper and is not an assertion that the passage proves a generated claim.

A client may GET the receipt with its existing valid access token for this resource, the `evidence:read` scope, and a current grant on the exact evidence ID. Never put a token in a URL or forward it to the publisher. A normal new browser tab does not inherit a tool's authorization header: it gets **401**, not a login redirect or a public receipt. Use the authorized client or visit the separate publisher link. Browser single sign-on and host-specific citation rendering have not been implemented or tested.

The receipt rereads the same evidence record under the current user as `fetch`. Missing/expired credentials return 401, missing scope 403; authorized requests for unknown, withdrawn or ungranted items share a generic 404. Revocation cannot erase information already delivered to a client. No shared-cache response, cookies, scripts, images, substitute edition, private full-text download, or proxy to the publisher.

## Local verification

Follow [the deployment-candidate runbook](mcp-candidate-runtime.md) and run the same `evaluation/mcp_candidate_smoke/run.py` invocation shown there. It starts a separate protected CLI process, uses official MCP and direct HTTP, and shuts down both that process and the temporary PostgreSQL cluster. The test parses the HTML and compares the visible excerpt, all nine provenance fields and publisher link against the real SDK fetch response. It checks two principals, no bearer, empty scope, expired token, a withdrawn grant, unknown item, rejected URL parameters and cross-origin requests. This is a serving and authorization test, not a real ChatGPT/Claude session or visual browser test.
