# What the evidence MCP can and cannot do

**Use today:** a compatible local client can search an operator-approved pack, fetch a passage, and receive its page, edition and source link. The [local installation](mcp-local-wheel.md) was exercised on Windows and Linux. It needs neither Docker nor a model API key. No public MCP URL or commercial-host login has been verified.

**What a citation means:** a search result identifies a possible passage. A successful fetch establishes which text and version the authorized client actually received. It does **not** establish that the text answers the question. The tests below address that separate question.

## Reproduce a real historical result without a GPU, database or paper files

From a checkout of this branch with Python 3.12:

```sh
python scripts/verify_mcp_evidence_benchmark.py
```

For JSON instead add `--json`. The script verifies the frozen bytes of 13 public files that contain no original paper passages, including both scoring programs. It then recalculates four score tables from the two archived, independently executed native PostgreSQL + official SDK runs. It requires only the Python standard library and temporary local disk space; it does not install anything, send data anywhere, or change the repository. Normal Windows Git line-ending conversions are accepted only if conversion back to LF recovers the exact expected bytes. A changed question, label, score, ranking or scoring program stops the replay.

This is a **score replay, not a fresh retrieval run**. Each historical run had 36 searches and 165 exact-ID fetches across the three methods. To repeat actual indexing and networked tool calls against an isolated database, use the [real-run protocol](../evaluation/mcp_scholarly_corpus/PROTOCOL-RUNNER.md) and its prerequisites, including exact licensed source versions.

## One result, two ways to judge evidence

The trial used 12 new non-formula English questions and 315 eligible excerpts from five licensed editions. Nine questions had answers in the full papers; three were deliberately unsupported controls. Each method returned at most five passages, from which at most three whole excerpts (2,400 Unicode characters total) were packed.

| Method | Top five contain complete evidence: frozen exact labels | Top five: both masked readers judge support complete | Packed evidence: both readers judge support complete |
| --- | ---: | ---: | ---: |
| BM25 | 0/9 | 1/9 | 1/9 |
| Dense, local encoder | 0/9 | 1/9 | 0/9 |
| Hybrid | 0/9 | 1/9 | 1/9 |

The [frozen evaluation](../evaluation/mcp_academic_scope/scoring/README.md) checked against pre-specified acceptable passages. Only six of nine answerable questions had all the designated evidence in the approved collection. Some required more evidence than the fixed budget allowed. A [separate masked review](../evaluation/mcp_pooled_support/README.md) checked whether other passages actually retrieved could support the same claims: two AI readers independently reviewed 136 question–passage pairs. They found one additional fully supported question per search method at Top 5. This does not replace the frozen scores, establish human expert agreement, or show that a chat model can answer those questions correctly.

**Decision:** use the server for evidence discovery and source verification. Do not present it as a general E-CARGO question-answering benchmark winner or as a replacement for the 26-document website. Better source coverage and independently tested evidence selection are more urgent than a different chat front end.


## Do more consistent rankings improve evidence coverage?

In a [separate paired study](../evaluation/mcp_scoped_query_pairs/scoring/README.md), 16 independent research questions were each asked with two equivalent ways of specifying an exact source. Removing the already-resolved source identifier from the text used for ranking made all 16 pairs agree on the dense and hybrid Top-5 order (previously 2 and 3 pairs respectively). But the number of questions with complete evidence at Top 5 did not increase under any method, and the final three-passage packs sometimes lost supporting material. **The default ranker was not changed.** The 192 quality requests per run were method and wording combinations of 16 questions, not 192 independent research problems.


The offline score replay was also independently executed on Windows using a clean checkout and `py -3.12 -I -B scripts/verify_mcp_evidence_benchmark.py --json`. All 13 frozen inputs verified after canonicalizing Windows checkout line endings; all four tables exactly matched the Linux replay. No new model, search, or fetch was run on Windows by this command.

## Should we just send more text to the model?

A [metadata-only retrospective diagnosis](../evaluation/mcp_packing_oracle/README.md) kept the 16 paired R1 families, the actual Top 5 results and the same three-excerpt/2,400-character limit. Of 192 method/wording/condition observations, 74 packs already had every designated evidence group. A perfect selector that knew the answer labels could recover 10 more, concentrated in three question families. For 72 observations the returned five were missing a necessary source passage, and for 36 the operator-approved corpus itself was missing it. In this small study the next useful question is whether a deeper *internal candidate pool* actually contains the missing evidence, not whether a larger prompt should be sent to a user. The hindsight selector is not a deployable feature or a measure of a model’s answers.


## Can finding the right paper still produce an unusable citation?

Yes. In a [pre-registered sixth-source test](../evaluation/mcp_external_source_pairs/scoring/README.md), the natural broad questions led to the target paper in the first five results for 4/5 independent positive question families with BM25, 4/5 with dense retrieval, and 5/5 with hybrid. These are family-weighted source-discovery scores, not answer accuracy. In the separate arms that explicitly named the paper, none of the three methods returned complete independently judged evidence for any of those five families, either at Top 5 or after packing three excerpts. Removing the resolved DOI from the ranking string did not improve this. The source pool itself could fully support at most 2/5 families, and at most 1/5 within the three-excerpt budget. Two questions without a demonstrated answer in the paper also returned related passages. No answer generation or user-facing refusal was tested.

