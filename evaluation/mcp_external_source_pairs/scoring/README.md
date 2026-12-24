# P2 prospective sixth-source validation — independent score

Two independently rebuilt, real protected local MCP/PG retrieval runs yielded byte-identical wire receipts and byte-identical independent scores. Each wire has 72 rows (8 prompts × 3 methods × 3 arms). All 72 verified against the frozen 384-excerpt bank, exact edition, physical page and normalized page hash/offsets, scope digest, exact fetch and packing limits. N1 actually normalized all 24 narrow rows; N0 and N1 retained the same 69-excerpt authorized scope. No generation, commercial AI host, user data or production/ranker default change occurred. These findings do **not** show any improvement in answering research questions.

## B — descriptive named-source discovery only

Broad requests differ in wording and source restriction from narrow requests; never compare B→N0 as a causal normalization treatment or score broad answers against narrow claims.

| Fixed method | Target edition @1 / 8 broad prompts | @5 / 8 | MRR / 8 | Target packed / 8 |
|---|---:|---:|---:|---:|
| BM25 | 4/8 | 7/8 | .625 | 5/8 |
| Dense | 7/8 | 7/8 | .875 | 7/8 |
| Hybrid | 3/8 | 8/8 | .6354 | 7/8 |

Among five source-answerable semantic families (average the two related prompts P2-02/P2-03 rather than double count), target @1 rates are 1.5/5, 4/5, 1/5 and @5 4/5, 4/5, 5/5. Family-weighted MRR is .475, .800, .5167, and target-pack coverage 2.5/5, 4/5, 4/5, respectively. The broader wording of the same-family prompts actually focuses on different aspects; grouping is a conservative independence convention, not a claim their B queries are identical. Other-source passages may be relevant to these broad questions; the named target edition is an anchor, not sole correctness criterion.

## Narrow arms — raw N0 versus resolved-DOI-stripped N1

Six positive prompts, five independent families; two source-insufficient controls separate. The matched comparison uses N0/N1 identical question and eligibility scope. Neither strict nor semantic **complete** family coverage improved, and no regression was observed under these frozen labels:

| Method | Strict geometry complete @5 and pack N0→N1 | Semantic complete @5 and pack N0→N1 | Available semantic group coverage @5 | Available semantic group coverage pack |
|---|---:|---:|---:|---:|
| BM25 | 0/5→0/5 | 0/5→0/5 | 0/6→0/6 | 0/6→0/6 |
| Dense | 0/5→0/5 | 0/5→0/5 | 2/6→2/6 | 1/6→1/6 |
| Hybrid | 0/5→0/5 | 0/5→0/5 | 0/6→0/6 | 0/6→0/6 |

Required claim groups are 11 at the independent-family level; only six are available under independent semantic alternative labels. Dense finds G3 for both P2-02 and P2-03 (one family, KD45-only improvement not consistently stable); it also retrieves P2-05 G2 threshold policy flexibility in Top5 but does not pack it. Neither change differs between raw/stripped. Complete and group outcomes are tied on all five families per mode and metric. The original nominated-character coverage (mean best OR alternative fraction per required group, family weighted across 11 groups) is also unchanged: Top5 BM25 7.75%, Dense 17.52%, Hybrid 7.98%; pack 1.98%, 10.68%, 3.59%. These are **character-position fractions**, not semantic correctness.

Both unsupported narrow controls P2-07 and P2-08 returned five candidates and three packed passages under each method and N0/N1. Neither requested claim is annotated; an article-specific boundary alternative was also not fully selected. Nonempty evidence is **not** a generated hallucination, refusal evaluation, or valid answer. P2-07 is not a measured dealer-profit field outcome; P2-08 asks for a computed/verified Nash equilibrium that the article lists as future work.

## Distinct coverage and budget ceilings (frozen before ranking, independently rechecked)

- Original question-author 18 nominated source intervals: five independent families answerable, five can fit in Top5; only three fit in the three-excerpt/2400 Unicode character pack (P2-01 three original spans, 1002 chars; P2-04 two, 1688; P2-05 one, 569; shared P2-02/03 needs four, 1362; P2-06 needs four, 879).
- Strict continuous position coverage by the separately screened 69-sentence approved pool is 0/18 original intervals. The pre-registered full normalized codepoint criterion includes whitespace and has no tolerance threshold. Secondary sensitivity allowing only whitespace gaps covers S03 and S15, 2/18; neither makes any full target claim group available. Geo zero is a lineage property of the different corpus units and does **not** imply zero semantic evidence.
- Independent semantic OR-of-AND alternatives give six of eleven required groups available, two complete independent families (P2-01 five sentences, 728 chars; P2-04 three sentences, 522 chars) in Top5, only P2-04 in pack. The pair P2-02/03 has 1/3 groups available; P2-05 1/2; P2-06 0/2 strictly worded original required claims.
- Sensitivity notes (not changed in scores): P2-01 agent/role names are not explicitly printed in the approved sentences; the direction of the role assignment is supported by a two-sentence inference. Requiring literal formal names would reduce the semantic complete-pool ceiling from two families to one. P2-06 has weaker example/simulation evidence available but the explicit randomized-methodology and two future-work claims are missing; no post-hoc scoring credit. P2-05's CCF-versus-scale weight trend is not the cooperation coefficient/selectivity trend and was not used as an alternative. The broad semantic suggestions in qrels are exploratory only, not scored. Labels were authored by one independent AI reviewer, not a human, domain expert or exhaustive gold standard.
- The scoring script recomputes all raw-character overlaps and pre-ranking min-cardinality/min-char OR-of-AND set-union bounds; it checks all six positive prompts for arithmetic equality against frozen oracles. No repeated alias is counted multiple times in a witness.

## Reproduce

From repository root, Python standard library only:

```sh
python evaluation/mcp_external_source_pairs/scoring/score.py --selftest \
  --synthetic-wire evaluation/mcp_external_source_pairs/synthetic-replay.json
python evaluation/mcp_external_source_pairs/scoring/score.py \
  --qrels evaluation/mcp_external_source_pairs/scoring/qrels.json \
  --questions evaluation/mcp_external_source_pairs/query-only.jsonl \
  --bank evaluation/mcp_external_source_pairs/bank-verified.json \
  --frozen evaluation/mcp_gmraccf_screen/frozen.json \
  --wire evaluation/mcp_external_source_pairs/ranking-first.json \
  --output /your/new/path/score.json
```

Repeat with the replay wire and another output; compare SHA-256. `row-summary.csv` provides each method × prompt × arm including discovered target rank/other sources for B and separate narrow claim coverage/ceiling/control fields. Full exact aliases and strict interval per-span coverage live in the metadata-only observed JSON. The score script and qrels bytes are unchanged from pre-ranking freeze; both real wire and scored replay are byte-identical (replay-receipt.json). No source PDFs, full passages or private review copies are included.

**Conclusion:** there is no evidence that stripping authorized DOI syntax improves evidence retrieval on this sixth-source test. There is no basis for changing the default, interpreting a source hit as an answer, or generalizing this small single-paper diagnostic to other sources.
