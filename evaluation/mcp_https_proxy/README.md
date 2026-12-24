# Private TLS reverse-proxy integration fixture

This is a **test-only transport fixture** using two independent actual TCP
listeners on OS-selected loopback ports. The cloud computer did not have
Caddy, Nginx, Apache or HAProxy available. The fixture uses maintained Uvicorn
(0.58.0), Starlette (1.11.2), and HTTPX2 (2.18.2) libraries instead. It is not a
production-ready reverse proxy and does not test persistent SSE streaming,
HTTP/2, public certificates, load balancing or real Cloudflare/IdP routing.

The TLS front presents a temporary local CA-signed certificate with the IPv4
loopback address in its SAN. A separately bound backend runs the same MCP
protected factory and evidence service. The proxy forwards only a bounded set
of HTTP/MCP headers and the exact canonical Host/Origin. It does not forward
client forwarding metadata, external URL selections or the raw backend path.
The backend wrapper validates a fresh memory-only proxy identity and canonical
Host/Origin, then supplies the known public HTTPS scheme to the MCP app. Only
a single invented passage is used.

## Reproduce

- Install the pinned Python MCP SQL/test dependencies (including cryptography,
  HTTPX2 and Uvicorn) in a dedicated environment, as in prior MCP checks.
- In the sibling `evaluation/mcp_host_compat/` directory, use its locked
  `npm ci --ignore-scripts --no-audit --no-fund` installation (official TS client
  2.6.0). No real host credentials or separate packages are required.
- From the repository root in the Python environment:

```sh
PYTHONPATH=backend python evaluation/mcp_https_proxy/run.py \
  --receipt evaluation/mcp_https_proxy/observed.json
```

Both listeners are bound to 127.0.0.1 only. The code never accepts an existing
server, key or data store; the temporary CA, leaf key and certificate are
created and removed within the run. The child Node process receives only its
temporary CA path in `NODE_EXTRA_CA_CERTS` (system trust remains unchanged),
model-free fixture token over stdin, and a minimal environment. Certificate
validation remains enabled. Python clients use an explicit host-verifying TLS
context with the temporary CA. The normal system trust store must reject this
ephemeral leaf.

The receipt contains only sanitized booleans, counts, versions and a hash of
the invented returned passage. The CLI stops both listeners and removes
the temporary files before writing the receipt. It does not publish a URL or
install any CA system-wide. See [private HTTPS operations plan](../../docs/mcp-private-https-operations.md).
