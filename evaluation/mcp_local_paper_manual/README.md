# 两篇真实论文的本机人工检索试用

这是**本机人类验收**，不是商业 AI host 或正式网站连接，也不是对外传输授权。
仅允许 J3 中固定核验的两份 CC BY 4.0 出版商 PDF 各一段第一页正文；
没有全文索引、生成回答、服务器端口、对外 MCP 连接、API Key、数据库或网络服务。
采用当前已核验 wheel `ecargo-evidence-local==1.0.0+git.d2b119bb1884`、MCP 2.4.1、pypdf 6.21.4。
此目录只包含代码和元数据，不包含论文或摘录；PDF 由操作者自己合法取得。
两篇原始 DOI 10.3390/app162010298 和 10.3390/buildings13020482，其他版本会被拒绝。

## Windows PowerShell

在已安装上述 wheel 的独立 Python 3.12 venv 中准备 pypdf 6.21.4（如还没有，使用经过核验的官方离线 wheel 安装）：
```powershell
.\.venv\Scripts\python.exe -m pip install --no-index "C:\path\pypdf-6.21.4-py3-none-any.whl"
.\.venv\Scripts\python.exe .\manual.py --agra-pdf "C:\local\agra.pdf" --training-pdf "C:\local\training.pdf" --dry-run
```
将路径替换为本机真实文件。不要用网络共享盘、云端占位文件或其他主体的资料。
Dry-run 仅显示两个版本、摘录哈希、证据ID和确认摘要，不显示原文。
本人确认只在本机阅读该确切两段后，复制 dry-run 的 `local_human_confirmation` 值：
```powershell
.\.venv\Scripts\python.exe .\manual.py --agra-pdf "C:\local\agra.pdf" --training-pdf "C:\local\training.pdf" --confirm "LOCAL-HUMAN-ONLY:<实际摘要>"
```
输入一个英文自然语言问题，例如 “How does adaptive group role assignment reduce project makespan, in 10.3390/app162010298?”
返回候选列表，默认获取第一条原文。可用 `--select 2` 获取第二条、`--select 0` 仅列。
原文中不可打印的字符会转义；内容相关不代表支持问题的完整答案。
查询和摘录不写文件，但终端历史/滚屏可能保留；请勿复制到未获授权的外部 host。
本机同一 OS 用户本来就能读取这些 PDF，本软件不能物理阻止人工复制。
没有可外转 pack、外部 transfer grant 或复用的认证令牌。普通外传 repository 在每次校验都必须显示零证据；
仅显式确认后同一进程的不可序列化 capability 允许本机人工显示。
真实host仍需另行批准并绑定接收方权限。

## Linux and test

Use the same arguments under the isolated environment's Python; replace Windows paths with actual absolute local paths.
The checksum, source edition, locator and evidence identity are revalidated for every search/fetch; wrong edition, missing or incorrect confirmation, unknown DOI and absent approval fail closed.
The installed wheel's real `EvidenceService` and official in-process MCP Client use the same search/fetch tool definitions with cache disabled. No HTTP/stdio server is launched.

```sh
python test_manual.py --agra-pdf /absolute/agra.pdf --training-pdf /absolute/training.pdf
```
Ten actual Linux cases passed, including two natural-language questions without DOI (both selected the intended exact excerpt) and real same-session search followed by temporary PDF replacement/removal (subsequent fetch and search denied). The ordinary external repository continued returning zero evidence. Dependency pypdf 6.21.4 was copied from the separately verified installed local package to a temporary isolated import overlay; no network install occurred.

## Windows 实机复验（J5a）

独立 Windows Python 3.12.14 venv，wheel、官方 MCP SDK 2.4.1 与 pypdf 6.21.4 版本相同，pip check 通过。父代理按照本页命令实测 9 个 CLI 用例和 1 个同会话用例，**10/10 通过，退出码 0**。两道不带 DOI 的自然问句为：

- How does adaptive group role assignment reduce project makespan?
- How does training support construction personnel growth?

分别得到对应第一篇 p1:889-1273 与第二篇 p1:1178-1638，证据 ID、版次及文本摘要均校验成功。临时副本替换和移除后，同会话后续获取失败；普通外传可见数仍是 0，原 PDF 的 SHA-256 均不变。详见 [Windows 元数据回执](observed-windows.json)，Linux 原 [回执](observed.json) 保持不变。Windows 测试所用 J5a 源码包 SHA-256 为 `87285a3efc49df34dd3495984261bb17266044d7f5893eaace60051a660eb6de`；此回执不包含任何原文或用户路径。

