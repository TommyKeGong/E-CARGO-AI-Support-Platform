# Retrieval and Stage 1 integration checkpoint

This is an evidence and integration checklist, not a release. The experiments described below were not merged into the runtime source or deployed. No live provider, production database, private literature, keys, or user prompts were used.

## Research Copilot

The repository uses page-linked source chunks and an experimental direct-definition retrieval path. Its lexical layer complements dense ranking. The following measurements used invented EN/ZH passages, fixed vectors, an empty disposable PostgreSQL 16/pgvector 0.8 database, and the project's Python routing/rank logic. Production SQLAlchemy wiring, indexes and end-to-end latency were not measured.

| Scoped replay | Before | Candidate |
| --- | ---: | ---: |
| Definition ranking: one judged target in each of 14 cases, Hit@1 | 6/14 | 14/14 |
| Same cases, Hit@3 | 9/14 | 14/14 |
| Follow-on identifier checks: eight exact hits, safe rejections, or abstentions | 1/8 | 8/8 |
| Existing definition checks retained in the identifier follow-on | 14/14 | 14/14 |
| ID joined to Han text: correct PostgreSQL lexical candidate | 0/3 | 3/3 |

The definition comparison covers a small set of registered E-CARGO terms, capitalization, full-width characters, acronym boundaries and two explicit ways to ask for a definition. It does not establish accuracy for arbitrary paraphrases. The follow-on treats a narrowly formatted letter/digit identifier as a whole token. It preserves source spelling and identifiers, prefers an observed exact-case match, and abstains when multiple case spellings remain and the query does not identify one. The ambiguity check is limited to retrieved candidates. Roman/Latin token substrings, compound suffixes and missing identifiers should not be returned merely because they are nearby dense hits.

An independent chunking experiment addressed oversized no-whitespace Han text, not identifier matching. A page of more than 4,200 characters changed from a single chunk to three smaller windows, making the end marker visible within the evidence character budget. The synthetic audit retained exact original spelling and physical page/source metadata, reconstructed overlap, and did not cross a bibliography boundary. The chunk-only change did not make Han-adjacent IDs discoverable by native PostgreSQL tokenization.

Before adopting any retrieval candidate:

1. Re-run existing tests and a wider labeled corpus in an isolated environment. Check bibliography exclusion, selected document scope, exact citation IDs, no-source abstention and per-claim evidence separately from structural citation validity.
2. Measure the identifier search expression on realistic document volumes and examine its query plan. It may need a matching index or an explicitly approved backfill; a regex expression on the fly is not presumed suitable for production.
3. Treat altered chunk boundaries as a separate migration. Plan old-to-new citation/bookmark compatibility, affected embeddings, rollback and expected retrieval changes. Do not silently reindex existing sources. Unchanged source files and citation text are the requirement, not a promise that new chunks preserve all old IDs.

## Solution Advisor Stage 1 integration checklist

The [README](../../README.md) and [Stage 1 review](../solution-advisor/STAGE1_MULTITURN_REVIEW.md) describe a local CLI and opt-in synthetic browser foundation. Check that each step has separately traceable evidence:

| README commitment | Scope to verify before integration |
| --- | --- |
| Natural conversation asks for useful missing inputs | In the actual chat path, retain the user's intent and earlier facts; do not repeat a question already answered or count synthetic choices as language-model validation. Verify both EN and ZH follow-up journeys. |
| Candidate model and visible source-backed draft | Treat a GRA/WGRA/GMRA match as provisional; display actual values, source turns, and unknown/conflict state. Do not map physical capacity to a Role, tentative priority to a numerical weight, or a per-period total to a per-agent limit. |
| Deterministic review before using inputs | A conflicting draft remains unconfirmed. Exercise correction to a stated zero, refusal that retains the old value, and stale/future revision rejection. A locally confirmed field is neither approval of the whole draft nor proof of feasibility. |
| Stage 2 deferred | Agent/role evaluation, qualification matrix, solver and independent result checks are separate, unimplemented in this Foundation checkpoint. Do not imply any of these from Stage 1 or test evidence. |
| Release is a separate action | Before changing a hosted deployment, verify a protected end-to-end session and fallback/rollback against a known baseline. Keep ordinary Research Copilot behavior and providers unchanged. |

The public documentation does not activate a model or establish real chat quality. See the [OpenAI readiness checklist](OPENAI_API_READINESS.md) for future provider work; current default policies and consent boundaries are unchanged.