This single-source test used six editions and 384 eligible excerpts in a local benchmark; 69 belonged to the new source. The real protected SDK search/fetch trace (72 searches and 360 fetches per rebuild) and the separate scoring output each reproduced byte-for-byte across two runs. Improving **which evidence is authorized, present and selectable** is a distinct task from creating a working AI connector.


## Independent six-source depth diagnostic (T2)

[Results by fixed reviewer and method](../evaluation/mcp_candidate_depth/scoring/RESULTS.md) and [identical rank replay](../evaluation/mcp_candidate_depth/capture-comparison.json). Fourteen new question families (12 source-answerable + two controls), 384 authorized excerpts and two pre-rank, non-expert source judgments. All methods returned the target paper in their real Top5 for each of the 12 positive families. At the actual three-excerpt/2,400-character budget, complete claim evidence was 2/12 BM25, 1/12 Dense and 1/12 Hybrid under both judgments. The entire current approved bank itself covered 4/12 or 5/12 depending on reviewer. If labels were known, rearranging the private Hybrid Top20 under exactly the same public output budget *could* reach 3/12 or 4/12; the tested public service did not deliver those hindsight gains. Both controls retrieved related passages without establishing the requested measurements. Two independent rebuilt runs each made 42 actual searches and 210 actual public fetches; 840 separate private candidate-ID rechecks per run were not additional public fetches. No generated answers, production traffic or new public tool.

## Equal-source passage-boundary test (V2)

The question was whether splitting the **same allowed text** at a nearby sentence boundary, rather than at a word near its midpoint, delivers more of a claim intact. We changed no ranking formula. Both arms contained exactly 74 passages and 17,695 normalized Unicode characters from the same 37 reviewed parent intervals in three fixed paper editions. Each used BM25, five retrieved items and a rank-order simulated budget of up to three passages/2,400 characters. A genuine MCP client searched and fetched the candidates; it did not generate an answer.

| Complete evidence in the three-passage pack | Midpoint | Sentence boundary |
| --- | ---: | ---: |
| Original source-conditioned editorial labels | 2/9 | 5/9 |
| Independently written source labels, same questions | 2/9 | 4/9 |

The second reviewer saw the original unsplit passages and questions, not the first review or search results. The three bank-insufficient controls returned related candidates in both arms; that is not evidence of a correct response or a hallucination. Four independently initialized databases in AB/BA order gave identical rank sequences; these repeats are not more question families. Source-ranking and packed-support scores, the one partial-claim regression, measured tool-call costs and exact-coordinate caveats are preserved in the [formal report and per-question CSVs](../evaluation/mcp_partition_metrics/FORMAL-REPORT.md).

This is an encouraging mechanism test in a deliberately evidence-conditioned small sample, not a broadly representative improvement or an E-CARGO-specific algorithm. The [independently preregistered natural-question check](../evaluation/mcp_natural_boundary/PROTOCOL.md) uses the same unchanged system but asks questions authored from paper titles alone. Keep its eventual result separate; do not pool the two question sets.

**Independent natural questions did not reproduce the gain.** A fresh author saw only the three paper titles; two separate reviewers graded the 12 retained questions against the same unsplit original excerpts, blind to ranking and cut points. Both found ten fully supportable in the original pool, two partially supported. Both boundary layouts found the intended paper/version for all 12, but neither delivered complete support for any question (0/12 overall, 0/10 fully supportable) in the Top 5 or in the actual three-passage pack. Sentence-boundary cuts increased the number of fully supported individual points in Top 5 from 2 to 6 under each review; after packing, these became 2→1 out of 33 labelled points under one review, 1→1 out of 28 under the other. With only three papers the source-stratified differences are unstable. Keep the existing default; do not present this as improved scholarly QA, general chunking superiority or E-CARGO-specific novelty. [Natural protocol](../evaluation/mcp_natural_boundary/PROTOCOL.md) · [V2 independent Windows/Linux score replay](../evaluation/mcp_partition_metrics/CROSS-PLATFORM-REPLAY.md).

## Does returning nothing fix irrelevant matches?

The [fixed abstention diagnostic](../evaluation/mcp_relevance_gate/RESULT.md) used 24 new questions on six licensed editions. It emptied all six unrelated and all six missing-referent queries, but also withheld four of six independently judged fully supportable questions and all three partially supported ones. No threshold was retuned and the default was not changed. This was a model-free evidence test, not a comparison of host answers.

## What if we admit more concept prose from the existing licensed editions?

The [independent CE1 corpus expansion](../evaluation/mcp_coverage_expansion/RESULTS.md) kept all 384 original entries in A, and added 58 newly authorial-prose-reviewed, nonoverlapping passages from the same two Training/Offload editions to B (442 total). Two fresh blinded AI reviewers inspected all 442 passages and separately froze their support alternatives for 12 independently authored new questions. Four newly initialized PostgreSQL fixtures, real official SDK, fixed BM25 and identical Top5/fetch5/pack3/2400 budget gave identical A and B result bytes across AB/BA repeats. Across ten positive question families, jointly credited complete pool 4/10→4/10, actual Top5 2/10→2/10, actual pack 1/10→1/10. Some group support improved: 7/21→10/21 in the pool, 4/21→5/21 in Top5, 2/21→3/21 packed. Exact nominated-interval coverage stayed unchanged. The two controls still retrieved related material, neither established the requested measured result. No model answered questions. This is a partial coverage gain, not a complete-question improvement or a reason to alter the production corpus; retain the negative result and seek explicitly authorized theoretical source material.
