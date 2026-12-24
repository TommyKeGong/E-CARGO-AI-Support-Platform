# P1 real execution freeze (no quality labels)

The independent dataset producer supplied the final 315 screening-pass excerpts
and the parent authorized this local benchmark-to-self. No qrels, reference
answers, offload rejection rationale, prior scoring or method results were
provided to the runner. The original [execution protocol](PROTOCOL-RUNNER.md)
remains unchanged (SHA-256 `2dd00a286b48265509040811fe439cde96d1e115cdda9ac775171ca258af1518`).

| Exact input | SHA-256 |
| --- | --- |
| `evaluation/mcp_academic_scope/scopes.json` | `ee19dec9ea745bdd83749e74f24c3bd731766316ed8e6e02efa0545e1ee6de3c` |
| `evaluation/mcp_academic_scope/approved-315-manifest.json` | `b8bcc7fe343097018cb2c06bb749d49dec42b2b5e13fc74ba28bf3749376bc3f` |
| `evaluation/mcp_academic_scope/approved-315-metadata.jsonl` | `e94bce4aecc00c309fec6e881fb58b1000c493d20d16c65ca530e4c4d9f63906` |
| Private text-only approved-corpus JSONL | `8474dca6ca78cc51a0892e181dc3cb704edc1c74e1eaca113305d042c5cef956` |
| `evaluation/mcp_academic_scope/questions.jsonl` (12 question-only rows) | `2c189d4338fc6650ec9ba8d57694abd062c08c8fb7ffaafdd7cf1e54ff8aa617` |
| Previously fixed four-paper E3 corpus (verification only) | `f2d76d51c5d316a3963674c008bb12312d8d15f749f8c0c7c67c98ecbb5ad3c6` |

Counts: AGRA 107, training 46, privacy 48, maintenance 64, offload 50.
Verification includes independent fresh pypdf 6.21.4 extraction of all 315
physical page/range offsets, metadata and exact normalized text digests,
nonoverlap, and equality of the 265 historical rows. Historical E3 evidence
identity construction (edition, locator, title, text, DOI, original author/year
attribution and license/URL) is retained; tie-break IDs are therefore not
changed intentionally. The new offload row attribution uses its scoped authors
and year with the same recipe. The scorer must join by corpus excerpt ID, not
assume a different evidence-ID recipe.

The actual DB name is benchmark-specific and independently allocated with the
reader principal `p1-local-benchmark-reader`; the product operator marker,
L1 catalog and human-reviewed approval identifiers are not populated for
real articles. The test-only SQL release flag enables the local protected
fixture's reader scope and does **not** authorize export to any third-party
service. All source releases carry internal benchmark-only rights status;
no article/rights/production system changes, public listener or actual
third-party host transfer. OAuth bearer verification uses an ephemeral
fixture JWT and pinned signing key; no live IdP account is involved.

Run once and independently rerun the same frozen command with an alternate
output filename. Use the existing candidate SDK environment and approved
local encoder asset/dependency installation. No downloads occur during the
ranking run. Errors are recorded without payloads; no score or qrel lookup
is performed and no retrieval settings are to be changed between runs.

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend python evaluation/mcp_scholarly_corpus/smoke_runner.py \
  --benchmark --pg-bin /fixture/pg/bin --scratch /fixture/scratch \
  --model-dir /approved/local/model --encoder-site-packages /approved/local/site-packages \
  --scopes evaluation/mcp_academic_scope/scopes.json \
  --manifest evaluation/mcp_academic_scope/approved-315-manifest.json \
  --metadata evaluation/mcp_academic_scope/approved-315-metadata.jsonl \
  --corpus /private/p1-approved-315.jsonl --historic-corpus /private/e3-corpus.jsonl \
  --questions evaluation/mcp_academic_scope/questions.jsonl \
  --out evaluation/mcp_scholarly_corpus/ranking-first.json
```

The separate synthetic receipt validates L1/H1b fixture product-path
import only; real benchmark results do not validate human-reviewed L1
authorization. No real answer generation is part of either path.
