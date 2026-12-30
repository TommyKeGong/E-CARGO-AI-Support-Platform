# Connect your own AI: reviewed fictional stdio starter

This experimental Windows-tested source entry is a single-user local
retrieval service. The AI host supplies its own model; E-CARGO does not
load Qwen, Docker, a database, embeddings or call any model provider.
Only five deterministic generated fictional PDFs can occur in the kit.
Three sources are eligible for host transfer, two are denied separately
by source and item flags. The initial grant set is empty. Exact fixture manifest SHA-256:\n1e92cb2fd4197719306b575d779fc11dc6d1f4b8a6bfce4eb9a0458584afdfd7.

**These are not research papers.** The cloud-capable host can send tool
results to its model provider. This test explicitly permits only the exact
generated fictional manifest and its individually approved IDs. It cannot
accept the local-only reviewed PDF manifest, local-only grants or a custom
corpus. Real published excerpts require a different rights-reviewed export
workflow; neither mode establishes redistribution rights.

## 1. Create and review

Use the dedicated Python 3.12 environment containing the reviewed
ecargo-evidence-local 1.0.0+git.d2b119bb1884 wheel, MCP SDK 2.4.1 and pypdf
6.21.4. The [wheel guide](mcp-local-wheel.md) describes installation options;
build from the exact reviewed ancestor d2b119bb1884370b2359f0b859f37ff9f139ad2b\nif a matching verified wheel is not already available. Install pypdf 6.21.4\nfrom an approved local wheel directory as an additional dependency; do not\ninstall unrelated packages or model runtimes. This
source starter does not yet have a standalone installer; macOS/Linux
execution has not been re-tested for this entry.

From the repository's evaluation/mcp_local_paper_manual folder, replace
the placeholder interpreter and choose an unused local kit path:

    $Py = 'C:/path/to/dedicated/venv/Scripts/python.exe'
    $Kit = Join-Path $env:TEMP 'ecargo-my-fictional-host'
    & $Py -B reviewed_host_stdio.py create --kit $Kit
    $Review = & $Py -B reviewed_host_stdio.py inspect --kit $Kit | ConvertFrom-Json
    $Review | ConvertTo-Json -Depth 5

Review the metadata-only manifest. Set the confirmation and explicitly
choose the permitted source IDs. For this fictional demo only, grant
Maple, Willow and Spruce after inspecting the three rows:

    $Confirm = $Review.manifest_confirmation
    $Ids = @($Review.candidates | Where-Object {$_.eligible -eq $true} | ForEach-Object {$_.id})
    $OpArgs = @('plan','--kit',$Kit,'--manifest-confirmation',$Confirm,'--fictional-host-transfer','--action','set')
    foreach($Id in $Ids){ $OpArgs += @('--id',$Id) }
    $Plan = & $Py -B reviewed_host_stdio.py @OpArgs | ConvertFrom-Json
    $Plan | ConvertTo-Json -Depth 5

After checking this plan, apply its exact confirmation:

    $OpArgs[0] = 'apply'
    & $Py -B reviewed_host_stdio.py @OpArgs --confirm-plan $Plan.plan_confirmation

No direct write tool is exposed to the AI. Grants are a separate fixed,
manifest-bound file; only the operator changes them.

## 2. Connect a local stdio AI host

In a host that explicitly supports spawning local stdio processes, use
the absolute path to the dedicated interpreter, source file and kit.
Example per-host TOML, not automatically installed:

    [mcp_servers.ecargo_fictional_reviewed]
    command = "C:/path/to/dedicated/venv/Scripts/python.exe"
    args = ["-B","C:/path/to/repo/evaluation/mcp_local_paper_manual/reviewed_host_stdio.py","serve","--kit","C:/path/to/fictional-kit","--manifest-confirmation","FICTIONAL-HOST-TRANSFER:REPLACE_WITH_REVIEWED_DIGEST","--fictional-host-transfer"]
    enabled_tools = ["search","fetch"]

Avoid passing provider credentials or database settings to the tool process.
The service refuses known database and provider credential environment names.
Use the host's own account/subscription; this MCP server needs no model
API key. The host's account/usage and processing costs are separate.

Try: "Search and fetch the fictional Maple, Willow and Spruce records by DOI,
quote each exact sentence and physical page. Search the absent fictional
DOI and say NO_MATCH if there is no evidence." The generated DOI values
are 10.5555/fictional-host-maple, 10.5555/fictional-host-willow,
10.5555/fictional-host-spruce, and 10.5555/fictional-host-absent.

