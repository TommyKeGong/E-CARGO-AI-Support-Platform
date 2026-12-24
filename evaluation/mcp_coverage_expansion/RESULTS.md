# CE1 outcome: more partial evidence, no complete-question gain

**Decision:** do not enlarge the product corpus by this treatment, change the default ranker or rerank/tune the old questions. The exact approved author-prose extension improved three independently judged evidence groups in the eligible pool, only one of those in the delivered pack, and **no complete question** at any stage. This is evidence coverage, not host answer accuracy, and not an E-CARGO-specific algorithm result.

## Exact design and actual runs

[Preregistered protocol](PROTOCOL.md) and [final independent admission and review freeze](FREEZE.md) fixed two genuine pools before any query: A=384 previously pinned exact approved excerpts / six CC BY publisher editions; B=all exact A plus 58 separately accepted, nonoverlapping complete author sentences from the same two Training/Offload editions (6/52; 8,408 characters). Initial source selection was question-blind, 65 selected according to cap; independent source review held seven, never replaced. Original 384 IDs and text remained exact. No new external recipient grant, no original corpus/book, no LLM.

First fixture attempt failed **before SDK handshake, zero search/fetch/rank**, because the direct SDK URL factory selected an ambient SOCKS proxy for the loopback URL and lacked its optional package. [Preserved failure](preflight-failure.json). Correct only test client transport using explicit official SDK Streamable HTTP with trust_env=False, redirects disabled, validated 127.0.0.1 origin. This neither installed proxies nor changed system proxy settings, source, ranker, corpus, prompts, labels, budgets, or scorer. Then completed four independently initialized native PostgreSQL 16.16 / pgvector 0.8.7 fixture clusters and official MCP SDK 2.4.1 (A→B and B→A), same BM25 mode, 12 natural English nonformula queries/arm, max 5 results, fetch those 5, rank-order whole passage pack 3/2,400 Unicode chars. **48 actual query search and 240 actual fetch calls** (each arm run 12 + 60; additionally four second-reader search and four attempted denied fetch controls). All exact fetched text identity and source metadata verified locally, wrong reader could see none, and every fresh service/database stopped and respective temporary directories were empty afterward. No source prose in receipts. The A arm receipt is independently byte-identical across both sequences, as is B; combined files differ only in recorded AB/BA order.

| Raw artifact | SHA-256 |
|---|---|
| A independently repeated | `dc712dac09d71e9913a6b26d89fc553a0bc57db72e453a690c2c52fd41307187` |
| B independently repeated | `01d5a38f4ca5c52ab5864ec7d787e402388daa9a19656b16c7e6d5e099ffaa73` |
| AB combined | `b30d76ca44bde0d8f4ae80821c9164bbf1e09841da3e3ccb925bba187dc00f9d` |
| BA combined | `3d7f620265f69162bb598d267926a7b3cdc1b7920d9d3a29dedcc3a0ee41fcf1` |
| Frozen score, replay byte-identical | `bb4e8574e7225ae262828ef495cf37fd424ad481375f01ce29a0800c84a6768f` |

## Actual support results, 10 positive question families and 21 required points

The independently constructed author geometry and two separately blind, AI semantic reviews used the same actual wire results but different frozen support criteria; report them separately. Both refers to each reader independently recognizing support, not a human gold standard or necessarily the same alternative passage. The strict geometry requires covering the complete originally nominated normalized page interval, allowing exact adjacent spans only when no gap. It can miss equally legitimate prose found elsewhere; the supplement was not allowed to adapt to these labels.

| Criterion | Entire pool complete A→B, /10 | Top 5 complete A→B | Actual pack complete A→B | Pool points /21 | Top5 points /21 | Pack points /21 |
|---|---:|---:|---:|---:|---:|---:|
| Strict geometry | 2→2 | 1→1 | 1→1 | 5→5 | 3→3 | 2→2 |
| Independent AI reader A | 4→4 | 2→2 | 1→1 | 7→10 | 4→5 | 2→3 |
| Independent AI reader B | 4→4 | 2→2 | 1→1 | 8→11 | 4→5 | 2→3 |
| Both jointly support | 4→4 | 2→2 | 1→1 | 7→10 | 4→5 | 2→3 |

