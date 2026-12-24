# P1 preregistered independent semantic evidence-group scoring

**Negative diagnostic result, not generation accuracy or a human/expert benchmark.** One AI reviewer froze the reference evidence groups before exposure to rankings. Both first/replay wire receipts and both independently scored outputs are byte-identical (see replay-receipt.json). The corpus contained 315 approved local excerpts from five separately verified publisher editions; actual raw PDFs and excerpt bodies are not distributed in this directory. Qrels are self-written paraphrases and source/alias metadata only. They are non-exhaustive: retrievals containing semantically valid alternatives not enumerated in the frozen label set do not receive credit. Any later label extension must be a separately registered evaluation, not a retroactive change to P1 results.

## Reproduce score from recorded wire

From repository root, use Python 3.12 standard library only:

```sh
python evaluation/mcp_academic_scope/scoring/score.py --selftest
python evaluation/mcp_academic_scope/scoring/score.py \
  --qrels evaluation/mcp_academic_scope/scoring/qrels.json \
  --metadata evaluation/mcp_academic_scope/approved-315-metadata.jsonl \
  --questions evaluation/mcp_academic_scope/questions.jsonl \
  --wire evaluation/mcp_scholarly_corpus/ranking-first.json \
  --output /your/new/path/score.json
# Repeat with ranking-replay.json and a different output path; compare SHA-256.
```

Output refuses an existing path. It validates frozen qrel, metadata and question hashes, all strategy/question rows, exact evidence alias/opaque ID, edition, page, excerpt digest/Unicode length, packed membership, fetch verification and limits. Each required group uses OR across alternatives and AND within a required passage set; one evidence passage may support multiple groups. Oracle enumerates the exact combinations of sufficient evidence aliases, respecting top-five and three-passage/2400 Unicode character pack ceilings, with no rank/model call. Failed or partial reference groups cannot be treated as correct simply because an unrelated passage was returned. Controls with absent answer evidence do not measure generation abstention or hallucination.

## Actual observed results

| Metric | BM25 | Dense | Hybrid |
|---|---:|---:|---:|
| Complete all-group Top5 / 9 full-source answerable questions | 0/9 | 0/9 | 0/9 |
| Complete all-group packed / 9 full-source answerable | 0/9 | 0/9 | 0/9 |
| Complete all-group Top5 and pack / 6 pool-complete questions | 0/6 | 0/6 | 0/6 |
| Top5 group coverage / 21 pool-available groups (24 required total) | 4/21 | 3/21 | 3/21 |
| Packed group coverage / 21 pool-available groups | 4/21 | 3/21 | 3/21 |
| All available groups covered in partial questions (Top5 and pack) | 1/3 | 0/3 | 0/3 |
| Available-group coverage within partial questions (Top5 and pack) | 2/5 | 1/5 | 1/5 |

- Three questions have one required group missing from the approved excerpt pool, although the full original papers contain the answer (P02–P04). These are corpus coverage gaps, not simply ranking failure.
- Among six pool-complete questions, even an exact oracle can satisfy only four under Top5 and three under the pack limit. The minimum sufficient union sizes are P01 3, P05 6, P06 7, P07 2, P08 1, P09 5 passages. This is computed against the fixed non-exhaustive qrels, not a universal lower bound on all possible correct evidence.
- The covered groups found in Top5 were preserved in the pack (no additional observed group losses); nevertheless this does not establish universally good packing because several multi-group questions have inherent limits under this budget. Attribution on the 24 required groups was: BM25 3 unavailable from pool, 17 Top5 misses, 4 packed; dense and hybrid each 3 unavailable, 18 Top5 misses, 3 packed.
- All methods returned an empty result for the explicitly unavailable DOI control P11. P10 (requested exact revision-comparison claim unsupported) and P12 (off-topic numerical claim unsupported) produced nonempty candidates, which is not equivalent to a hallucinated answer. No generation occurred, no explicit DOI cross-source retrieval was observed, and all wire rows succeeded or returned expected empty results.
- Thus this test validates a reproducible retrieval path, but provides no evidence of a comprehensive research-answer quality improvement. BM25's one additional frozen group is not evidence of reliable statistical or state-of-the-art superiority. The immediate research-workflow gaps are limited source coverage, multi-facet retrieval, and evidence budget. Improvements should be tested prospectively on a new independent set rather than tuned and re-scored on P1.