仅证明两段固定来源能在本机通过实装 MCP 工具检索与复核，不代表整篇论文覆盖、生成答案的正确率或任意外部 AI 宿主认证已完成。J3 是另一个需要明确外部接收方审批才能建立可转发包的工作流，不能以本机 J5a 的确认替代其审批。

## 本机 Codex App Server 断网验收

在本机 Docker Desktop 的断网 Linux 容器运行 Codex 0.166.0。App Server
临时登记一个只提供 `search` 和 `fetch` 的 stdio MCP，使用同一份两段授权记录。
它在临时线程通过 App Server API 直接调用 MCP，核对返回的 ID、文本摘要、PDF
版次、物理页、段落范围、DOI、出版商链接、署名及授权。退出时结束临时进程。
全局 Codex 配置和虚构资料入口不参与本次测试。容器要求仅存在回环网络接口，
原件使用只读挂载，不会创建可转发的 JSON 证据包或调用模型。

从仓库根为构建准备一个独立空目录。只放三个构建输入，切勿把 PDF 或资料目录作为构建上下文。

- 按[本地 wheel 构建说明](../../docs/mcp-local-wheel.md)从
  `d2b119bb1884370b2359f0b859f37ff9f139ad2b` 生成指定 wheel。
- 用 `npm pack @openai/codex@0.166.0-linux-x64` 取得官方 Linux Codex 包。
- 复制 `evaluation/mcp_local_kit/constraints-py312.txt`。

```powershell
$test = (Resolve-Path evaluation/mcp_local_paper_manual).Path
$buildInputs = 'C:\path\to\three-build-inputs'
$agra = 'C:\path\to\agra.pdf'
$training = 'C:\path\to\training.pdf'
docker build -f "$test/Dockerfile.codex-offline" -t ecargo-codex-paper-offline:0.166.0 $buildInputs
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --tmpfs /tmp:rw,nosuid,nodev --tmpfs /root/.codex:rw,nosuid,nodev,mode=0700 --mount "type=bind,source=$test,target=/test,readonly" --mount "type=bind,source=$agra,target=/input/agra.pdf,readonly" --mount "type=bind,source=$training,target=/input/training.pdf,readonly" ecargo-codex-paper-offline:0.166.0 python -B /test/codex_offline.py --agra-pdf /input/agra.pdf --training-pdf /input/training.pdf --approve-local-only
```

构建阶段只获取工具依赖。验收阶段有两次自然语言搜索、两次对应 fetch、
一个未知 DOI 和一个未知 ID 对照。输出只含元数据与摘要，保留它即可复核。
真实资料的试用范围限于本机直接调用。普通 Codex 对话可能调用外部模型，
不要把此 MCP 入口登记给这类对话。

### 自己执行 search 和 fetch

要在同一个 Codex App Server 会话里手动检索，使用上述 Docker 命令，
给 `docker run` 加 `-it --log-driver none`，并把脚本末尾的
`--approve-local-only` 换为 `--interactive-local-only`。Windows 启动器使用本机
Docker Desktop Linux 的命名管道、已准备好的镜像和现有本机 PDF 原件。
它要求 PDF 已在磁盘上可离线读取，并将原件挂载为只读。

```text
search 10.3390/app162010298
fetch 1
search 10.3390/buildings13020482
fetch 1
quit
```

`search` 也接受英文关键词或问题。`fetch` 支持最新结果的编号或完整证据 ID。
显示前会核对证据 ID、原文摘要和出处。正文仅显示在当前本机终端，
终端自身可能保留滚屏。关闭窗口或输入 `quit` 结束会话。

### 本机模型中文问答