All ten complete question outcomes are paired ties for each stage and criterion; zero improved and zero regressed. The label-aware full-pool three-passage oracle remains 4/10 complete for both semantic readers/both, 2/10 by strict geometry. There is no complete-question gain available even to a hindsight selector on these frozen semantic alternatives. The two targeted papers' six positive questions have 14 required groups: jointly supported pool 2→5, actual Top5 2→3, pack 0→1; complete pack 0/6→0/6. The other four source anchors' complete and aggregate group counts are unchanged. Ranking order did change for eight of the twelve total queries as BM25 candidate statistics changed; across the twelve B outputs, eight new excerpt appearances occurred in Top5 and four in packs (including controls; appearances, not all unique excerpts). This changes the content pool and natural IDF competition, **not** the ranking formula.

Two paired mechanisms explain the limited gain. CX04 edge/cloud server task representation and fault-tolerant placement: two of three claim groups have newly available jointly credited support, but neither is complete in actual Top5 or pack, and the remaining group still lacks explicit support. CX06 server feasibility: one resource-limit point newly reaches the completed pack, while other explicit constraint points remain unsupported. Other questions' complete outcomes and jointly credited group counts did not change. The newly credited semantic alternatives were not the originally nominated exact coordinates, so unchanged strict geometry and increased semantic coverage are compatible.

The both-reader group waterfall [missing from pool, pool support not Top5, Top5 support not packed, served] is A [14,3,2,2], B [11,5,2,3]. At positive question level the complete-pool ceiling remains 4/10 and actual pack 1/10. More rank depth or larger answer model cannot create missing full-source evidence. Ranking/packing still lose genuine available points, and three-passage constraints matter; further algorithm changes should not be assessed as potential improvement without a meaningful authorized evidence corpus.

Both scope controls received five candidates and three delivered passages in each arm. Neither reader found support for the requested measured field completion time or measured energy-saving result. Both recognize local scope evidence for CX11 in each arm's actual pack, but CX12's annotated scope evidence exists in the pool and was not returned. This is a document-evidence observation, not an actual model refusal or generated hallucination test.

## Recommendation and limitations

The newly found high-relevance Li journal paper has an explicit publisher CC BY 4.0 VoR deposit and indexed full PDF, but its official binary was inaccessible; the similarly relevant TechRxiv v1 is a preprint and binary unavailable. Do not imply that either is part of this run. The accessible CC BY aerospace paper is only secondary incidental E-CARGO context, not included. The exact existing-source expansion was limited to self-contained authorial concept/method prose, excluding results-only, formulas and license-unclear material; source coverage is still highly selective. Nonformula **questions** can legitimately require precise constraints described nearby formula or figure regions in the source. This study does not determine whether a different independently reviewed extraction of the same licensed pages would help, and did not silently add those after seeing these results. The purpose now is identifying corpus needs, not repeatedly fitting this 12-question set. Suggested professor review: obtain a version-fixed, explicitly approved concise theoretical source or teacher-authored glossary covering ordinary GRA role limits and GMRA differences, basic E-CARGO/RBC model concepts and qualification/capacity/assignment definitions; approve exact external host use separately. Do not use copyrighted original textbook or entire legacy collection by default. At this point a different generator may improve phrasing and reasoning, but cannot be claimed against a real baseline without an authorized, same-model three-condition host experiment.

## Reproduce the existing score and Excel-readable tables, no DB/model/PDF needed

From this branch with Python standard library, choose new output paths:

    python -I -B evaluation/mcp_coverage_expansion/score.py --review-a evaluation/mcp_coverage_expansion/reviews/a.json --review-b evaluation/mcp_coverage_expansion/reviews/b.json --review-a-sha 23e28029aaf707ae344e7538e3322879b83e09ab5e8ca16ca48bd0f966170f58 --review-b-sha c9fdb2e32227bae7007480c2db4c1291c768f5f37dd8566dbb23783964131dd6 --wire-ab evaluation/mcp_coverage_expansion/wire/ab.json --wire-ba evaluation/mcp_coverage_expansion/wire/ba.json --out new-score.json
    python -I -B evaluation/mcp_coverage_expansion/report.py --output new-tables

The independent second score replay exactly matched the original SHA above; the independent table replay exactly matched all three original CSV bytes: [summary](tables/summary.csv) SHA `856138f37bab43dc4fbaee19f34beacd96a9e29a84b18dc9a5c875602b48d1df`, [paired-questions](tables/paired-questions.csv) SHA `72d737ecef691d78f4eb9425133f28fe8ad259cd4e3c16576b6da1073f630c4e`, [controls](tables/controls.csv) SHA `817fd1357efd6cfd50ea26d0906c1d3a678ff5f3c43ac9ff426242f0afe3bd86`. Real retrieval needs the independent six exact licensed PDF files, historical lean pinned Python profile, native private PG, source metadata, frozen questions and same runner. The score replay is **not another query run**. None of these results updates existing service/defaults.
