# H1c — Optional bounded BM25 snapshot capacity

The default protected candidate configuration remains a **500-row** snapshot for
all retrieval modes. The operator can now optionally set the following fields
in the existing private configuration, keeping the other mandatory fields
unchanged:

```json
{
  "retrieval_mode": "bm25",
  "max_visible": 2000
}
```

The example is a configuration fragment, not a complete server config. The
option accepts only a JSON integer from 1 through 2000 (inclusive); strings,
booleans, null, floats, other unsupported types, out-of-range values and
unknown keys are rejected. Dense/hybrid remain at 500 and reject an explicit
`max_visible`, even 500. Existing BM25 configurations including the recognized
legacy model profile continue to work without loading a model. No model
dependency or automatic changes to ranking mode were added. The caller cannot
adjust the limit through the MCP tool inputs.

The SQL predicate still operates on the current principal's eligible,
rights-approved, version-matching release rows, optionally restricted by the
exact source identifier or requested item ID. Only this filtered set is
subject to the snapshot cap, not the global library's size. The SQL repository
reads at most cap+1 candidate rows and refuses excess rather than silently
truncating the corpus and corrupting BM25 statistics. In a damaged release
registry, a record that passes SQL predicates but later fails structural
decoding may also count toward this fail-safe bound. Failure is a generic tool
unavailability error, without candidate counts or private identifiers. A
source-specific query can still succeed if its eligible set fits the cap;
fetch of a reviewed ID remains independently authorized.

## Real isolated regression

Independent temporary native PostgreSQL 16.16 with pgvector 0.8.7, actual
candidate CLI as a separately started subprocess, official Python MCP SDK
2.4.1 and short-lived fictional bearer identities. A total of 2002 invented
rows form nested explicitly authorized sets of 500/1687/2000/2001 plus an
unrelated independently authorized item. A principal without grants is also
checked. No academic corpus, existing database, encoder/model assets or
commercial AI host was used.

| Candidate config | 500 authorized | 1687 authorized | 2000 authorized | 2001 authorized |
|---|---|---|---|---|
| Default (no optional key) | Success | Generic refusal | Generic refusal | Generic refusal |
| BM25 cap 1687 | Success | Success | Generic refusal | Generic refusal |
| BM25 cap 2000 | Success | Success | Success | Generic refusal |

The benchmark ran **95 real authenticated tool calls**, including four
concurrently scheduled searches at cap 2000 / authorized 2000; all four
succeeded. Each successful unscoped top-five result matched the exact same
existing lexical function applied to the known authorized set in memory.
This demonstrates preservation of the ranking path, not better search accuracy.
On all 12 size/configuration pairs, the known authorized DOI/fetch remained
available, partial content only returned its reviewed substring, a withheld
principal's DOI produced an empty result, and its direct ID error was
indistinguishable from an unknown ID. The unrelated principal's own item and
empty principal were also isolated. Anonymous tool request returned 401.
Within the same active sessions at cap 2000, a grant for one previously
visible item was revoked only from the 2000-row reader. Broad lexical search
then matched the 1999-row permitted oracle, exact DOI returned empty, fetch
error equaled unknown-ID error, and its previously successful HTML receipt
changed from 200 to 404 (identical to unknown receipt). The independently
authorized 1687-row principal could still fetch the same excerpt and obtain its
receipt (200). Four separate authenticated receipt HTTP checks passed.
All disposable CLI processes and PG shut down.

The existing four-operation semaphore and four-connection bounded pool are
unchanged. This is a small capacity-behavior regression, not throughput,
memory pressure, or p95 assurance for production. Full-corpus lexical
tokenization and ranking still occur in the worker for each bounded request;
larger caps may raise memory and latency. Single-trial elapsed times are
recorded for reproducibility but should not be interpreted as a general
performance claim.

See [test instructions](../evaluation/mcp_capacity_profile/README.md) and
[measured receipt](../evaluation/mcp_capacity_profile/observed.json). No
production deployment/config update is implied. A real operator must approve
the bounded cap with representative per-reader load and export rights first.
