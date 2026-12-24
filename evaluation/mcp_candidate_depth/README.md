# T2 depth mechanism (evaluation only, not a production change)

The standard candidate MCP tool remains Top5 and exposes only `search(query)`
and `fetch(id)`. This isolated evaluator privately calculates depth 5/10/20 from
one ranked candidate sequence for each exact query, method and authorized
principal. This is not a proposal to return 20 documents to a client or website.

## Mechanism

`diagnostic.py` contains an explicitly reviewed copy of the current production
`EvidenceService.search` with exactly one change: its final winners slice is 20
instead of 5. No dynamic source execution. Before each diagnostic rank it
checks the precise method-source SHA and compares ASTs after normalizing the
function name and the final slice back to 5. Any other change fails closed.
The exact production K1 DOI/ISBN resolver, scoped SQL repository (500 default
visible cap), current release/document hash/chunk/slice/grant decoding, lexical
function, actual approved-excerpt pgvector ranker (its existing top-50 dense
bound), existing hybrid RRF and tie ordering are unchanged. Prefix5, prefix10
and prefix20 are from a single diagnostic ranking, never three independently
ranked queries or different models.

The harness builds the actual protected candidate using `build_candidate`.
A scoped evaluation-only factory capture calls the original protected-app
factory unchanged and retains private service/verifier references. The public
MCP server uses the actual existing tool and service, not a modified clone.
The diagnostic verifies the same fresh bearer using the actual production
verifier/scope/resource, never accepts a caller-supplied principal, then freshly
checks every ranked item through `SQLRepository.visible(principal,item_id)`
and the decoded evidence ID. It re-verifies the token before returning any
internal IDs; a missing/mismatching item or changed/invalid authority rejects
the entire diagnostic. These internal DB rechecks use authorized substrings
in memory to establish identity; no raw passage leaves the harness, no deep
MCP route/tool exists, and rechecks are not public fetches.

A real SDK loopback request for the unchanged public search on that exact same
query/config/service must return identically ordered Top5 IDs (and listing
metadata) as the diagnostic prefix. Actual public fetches remain at most five
distinct IDs, exact content/provenance verified, and whole-fitting packing at
most three passages/2400 Unicode characters (skip nonfitting passages without
truncation). Only the actual Top5 are fetched on the public SDK; deeper results
are candidate recall diagnostics, not additional text or a new packing budget.
Store IDs, excerpt aliases, counts, hashes and measured milliseconds only.

The native PG role is read-only, not a superuser/owner, no CREATE/TEMP/DML,
with SELECT on the fixed scoped tables. The private cluster and mock local
issuer are new and ephemeral; source permissions or deployed services are
never changed. The synthetic fixture contains 26 eligible invented entries
with two sources and a partial excerpt, another reader's item, withdrawn and
stale-version controls, missing/corrupt vector controls. Actual pinned CPU-only
ONNX MiniLM embeddings are generated from exact approved text; no lexical
simulation of dense retrieval. Three operator-configured modes run serially.
Synthetic grant withdrawal invalidates the vector lifecycle and fresh public
fetch/internal ranking; fixture state is restored exactly between modes,
not optimized from observed results. Auth checks include expired, unknown,
no-scope and revoked bearer, plus a second reader.

## Blind real corpus path

`bank.py` independently reconstructs the existing exact six-document P2
384-span bank only from pinned metadata, publisher PDF hashes and physical
normalized page/range/hash records. It does not read any previous questions,
raw corpus JSONLs, T2 source/answer labels, scores or qrels. The bank receipt
SHA is fixed to 075aaad17052f6392a07280a38ff028afbaa5c20bdfc78e1149aefbe843c307c.
Every reconstructed content-derived identity and aggregate ID hash must match.
The grant is the same isolated P2 benchmark principal; there is no human
approval claim or authorization for external transfer.

Real execution requires parent's explicit release, exact T2 query-only SHA
8b388ab1853f3a664dfec41da1239aa697476ae44613c34b8f854e3bdfb63c12,
14 records of strictly `{"id","question"}` only, plus the sealed qrel/matrix
hashes supplied as opaque metadata (no label files are opened). The frozen
question itself is passed verbatim; no DOI, source name or answer prior is added.
Main results are per method×query with one candidate sequence and three prefix
depths. No quality scoring is performed by this runner. Unexpected public
protocol errors or prefix divergence abort rather than recording a false pass.

## Reproduction and cost

Lightweight no-encoder checks:
```sh
PYTHONPATH=backend ../.venv/bin/python -B -m pytest -q -p no:cacheprovider \
  evaluation/mcp_candidate_depth/test_depth.py
```

Synthetic actual protected/ONNX/PG/SDK mechanism:
```sh
mkdir -p evaluation/mcp_candidate_depth/.work
PYTHONHASHSEED=0 PYTHONPATH=backend ../.venv/bin/python -B \
  evaluation/mcp_candidate_depth/run.py --synthetic \
  --pg-bin "$(realpath ../pg/bin)" \
  --scratch "$(realpath evaluation/mcp_candidate_depth/.work)" \
  --model-dir "$(realpath ../e2-encoder/model)" \
  --encoder-site-packages "$(realpath ../e2-encoder/.venv/lib/python3.12/site-packages)" \
  --out evaluation/mcp_candidate_depth/synthetic-replay.json
```

Do not run real queries before parent authorizes the frozen question, qrel and
matrix hashes. Substitute `--real --queries <query-only-file> --query-sha <pin>
--qrel-freeze-sha <parent-hash> --matrix-freeze-sha <parent-hash>` for synthetic.
No new model/dependency download. Same official model profile and native
database, serial methods. For 14 queries × three modes there are 42 main
rank comparisons; no more than 210 actual public fetch calls or 840 internal
candidate-ID rechecks. Additional diagnostic authorization/revocation controls
are counted separately. Initial real approved excerpt encoding costs 384
local encoder invocations. Public SDK wall-clock search/fetch timings are
reported separately from diagnostic ranking+up-to-20 rechecks (which includes
authorization and AST verification); they are not equivalent workloads and
diagnostic timing is not a deployed latency claim. A prefix's coverage score,
if later computed by an independent scorer, does not imply end-to-end answer
accuracy or that the public implementation delivers deeper context.
