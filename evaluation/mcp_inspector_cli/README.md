# E-CARGO MCP: official Inspector CLI interoperability

This is the actual official Inspector CLI, not a custom JS or Python SDK simulation of that CLI. The main project uses no Inspector dependency: Node is only necessary for this independent developer interoperability test.

Official [Inspector CLI](https://github.com/modelcontextprotocol/inspector/blob/main/clients/cli/README.md), [server config](https://github.com/modelcontextprotocol/inspector/blob/main/docs/mcp-server-configuration.md), [MCP Inspector docs](https://modelcontextprotocol.io/docs/tools/inspector) and [npm package](https://www.npmjs.com/package/@modelcontextprotocol/inspector). Checked official npm metadata 2026-12-24: version **2.20.0**, package repository modelcontextprotocol/inspector, official SHA512 integrity `sha512-W2RnkdpvZ+24DNKp8W2mR/pMSBhysDuy6XF/1WINLlnNtNmYow/81lrCPGQ2ACDUmxFvnI64XKQt5qR42OwO4g==`. The older standalone inspector-cli package is deprecated; use this pinned modern distribution. It contains multiple clients, but we execute only the `--cli` entrypoint, not Web/TUI or a proxy. Node 24.24.0/npm 11.21.3 tested. No global installation, browser, GUI or remote server is needed.

From a full checkout, in an already prepared Python 3.12 / MCP 2.4.1 environment:

```sh
cd evaluation/mcp_inspector_cli
npm ci --ignore-scripts --no-audit --no-fund --registry https://registry.npmjs.org
cd ../..
PYTHONPATH=backend python evaluation/mcp_inspector_cli/run.py --receipt evaluation/mcp_inspector_cli/observed.json
```

Installation uses only the locked public npm registry dependency URLs (159 packages including platform-specific optional packages; package integrity pinned). It requires package access or a prefilled trusted offline cache; actual CLI smoke requires no network by design. Never run with a real token, personal home config, site or main database. The smoke builds a temporary read-only Inspector server config and fictional J1 pack, sets an independent HOME and does not forward provider/database environment values. Each call starts a standard local subprocess via the official launcher with `--cli --config <temporary-file> --server fiction --protocol-era legacy|modern --method tools/list|tools/call --format json --output <temporary-file>` and then exits. Call arguments are `--tool-name search|fetch --tool-args-json '<json>'`. Only the known fictional sample is used.

The receipts report actual successful legacy and modern era requests, including search/fetch, structured and text JSON agreement, exact-source no-hit, and revocation of one item before subsequent CLI invocations. Revoked fetch returns an MCP tool error and CLI status 5; another approved item is unaffected. A CLI invocation opens a new stdio server process, so this checks persistent file state between invocations, not revocation within one live MCP connection (J1 already tests that separately). Numeric negotiated version is not exposed by these CLI method-result receipts; the test does not claim numerical protocol negotiation beyond the actual configured modes. It does not establish compatibility with any commercial end-user AI application, nor does it evaluate any generated answer. Only metadata-only receipts and reproducible source/lock files enter Git; node_modules and temporary synthetic config/output are not shipped.
