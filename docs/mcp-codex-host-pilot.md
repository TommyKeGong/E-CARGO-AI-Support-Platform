# Windows GPT host pilot: local search and fetch

The E-CARGO **synthetic** stdio trial has been exercised by the real Windows Codex CLI 0.166.0, signed in with a ChatGPT account. This goes beyond an MCP SDK or Inspector test: the model requested tools and produced a final answer. No separate OpenAI API key, Docker, Qwen, hosted MCP endpoint or real paper was used. ChatGPT subscription usage applies. Nothing was installed into the user's global MCP configuration.

| Case | Tool trace from the host | Checked result |
| --- | --- | --- |
| Alder / amber | search returned the expected Alder ID; fetch received that ID | Exact returned passage: “The imaginary Alder project uses amber index cards.” Answer also reported “fictional p1”. |
| Absent fictional DOI | search returned an empty results list; no fetch | Final answer was `NO_MATCH`. |

Both scripted turns completed with exit code 0. Each also produced one non-terminal host item of type error; it did not interrupt the turn or the tool calls. The pilot does not establish what caused this notice. No unexpected tool calls were observed.

## Reproduce with a reviewed 73cf201 trial venv

Use the current feature branch checkout, the installed trial's Python 3.12, and the existing ChatGPT login. The script refuses non-isolated Python, unverified fixtures and API-key logins. Explicit invocation runs a model turn. Example in PowerShell (replace the path):

```powershell
$Py = 'C:\path\to\trial-venv\Scripts\python.exe'
& $Py -I -B .\scripts\verify_mcp_codex_host.py --run-over-chatgpt --case positive
& $Py -I -B .\scripts\verify_mcp_codex_host.py --run-over-chatgpt --case no-hit
```

Each invocation runs one ephemeral Codex session from a fresh empty directory, ignores the user's Codex configuration, verifies the installed fixture with the existing host-config helper, uses only per-run MCP overrides, and emits a small JSON receipt without transcript, credentials or local paths. A failed structural or answer check is a nonzero exit. The tested interface is Codex CLI 0.166.0; different CLI versions may not support the same flags.

**Other clients.** The [OpenAI host guide](https://learn.chatgpt.com/docs/extend/mcp) describes the desktop app's MCP servers setting and its shared local Codex host, but this pilot did not use the desktop GUI. To view the literal local command and argument list for a supported desktop STDIO host without changing a setting, run `print_mcp_local_host_config.py --format codex` with the same isolated trial Python. ChatGPT **web** does not load the local configuration; it uses remote MCP-backed plugins. Hosted OAuth, ordinary ChatGPT web/iOS, real-source rights and citation quality have not been verified by this pilot.