另一个入口使用本机安装的 Qwen3 4B GGUF，文件 SHA-256 为
`3e4cb14174460404e7a233e531675303b2fbf7749c02f91864fe311ab6344e4f`。
它使用 [llama.cpp 的本机推理服务](https://github.com/ggml-org/llama.cpp/tree/master/tools/server)
加载现成权重，对现有 Ollama 服务不需要任何改动。它和 Codex App Server
在同一个 `--network none` 容器中运行，仅通过容器内回环地址和 stdio 通信。
不要在普通 Codex 云模型对话里登记此入口。

用上述 Codex 离线镜像作为构建输入，再以空目录作为构建上下文：

```powershell
docker build --network none -f evaluation/mcp_local_paper_manual/Dockerfile.codex-local-model -t ecargo-codex-local-qwen:4b $emptyBuildContext
```

运行使用同样的只读 PDF 和代码挂载，额外只读挂载本机单个 GGUF 到
`/input/qwen3-4b.gguf`。镜像用 `ecargo-codex-local-qwen:4b`，入口为
`python -X utf8 -B /test/codex_qa.py --agra-pdf /input/agra.pdf --training-pdf /input/training.pdf --model /input/qwen3-4b.gguf`。
加 `--self-test` 会执行中文本机验收并只打印调用、DOI 和弃答结果。
Windows 工作区的 `E-CARGO-Codex-Offline-QA.cmd` 已封装启动配置。

你可以直接问“AGRA 摘录中提到的项目总工期指标英文叫什么？”。模型先生成
MCP `search` 的查询，再对返回的 ID 调用 `fetch`。每个问题独立处理，
程序校验模型选择的原文句段编号，使用实际 fetch 返回的身份来附加 DOI、
PDF 物理页码和出版商链接。证据不足时明确弃答，无法核验的模型回答不显示。
原文匹配检查只能确认出处和锚点，学术论断仍需对照出版商原文。

### Offline controller regression tests (no model or Docker)

From this directory, run `python -B -m unittest -v test_codex_qa` with Python
3.12. Tests cover synthetic question-to-search/fetch/answer control flow,
malformed output, literal template markers, unknown IDs, and hash/citation
guards. They do not open PDFs, start a model, or contact any server. This is
not a substitute for the real offline launcher self-test or semantic review.

### Reviewed multi-source PDF manifest prototype

The existing external-transfer STDIO pack and its grants remain unchanged.
The separate reviewed_manifest.py prototype uses the same installed parser
and EvidenceService, but its releases always deny external transfer. It is
not the installed two-excerpt launcher, a public MCP endpoint, or a new
permission to expose project PDFs.

An operator-selected absolute local directory contains SOURCE.pdf files,
where SOURCE is a unique bounded ASCII source label (case-insensitive
collisions forbidden). The manifest schema ecargo-local-review-manifest-v1
has exactly schema, sources and items. Each source has source, edition
(exact PDF SHA-256), title, url_base, doi, isbn, attribution, license_url,
page_count, local_display (boolean) and external_transfer (always false).
Each item has id, source, edition, locator (pN:start-end in normalized
physical-page text), page, text_sha256, local_display and external_transfer
(always false). The manifest contains no excerpt body.

Confirm exact manifest bytes with LOCAL-MANIFEST-ONLY:<manifest_sha256>.
Both local_display flags must be true, and eligible entries must pass
source edition, page count, span, digest, stable Evidence ID and common
pack validation. A separate atomic grant snapshot has schema
ecargo-local-review-grants-v1, manifest_sha256, ids (a subset of reviewed
IDs) and external_transfer (false). No default grant: an empty, missing or
invalid grant file yields no results. A changed manifest requires new
confirmation and a new repository. Removing an ID withdraws it on the next
operation, not retroactively from prior results.

Use ReviewedManifestRepository(manifest_path, source_directory, grant_path,
confirmation) with EvidenceService and the repository's process-private
capability, not an external principal or host that forwards evidence.
The receiving process is trusted; neither a manifest hash nor a local
capability proves human review, redistribution rights or authentication.
Directory ACL and review workflow are the operator's responsibility.
The prototype is bounded to 32 sources, 500 items, 512 KiB metadata,
16 MiB per source, 64 MiB aggregate selected source bytes and the existing
shared pack limit. This is not a sandbox for hostile PDFs or a tested
maximum-capacity claim.

Run from this directory with the already pinned local wheel, MCP SDK 2.4.1
and pypdf 6.21.4:

    python -B -m unittest -v test_reviewed_manifest test_codex_qa

Tests generate and discard fictional PDFs. Actual in-process tool calls
and the small direct-service multi-source fixture do not require Docker,
a model, original research papers, a database or network. The real
two-excerpt launcher has not been migrated to this prototype.

### Local operator grant workflow (candidate, no actual corpus change)

The separate reviewed_grants.py CLI manages only the reviewed local
manifest's grant file. The ordinary MCP surface still has only search and
fetch. Use an isolated trusted directory, the pinned Python environment, and
fictional data to test the commands before reviewing a real source.

1. Inspect without opening PDF files, to see candidate source/page/locator/ID
   metadata and the exact manifest confirmation value:

       python -B reviewed_grants.py inspect --manifest ABSOLUTE_MANIFEST_JSON

   Its status is metadata_only_not_approved. A digest is not human review,
   a licensing decision, or authentication. Independently review the
   intended material and transfer restrictions before using the next step.

2. Plan a complete explicit grant selection with one or more repeated
   --id arguments. --clear explicitly empties the set. For withdrawal,
   choose --action withdraw and the currently granted IDs to remove.
   No implicit selection or empty replacement is allowed.

       python -B reviewed_grants.py plan --manifest ABSOLUTE_MANIFEST_JSON --source-directory ABSOLUTE_PDF_DIR --grants ABSOLUTE_GRANT_JSON --manifest-confirmation LOCAL-MANIFEST-ONLY:REVIEWED_SHA --action set --id REVIEWED_EVIDENCE_ID

   The dry-run checks the selected or retained PDFs and returns a metadata-only
   receipt with the previous grant digest, exact intended new digest,
   added/withdrawn IDs, verified source/excerpt digests and a target path
   binding hash. It does not write the grant. Review the plan receipt and
   save its explicit LOCAL-GRANT-PLAN confirmation.

3. Apply the exact same selection, manifest and path with the additional
   --confirm-plan LOCAL-GRANT-PLAN:APPROVED_PLAN_SHA argument and command apply.
   The CLI takes a cooperative exclusive writer lock, recomputes the plan
   and rejects stale or changed approval. It stages a same-directory file,
   verifies the staged bytes, current source hashes, manifest and grant
   bytes, then atomically replaces the grant and verifies read-back.
   A failed validation before replacement or a simulated replace failure
   preserves the old bytes. A changed source can be withdrawn without
   parsing it; remaining granted source files must still validate.

Do not edit this grant file concurrently outside the CLI. The lock serializes
cooperating writers, not arbitrary privileged OS processes; a left-over lock
after a crash needs deliberate operator inspection (never auto-removed).
If a replacement happened but read-back could not be verified, exit code 3
reports uncertainty rather than claiming the file is unchanged. A crashed
writer may leave its own temporary file, and OS/filesystem crash durability
is not guaranteed. The existing read-time hash/permission checks remain
the retrieval gate. This is a local file operation, not a multi-user
database transaction or external authorization.

Actual Windows subprocess tests use only generated temporary fictional
PDFs and check positive/negative CLI commands, stale snapshots, explicit
clear/withdrawal, competing plans, duplicate arguments, metadata-only
receipts and failure behavior:

    python -B -m unittest -v test_reviewed_grants test_reviewed_manifest test_codex_qa

No installed launcher, live website, regular Codex setup or real document
permission has been changed.

### Reproducible fictional starter: complete operator-to-retrieval workflow

This independent starter is a safe, model-free way to try the reviewed
manifest workflow with fabricated material. It does not connect to the
actual research corpus or the installed two-excerpt launcher. The manual
search/fetch commands accept only the exact generated fictional manifest,
not an arbitrary PDF collection. All DOIs/links are fictional and must not
be used as literature references.

Use the dedicated Python 3.12 environment with the pinned local wheel,
MCP 2.4.1 and pypdf 6.21.4. From this directory on Windows PowerShell,
choose an unused absolute local folder under an existing trusted parent:

    $kit = Join-Path $env:TEMP "ecargo-fictional-starter"
    python -B reviewed_starter.py create --kit $kit

This exclusively creates documents/alder.pdf, documents/birch.pdf,
documents/cedar.pdf, manifest.json and grants.json. The writer uses fixed
fictional ASCII text and metadata; two independent Windows builds match
byte-for-byte with the pinned runtime. There are three PDFs and five
candidate spans, but only three are local-display candidates. The initial
grant ID list is empty. Existing folders are never overwritten; if creation
is interrupted, use a new unused folder rather than overwriting the partial kit.

Inspect the manifest without reading source bodies:

    python -B reviewed_grants.py inspect --manifest (Join-Path $kit "manifest.json")

Copy the exact manifest_confirmation after reviewing the fictional metadata
and choose an actual ID from local_display_candidates for the desired
source/page. Set variables to those values (do not treat the digest as
automatic consent):

    $confirm = "LOCAL-MANIFEST-ONLY:PASTE_REVIEWED_DIGEST"
    $id = "PASTE_REVIEWED_EVIDENCE_ID"

Before a grant, searching returns no approved evidence; direct fetch is
also denied:

    python -B reviewed_starter.py search --kit $kit --manifest-confirmation $confirm --query amber

Dry-run and approve only the chosen evidence:

    python -B reviewed_grants.py plan --manifest (Join-Path $kit "manifest.json") --source-directory (Join-Path $kit "documents") --grants (Join-Path $kit "grants.json") --manifest-confirmation $confirm --action set --id $id

Review added/withdrawn IDs and the metadata-only plan receipt. Copy its
plan_confirmation and repeat the exact selection with apply:

    $plan = "LOCAL-GRANT-PLAN:PASTE_REVIEWED_PLAN_DIGEST"
    python -B reviewed_grants.py apply --manifest (Join-Path $kit "manifest.json") --source-directory (Join-Path $kit "documents") --grants (Join-Path $kit "grants.json") --manifest-confirmation $confirm --action set --id $id --confirm-plan $plan

Now search the relevant fictional term (amber, oak, or violet), then fetch the
returned exact ID. If a different source was granted, search amber can
correctly remain empty. The tool result includes real checked fictional
provenance: PDF physical page, locator, excerpt and edition SHA-256.

    python -B reviewed_starter.py search --kit $kit --manifest-confirmation $confirm --query amber
    python -B reviewed_starter.py fetch --kit $kit --manifest-confirmation $confirm --id $id

Add --json for local machine-readable receipts. Manual text output is
intentionally plain and identifies the excerpt as fictional, not AI-generated.

To withdraw, perform another plan with --action withdraw --id $id, review
the new receipt and then apply with that exact confirmation and selection.
Fetching the old ID after withdrawal is denied, and other granted IDs
remain available. To remove every grant, plan then apply --action set
--clear (no IDs). Previously returned text cannot be recalled.

The CLI uses only the existing local EvidenceService and actual MCP SDK
in-process calls. It creates no network listener, Codex registration,
external model call, real research corpus, or general host access. The
starter tests perform the full operation through actual subprocess
commands in fresh temporary directories, including corrupt or changed
files, empty/unknown/withdrawn IDs, same-plan stale rejection, and the
second physical page citation.

    python -B -m unittest -v test_reviewed_starter test_reviewed_grants test_reviewed_manifest test_codex_qa

### Fictional natural-language QA controller candidate (scripted model double)

The separate reviewed_qa_candidate.py entry combines the exact fictional
starter manifest and live local grant file with the existing hardened QA
controller and actual SDK search/fetch tools. It is intentionally not an
installed launcher, real model, remote host integration or accuracy test.
Its explicit test cases use scripted fixture responses; they do not
interpret arbitrary questions. There is no automatic model fallback.

First create the fictional starter and use the preceding inspect/plan/apply
workflow to explicitly grant both the Alder physical-page-2 and Birch
physical-page-1 IDs. Keep the manifest confirmation. Ask the scripted
comparison using the existing kit:

    python -B reviewed_qa_candidate.py --kit $kit --manifest-confirmation $confirm --fictional-model-double --case compare --question "What fictional materials are described on Alder page 2 and Birch page 1?"

Add --json for a local receipt identifying model_mode=scripted_test_double,
real_model_calls=0, academic_accuracy_validated=false, the actual MCP tool
trace, controller stages, and exact citation metadata. The two fabricated
claims are in Chinese, retaining the existing QA controller's output
contract. A model double emits fixed outputs only for the named test case.
The actual tools, current grants, file hashes, excerpts, physical pages and
citation coordinates are checked independently of those scripted outputs.

Other explicit cases: no-hit, abstain, malformed-search, hallucinated-id,
invalid-citation, malformed-answer, unsupported-number, uncited-dependency.
A valid no-hit or unsupported/invalid generated answer displays no cited
answer (abstained or unavailable). The controller never fetches an ID
outside that question's returned search IDs. A later grant addition does
not implicitly widen a question already in progress.

For this candidate, all fetched passages are considered dependencies,
even if the generated answer cites only some. The controller re-fetches
them with the actual MCP service before passing passages to generation,
then re-fetches again after generation before rendering. A final scoped
repository snapshot also checks changes between the individual fetches.
If a dependency has been withdrawn or its source edition changed, the
candidate withholds the entire answer and all citation receipts. This
cannot recall an earlier emitted answer or guarantee races after the last
verified snapshot. The duplicate checks cost extra source reads/tool
calls; no latency benefit is claimed.

The original two-excerpt QA controller's default provider and provenance
contract remain unchanged; the new entry uses explicit injected hooks
for its fictional fixture, scripted backend and live checks. No actual
source access or user model is authorized by this prototype.

    python -B -m unittest -v test_reviewed_qa_candidate test_reviewed_starter test_reviewed_grants test_reviewed_manifest test_codex_qa


### Local HTTP transport boundary (fictional stub only)

The offline controller's native /completion request now has an elapsed-time
deadline in addition to the socket timeout. It uses only 127.0.0.1, with
no proxy, redirect, alternate provider or fallback. Cancelling a turn or
reaching the deadline shuts down the actual connected socket and waits for
the worker's connection cleanup. The remote side may continue computation
after disconnect; client cancellation is not proof of model cancellation.
It refuses explicit provider errors, limit/unknown stop_type, non-false
truncation flags, declared-length incomplete bodies, excessive responses,
non-200 status and malformed/ambiguous JSON even if a truncated completion
contains a parseable claims array. Older response envelopes without optional
termination fields remain accepted; absence is not proof of completion.

Run the transport tests using the pinned local Python environment:

    python -B -m unittest -v test_model_http

The tests run a deterministic HTTP server on an ephemeral loopback port,
with actual sockets and no real generation. They inspect the native request
schema, test the complete reviewed fictional MCP workflow with two sources
and inspect its returned provenance. They also observe a real client
disconnect on timeout and cancellation. No real model used.

**Future real-model trial gate (not executed):** continue using the exact
fictional starter kit and explicitly grant its Alder p2 and Birch p1
excerpts; leave every real paper and installed launcher untouched. The
existing native /completion endpoint is not Ollama /api/chat; do not assume
compatibility or switch providers silently. First identify an independently
verified already-loaded native Qwen3-4B instance with the pinned GGUF and
expected server lifecycle; otherwise separately review a disposable
network-isolated runner or a correctly scoped Ollama adapter. Check available
physical RAM, commit/paging and GPU if applicable before starting, require
no concurrent generation and at least 6 GiB available physical RAM as an
initial conservative gate, and do not load anything if the gate is not met.
In the approved disposable runner, inject the real structured generator
into the same reviewed controller, with explicit model mode distinct from
scripted fixture output. Record actual provider and MCP calls, peak memory,
elapsed time, exact provenance and independently checked answer/abstention.
Use at most three serial English questions: known two-source comparison,
one known positive, and an unsupported requested count. Do not consider a
pass evidence of broad academic quality. No external inference or real
source data may be used for this gate.

This optional local QA path complements, but does not implement, the main
product objective: a user's own AI host uses the read-only retrieval MCP;
the server itself must not invoke any model. The primary remaining host
gate is a real compatible remote-host connection via protected HTTPS,
real issuer/consent and scoped retrieval rights, then actual host search
and fetch/citation verification. No public or production deployment is
approved by these synthetic tests. A local CLI with a model does not
substitute for that gate.


### Own-host reviewed fictional stdio entry

See [connection and operator instructions](../../docs/mcp-reviewed-fictional-host.md).
This independent manifest has explicit host-transfer eligibility, initially
empty grants and three separately selectable generated sources, plus two
denied source/item controls. It never accepts a local-only or real corpus.
The actual SDK subprocess server rereads grants and validates source
editions on each search or fetch. The user-supplied host generates its own
answer; the MCP server makes zero model calls.

    python -B -m unittest -v test_reviewed_host_stdio