A separate explicit test script can run one fixed fictional turn using an
existing ChatGPT-account Codex CLI login (no API-key login, ignores global
user config, ephemeral conversation, only those tools):

    & $Py -B verify_reviewed_host_codex.py --kit $Kit --manifest-confirmation $Confirm --fictional-host-transfer --run-over-chatgpt

This uses account usage; it is not part of the retrieval-only service or
a necessary installation step.

## 3. Withdraw without restarting the host

Repeat plan/apply with --action withdraw and the exact current --id to
remove. Retain the same manifest confirmation; review the new plan token.
The next search/fetch in the existing stdio process rereads the grant file.
An old ID is denied; other valid grants remain. An invalid grant or changed
authorized source fails closed. Previously sent host data cannot be recalled.
To remove every grant, use --action set --clear with no --id.

## 4. Main product: remote host

ChatGPT web/iOS cannot use a local stdio process on your computer. The
remaining gate is the [separate protected HTTPS MCP candidate](mcp-candidate-runtime.md)
with a real compatible client and identity/consent issuer, authorization
scope, explicitly transferable evidence and actual search/fetch/citation
checks. See [remote acceptance](mcp-remote-pilot-acceptance.zh.md).
The existing test website is not modified; this candidate has no public
endpoint. The local fixture is a connection rehearsal, not evidence of
academic quality or readiness for unrestricted external clients.


## Observed Windows host result (December 30)

Actual Codex CLI 0.166.0, existing ChatGPT subscription login, one ephemeral
model turn with no global MCP configuration edits and no API-key login:
completed, exit 0. The host called search/fetch three times, followed by
one exact absent-DOI search (seven calls). All three returned DOI/ID/text/
physical-page/edition chains matched; the final answer contained all three
exact fictional sentences, mentioned page 1, and included NO_MATCH.
The validator checks page 1 in the final message globally, not three
separate page mentions; each fetched tool payload was independently checked
for physical page 1. No other observed tools. One nonterminal host notice
was recorded; cause not established. No raw conversation saved. This
demonstrates a real host model using the tool, not a general answer-quality
benchmark. The service itself generated no answer and invoked no model.


## Portable reviewed owner bundle (December 30)

The newer five-source fixture now also has a versioned source ZIP from
the reviewed Git snapshot 9bfbc34f28c87486fe3583448a329748d9af76f5,
not the old two-excerpt demo package. It includes 12 explicitly allowlisted
files plus MANIFEST.json; the only wheel is the pinned E-CARGO pure Python
core code. No research PDF, corpus, account data, settings or model weights
are packaged. Fixture PDFs and initially empty grants are generated after
setup. Dependencies remain separate approved wheels. The bundle README is
the primary installation guide; the included CONNECTION.md is the broader
source-repository guide, so its optional Codex verification script is not
packaged.

Archive: ecargo-reviewed-fictional-host-v1-9bfbc34f28c8.zip (94,740 bytes).
Archive SHA-256:
dfe2b7cab1bd56ec720b6a2f760ca2158d85c355b0ba9bed245ad0362248487a
Manifest SHA-256:
470363defc7c60e0eaeee1954b0c6bb1257791d6ebab69909a536b1cc15c1948
Core wheel SHA-256:
dd54b84586a0339809e411a28b7b6e9aa3f90e311e1753e1bd87679c44f4e06e

Two builds were byte-identical. Fresh Windows extracted workspace with
spaces in paths, existing verified 3.12 environment: 24 CLI commands,
32 actual MCP SDK tool calls, both legacy initialization (2025-11-25)
and current discovery (2026-07-28). Five negative integrity controls
(wrong independent digest, modified code, unexpected file, modified wheel,
config refused after code tamper) passed. The generated Codex TOML and
generic JSON share the same literal argv; tests spawned that exact
configuration and repeated the full explicit grant/fetch/withdraw workflow
in both protocol modes. No new cloud model call; the previous genuine
host model run proves this underlying source entry, not the newly packaged
artifact itself. No new dependency installation was performed because
matching complete offline dependency wheelhouse was unavailable.

The builder is scripts/build_reviewed_host_kit.py; it reads only reviewed
regular Git blobs and a fixed wheel SHA. The acceptance runner is
evaluation/mcp_local_paper_manual/test_portable_host_bundle.py. This
portable proof does not change the protected remote host dependency:
read-only check found cloudflared 2026.10.7 present/running, but the
previously proposed mcp.kegong.dev did not resolve. No DNS, Access, issuer,
tunnel or production settings were modified.
