# P1 independent evidence retrieval runner — frozen before P1 inputs or ranks

A blinded execution harness for the independent licensed scholarly-corpus evaluation,
not a new retrieval method. Do not use reference answers, qrels, support labels, answer
types, previous scores, or strategy development output. Only the exact approved
version/rights catalog and English question-only list may enter the runner. No
production deployment, private-corpus import, public listener, generated answer,
external AI provider, paid model, or external resolver request.

## Fixed budget and method contract

The E3.1 original [protocol](../mcp_multisource_retrieval/protocol.json) establishes:
one search per question with at most five unique results, fetch only those returned
results (at most five), preserve the search rank order, and pack whole passages
in that order under **three passages and 2,400 Unicode characters**, skipping a
passage whose full text cannot fit the remaining budget. This is not a token
budget. No partial excerpt, source diversity override, hand-picked evidence or
additional retry/query expansion. Packing operates on the exact authorized text
returned by each fetch; the output receipt stores no text. There is no oracle
packing, question-score calculation or label-driven criterion in this runner.

Frozen independent retrieval methods:
1. **BM25** — existing `EvidenceService(retrieval_mode="bm25")`, unchanged term
   tokenization, title + exact excerpt + identifiers, ranking and tie break.
2. **Dense**, only if the existing approved local pinned encoder is available —
   `EvidenceService(retrieval_mode="dense", scoped_dense=...)` and the existing
   PostgreSQL normalized exact-excerpt cosine ranking. The profile is the existing
   E3 official FP32 MiniLM ONNX model, upstream revision
   `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`, 384 dimensions, local CPU,
   max 128 input tokens, attention-mask mean and L2 normalization.
3. **Hybrid**, conditional on that same encoder — existing equal-weight reciprocal
   rank fusion (constant 60) over the same BM25 and dense rankings. No reranker,
   diversity heuristic or new parameter.

The method set is fixed for the full run before the first question. Without
`--model-dir`, run BM25 only; with the approved pinned local asset, run all three
or report failure rather than silently dropping a condition. Local encoder execution
is optional and is not a generative-model call. No network downloads or substitute
embeddings. Individual real local calls may differ numerically from E3's batch
encoding, but profile and computation are fixed. Current K1 compatible explicit
identifier handling is retained; if historical E3 used different identifier handling,
do not conflate results across different corpora or product versions as a direct
method effect. E3's round-robin/MMR policy experiments are not P1 methods.

Identical authorized corpus, reader principal, frozen source selection, question text,
top-five/fetch and packing limits for every method. Existing SQL capacity and
source scopes are respected. If the eligible corpus exceeds the current default
500 passage capacity, or provenance/rights/preflight fails, stop rather than
truncate or enlarge the scope. The independent parent can authorize a new explicitly
separate evaluation before any real ranking if required. Run methods serially,
with independently created session/transport for each, and do not change the
configuration after seeing results.

## Execution boundary

Use a freshly allocated disposable PostgreSQL cluster/database on IPv4 loopback,
dedicated nonadmin operator and read-only reader roles, H1b dry-run/apply CLI with
L1 exact active reviewed approval catalog, exact source artifact hashes, recipient
restriction and per-slice evidence provenance. The target database/role/port are
created only by the harness, never supplied as a pre-existing DSN. Use an ephemeral
fixture signing key and official protected resource server with SDK Streamable HTTP;
no real OAuth account or issuer communication. Read-only tool schemas remain
`search(query)` and `fetch(id)`.

The synthetic dry-run creates an invented portable L1 review fixture
with two eligible sources containing five long and five short matching slices,
plus a third source restricted to another fixture principal. Local source
selection, exact artifact/approved excerpt hash, importer, SDK search, all returned
fetches, whole-passage packing limits, unavailable identifier and hidden direct
fetch are tested. Pack ignores unapproved adjacent text. Any mismatch or invalid
reply fails closed, and the runner does not substitute a different query. No
synthetic outcome is used as evidence of scholarly question-answer quality.

The **synthetic** path validates actual H1b/L1 product authorization workflow under
an explicitly invented test-operator approval and reviewer identity. The **real
benchmark** instead requires the independent fixed version/rights manifest, exact
article editions and screened authorial excerpts approved for research fixture use,
plus a matching exact SHA of a strict questions-only JSONL file with keys
`id`, `question`. Its import uses the existing E3-style research fixture entrypoint
in a wholly new, non-service, loopback-only benchmark DB with a separately restricted
reader role, never production L1. The operator's current L1 intentionally excludes
two legacy DOI identities and requires human review; this benchmark has no professor
or human per-slice sign-off. Do not claim that automated source review satisfies human
approval, modify L1 checks, use fictional human approval on real articles, or load
real sources through the synthetic path. The scorer may assess retrieval within the
fixed described scope; production human approval is an independent gate.

The real benchmark import will validate exact independently provided PDF and
excerpt hashes, source authority and grant scope, using the approved test-only
manifest before ranking, with no raw PDF/adjacent text stored or external inference.
Verify authorized ID set equals the expected fixed corpus ID mapping. A missing
or semantically incompatible manifest is a blocker, not permission to guess rights.
The initial protocol was clarified by the parent before any synthetic or real ranking;
no budget or method change.

## Receipt and independent scoring handoff

For every method/question retain: question ID and SHA-256 of original question text,
search result order, server content-hashed evidence ID, catalog approval/excerpt ID,
source/edition identity, physical page, exact excerpt SHA-256 and Unicode length,
packed ordered evidence IDs/excerpt IDs, total packed characters, fetch/search
counts, status and generic error code. Verify the complete actual fetch against its
locally reviewed expected evidence identity, metadata and text hash before recording.
Never include question text, excerpt text, raw request/error payload, approval
credentials, raw tokens, DSN, SQL logs or model/vector weights in output. Fixed
catalog/manifest/question digests and method details identify the run; PDF/text
artifacts and private temporary manifests are not exported. Keep any error
or blank response separate from success/empty search (the latter is not a claim of
correct refusal). A failure must not be retried/tuned after ranking; record it and
send the receipt for independent adjudication unchanged.

The later independent scorer may join catalog excerpt IDs to separately held gold
annotations, not the runner. Report schema/corpus/authorization/packing verification
and tool-call counts only; the runner cannot inspect qrels, produce quality scores
or select a winning method. Public/real AI host behavior is not verified by this
fixture.
