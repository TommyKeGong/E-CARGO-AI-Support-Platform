# CT1 result: the host supplies conversation context

The frozen protocol was executed twice against independently recreated
native PostgreSQL/official MCP SDK protected services using V3-A's fixed
authorial excerpt bank and exact N02/N06/N10 substantive question input.
A separate owned synthetic two-edition bank was recreated per repetition.
No runtime/schema/ranker/source permission expansion or model/host call.

| Manual host input condition | Actual source-scope observation |
| --- | --- |
| Bare "tell me more" after each of the three prior sources | Same 5 returned sources: 4 AGRA, 1 privacy, regardless of prior source. No substantive intent inferred; not graded for answer support. |
| Substantive question, no identifier | 5/5 returned items from the intended source for each of N02, N06, N10. |
| Fetched DOI + same substantive question | Also 5/5 intended source per case. This is not a measured semantic improvement. |
| Fetched DOI + bare generic question | 5/5 from the pinned source per case, but the rest of the question is still unspecified. |
| Identical N02 raw question after AGRA, after privacy, fresh SDK session | Exact same ordered retrieved/fetched IDs. The service does not use those prior turns as input. |
| Explicit privacy switch after AGRA | 5/5 privacy; no inherited AGRA scope. |
| Explicit unknown DOI after AGRA | Empty; no old source fallback. |
| Ambiguous fresh conversation | Simulated manually specified host policy asks clarification with 0 tool calls; no actual host answer or model behavior tested. |
| Exact withdrawal after real prior fetch | Next direct fetch denied just like unknown ID, and same DOI search excluded it; 5 other still-approved AGRA items remained available. |
| Synthetic two editions with the same DOI | DOI-only and DOI+bare can return both exact editions. Fetch identifies exact item and edition; DOI alone does not lock edition. The synthetic locator is opaque, not a verified normalized coordinate or an M1 test. |

Bare follow-ups need real substantive context, not just a DOI. When no trusted
previous source is available, an operator/host must not invent one. Explicit
source changes override prior context; withdraw denies a particular revoked
item rather than necessarily the whole source. Retrieval that happens to
return the correct source still does not establish factual support,
relevance, answer correctness, sufficiency, or hallucination. This single
engineering study does not establish commercial host compatibility or
the quality of a host's contextualization policy.

Protocol and source code SHA256:
`eae8917b56f509dc8e6695641fd3b0528a53787c4500890ecd78642357de3223`,
`19161a39d995ae750b641fc354c7fd4192389eb37153b64ae4dc4c4ddc264a96`.
The deterministic result objects matched exactly on both complete runs
(no raw text; byte-identical in-memory equality). observed.json SHA256
`3b443b22496a7148f49f44413232c773ee4f72082bf782b52351a83b0baf664e`.
resources.json SHA256
`398be45d6f3a0477127bc2f061c8189151a998af285a026d224bceed553fc562`.
35 searches and 102 fetch calls per repeat (including anchor, controls and
synthetic edition checks); 70/204 total, four completed cluster teardowns,
wall 25.444s. Linux max RSS 139600 KiB for each measured self/children
high-water category, not a sum or concurrent memory bound.

Reproduce from the repository root (new output paths required):

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend PYTHONHASHSEED=0 \
  ../.venv/bin/python evaluation/mcp_conversation_handoff/run.py \
  --pg-bin ../pg/bin --scratch .. --out /private/ct1-result.json \
  --resources /private/ct1-resources.json
```

Do not use Python optimization mode: the inherited verification requires
ordinary assertions. No judgments or old rankings were loaded.

## Practical host-side calling pattern (illustrative, manually scripted)

A conversation-capable host, not the MCP evidence server, owns the prior
user question and the evidence it actually fetched. For example:

1. The user asks the substantive N02 question about when adaptive group
   role assignment reassigns roles. The host calls
   `search({"query":"How does the adaptive group role assignment method determine when roles should be reassigned?"})`.
   It calls `fetch({"id":"<exact returned ID>"})` for each relevant returned
   item, then records only the actual returned title, exact ID, DOI and
   edition as a source reference (not a claimed answer).
2. The user follows with "tell me more". If the previous substantive topic
   and verified source are unambiguous, the host can issue a new standalone
   retrieval: `search({"query":"<actual DOI from fetch> How does the adaptive group role assignment method determine when roles should be reassigned?"})`.
   The DOI and question together are the new explicit tool input; no
   implicit server conversation memory is expected. The host must fetch
   relevant results before using them. Merely sending DOI + "tell me more"
   limits the source but does not supply the actual substantive intention.
3. If the user instead names the privacy study, explicitly switch to the
   newly named source and substantive question; clear the previous source
   assumption. If a new conversation starts, do not inherit the preceding
   chat. If "tell me more" lacks a clear substantive referent, ask the user
   which topic they mean before calling search (the illustrated policy uses
   zero calls, not a generated response).
4. Before each new citation, re-fetch the exact evidence ID under current
   permission. If access was withdrawn, do not reuse previously delivered
   text as newly authorized evidence or a new citation. Other authorized
   excerpts of the same source may still be available. Even if the DOI
   matches, check the exact returned edition and ID; disclose edition
   ambiguity rather than claiming the DOI pins a unique version.

The above is a fixed operator/host script and workflow example, not an
LLM-generated transformation, true commercial host session, or checked
answer. The reported 70 searches and 204 fetches are the combined totals
over two complete independent repetitions, not the per-conversation count.

## CT1-guidance follow-up

The adapter now appends two initialize/discover instruction sentences to N1:
the host should construct a standalone search from current question and
previously fetched topic in the same chat, rather than add only a DOI; new
chats and explicit topic changes do not inherit prior context, ambiguous
follow-ups require clarification and a DOI does not identify an edition.
The actual official SDK loopback comparison used only invented evidence;
44 identical before/after search/fetch calls across legacy initialize and
auto discover. Complete tool schemas, descriptions, metadata, capabilities and
ordered response objects matched before hashing. No provider calls or hosted
model tests. This is guidance visibility, not proof that a commercial host
follows instructions or that retrieval/answer quality improves.

Exact source SHA before
6fd9a207f483e1793c003ae793aaffed96090969503946273612a0f2acc25fef;
after 41067dfd3be092b470b196f47e40b342dd1e76b0c4445cf4baa881c0c5aeaeb1.
Redacted evidence-free receipt guidance-receipt.json SHA
c312b8267a5ea6d705e81b2ca4926174535d3709d076b98449761e1622a9dbf2.
Reproduce on the exact candidate (new output path required):

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=backend PYTHONHASHSEED=0 \
  ../.venv/bin/python evaluation/mcp_conversation_handoff/guidance_compare.py \
  --out /private/new-ct1-guidance.json
```
