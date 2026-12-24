# Try one local MCP evidence question / 本地体验

This optional standalone script is separate from the wheel. Download
`scripts/try_mcp_local_evidence.py` after installing the reviewed local
`ecargo-evidence-local` wheel in an isolated Python virtual environment;
no source checkout, external model, API key, model server, account, or
internet access is needed for this workflow.

Linux/macOS (use the environment's Python):
```sh
/path/to/venv/bin/python try_mcp_local_evidence.py --query amber
/path/to/venv/bin/python try_mcp_local_evidence.py --choose
```

Windows PowerShell (use your own environment's Python):
```powershell
.\.venv\Scripts\python.exe .\try_mcp_local_evidence.py --query amber
.\.venv\Scripts\python.exe .\try_mcp_local_evidence.py --choose
```

The default uses only the installed fictional fixture, not E-CARGO papers.
Try `amber` or `imaginary`. The latter returns multiple items; interactively
choose the result number with `--choose`. The default fetches the first result
only. `--select 0` lists without fetching. Each item includes an evidence ID
and source URL, and fetching displays the exact evidence, physical PDF page,
edition hash and locator, plus bibliographic/rights metadata when present.
No source URL is opened. Not an AI answer or a correctness/coverage guarantee.
Nonprintable characters in output are escaped, not executed.

**Real material only by intentional selection:** use the reviewed operator pack
workflow, and explicitly provide an absolute path and matching principal:
```sh
/path/to/venv/bin/python try_mcp_local_evidence.py --choose --pack /absolute/path/approved.json --principal approved-reader
```
Windows: use the same arguments with a quoted absolute Windows path.
The selected evidence stays in the local MCP client/console. The script stores
no questions/results, but normal terminal scrollback or shell command history may
retain what you type/display; leave out `--query` for sensitive questions,
and use only approved content. A no-hit outcome is not proof of nonexistence;
a revoked or replaced selection returns unavailable without displaying stale text.
The script never discovers private packs, invokes an arbitrary command, or reuses
a web session; it spawns only the installed console in the current venv through
the official MCP client, using the SDK's restricted environment inheritance.
It does not itself grant rights to distribute evidence to any host.

中文：安装已审查的本地 MCP wheel 后，用同一个虚拟环境的 Python
运行此独立脚本，即可在没有 ChatGPT/Claude、没有任何大模型 API
Key 的情况下，先试搜一条虚构材料。选择编号最多获取一条证据原文，
同时显示来源、页码及版本；默认是虚构素材，不是真实 E-CARGO
文献。使用真实文献必须显式指定本人审查且允许使用的摘录包及匹配
principal。未命中只说明当前许可范围未返回证据，不证明事实不存在。
本工具不是聊天机器人、不生成答案、不访问外网，也不验证正式部署。

## Verification

Linux actual wheel `1.0.0+git.d2b119bb1884` with installed official
MCP SDK 2.4.1; run from installed venv:
```sh
python evaluation/mcp_local_evidence_try/test_try.py
```
Six test methods passed: default fictional search/fetch, no hit, malformed or
out-of-range/list-only selection, two different IDs with identical titles and
wrong-principal rejection, live same-session revocation after search before
fetch, terminal formatting escaping. The real CLI runs in temporary working
directories with no source checkout in PYTHONPATH needed, and fake DB/API env
sentinels are not printed or forwarded to the local service (it refuses database
configuration). Windows command examples were not actually run for this
standalone helper. This is local tool interoperability, not retrieval accuracy
or any live commercial host result.

**Windows independently verified.** The same standalone script and archive hashes were checked against the d2b119b installed wheel on Windows/Python 3.12.14/MCP 2.4.1. The two direct example queries behaved as documented; all six installed-process tests passed. See [the Windows receipt](observed-windows.json). This is evidence retrieval with a fictional pack, not a hosted AI test.
