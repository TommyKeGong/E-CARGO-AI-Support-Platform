# Source discovery: protocol support is not a searchable bibliography

The original evidence adapter was probed over real loopback Streamable HTTP with the official SDK 2.4.1 and invented fixtures. Under negotiated 2025-11-25 (legacy) and 2026-07-28 (modern), the framework advertised resources support, but `resources/list` and `resources/templates/list` both returned **zero**. Through the same connection, `search` for a known eligible source returned one listing. No catalog resource is currently registered. A protocol capability alone does not establish that an article is visible, a list is exhaustive, or that the connected application exposes a bookshelf.

## What real client documentation establishes (2026-12-24)

- [MCP resources, 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/server/resources): resources are controlled by the host application, which may display, attach or select them. There is no universal required resource picker.
- [Claude Code interactive resource references](https://code.claude.com/docs/en/mcp#use-mcp-resources): the interactive client documents resource discovery and `@` selection. A resource mention in `claude -p` remains literal text. A UI resource is not an ordinary attachable data resource.
- [OpenAI MCP knowledge connector guide](https://developers.openai.com/api/docs/mcp): deep research/company knowledge use compatible read-only `search` and `fetch`. This guide does not promise auto-reading or a catalog picker for arbitrary resources. Generic ChatGPT custom apps are a different use case; [their documented tool requirements](https://developers.openai.com/api/docs/guides/custom-mcp-server) are not identical to the knowledge compatibility contract.
- [Current client setup guidance](https://learn.chatgpt.com/docs/extend/mcp?surface=cli) does not itself verify that a particular user's account, client or app will display a bibliography. No commercial app, signed-in account or user-provided model was used here.

**Recommendation, not implemented:** keep the two evidence tools primary. If reader discovery proves valuable, prototype one opt-in metadata resource with a stable nonsensitive URI. On every read return only bibliographic metadata explicitly cleared for this recipient/export and backed by a currently eligible excerpt. Do not expose local indexes, ungranted source existence, global counts or text. Require authorization, finite paging/size, private cache scope/zero freshness where supported and immediate withdrawal for future reads. Returning a title is not returning corresponding evidence. Do not infer redistribution rights, change a search contract, or add a third management tool. A first genuine host pilot should establish whether people actually use the resource before adopting it.

Reproduction in the candidate's isolated SDK environment:
```sh
PYTHONPATH=backend python evaluation/mcp_catalog_discovery/probe.py --out /new/receipt.json
```
This is a discovery diagnostic, not an E-CARGO answer-quality experiment or production change.
