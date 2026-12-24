# P1S: a second read of the actual retrieved evidence

[P1 frozen evaluation](../mcp_academic_scope/scoring/README.md) and this secondary audit answer different questions. P1 awarded predefined exact alternatives for each claim. P1S asks whether the passages actually returned offer other valid support. **The frozen original P1 score remains unchanged** (each method 0 of 9 source-answerable questions fully supported by its exact listed alternatives).

P1S pooled 114 question–excerpt pairs from the union of all three methods' top five plus 22 deterministic comparison draws matched to the same papers. Two project AI readers independently inspected all 136 question–excerpt pairs shown in separately shuffled packets, with original source identities/pages and 24 target propositions plus three control requirements visible, but no method, original P1 labels, ranks, prior scores, other grader's judgments or comparison status. Grader B had previously evaluated four overlapping source papers for an earlier E3 study; P1 questions were newly written. The two graders are not independent human experts. A missing passage or claim in a packet is not evidence of absence from an entire source, library or research field. Random comparisons are not assumed irrelevant.

Both graders froze local judgments before unmasking. The protocol, masks and receipts are recorded; source text and the private packets are not published. Two independently recorded retrieval runs produced identical adjudication outputs (SHA-256 `367aa29f219765ffaea34a77bf63c8f045009163248872f41803d51c743a311a`). The metadata-only masking map is shared **after** judgment for reproducibility, never during review. Grader reasons are their own paraphrases, not research conclusions verified by an author. Read `observed.json` for every method, stage and question, both raters and disagreements.

| Evidence set | Complete required claims, both graders (/24) | Complete source-answerable questions, both graders (/9) |
| --- | ---: | ---: |
| BM25 Top5 | 8 | 1 |
| Dense Top5 | 7 | 1 |
| Hybrid Top5 | 7 | 1 |
| BM25 packed, max 3 | 6 | 1 |
| Dense packed, max 3 | 6 | 0 |
| Hybrid packed, max 3 | 6 | 1 |
| Union of all methods' Top5 (larger budget) | 9 | 2 |
| Source-matched comparison passages alone | 1 | 0 |

- P01 (framework/components and what roles contribute) had complete plausible support for both graders at Top5 in each method, a genuine alternative missed by the sparse exact P1 alternatives. Both graders supported P01 after BM25 and hybrid packing; they disagreed on dense packing. P08 (execution-time versus solution-cost trade-off in the updated article) was supported by both only in the **combined** panel, which is not a fair same-budget retrieval improvement. No other complete question was jointly supported.
- P05 and P09 lost agreed claim coverage on BM25 packing. So the P1 sparse-label observation that all *its credited* groups survived packing was not evidence that the packer universally retained valid evidence.
- None of P10–P12's exact requested claims were credited by either grader for any method or control panel. A nonempty search response to an unsupported question is neither a model hallucination nor a correct refusal. No answer generator was run.
- The original pool upper bounds (6/9 complete in the whole 315-excerpt pool; only four under five excerpts and three under the final three-excerpt budget) are upper bounds **with respect to P1's fixed label set only**. P1S reviewed only a panel, so it cannot supply revised global/oracle bounds or overall recall. It does not establish general algorithm superiority, production or professor QA readiness. Next test prospectively; do not change these labels to improve a score.

## Reproduce after unmasking

Use Python standard library with the two archived text-free real retrieval receipts. Output path must be new:
```sh
python evaluation/mcp_pooled_support/score.py \
  --receipt evaluation/mcp_pooled_support/pool-receipt.json \
  --mapping evaluation/mcp_pooled_support/unmask-after-review.json \
  --a evaluation/mcp_pooled_support/grader-A.json --b evaluation/mcp_pooled_support/grader-B.json \
  --ranking evaluation/mcp_scholarly_corpus/ranking-first.json \
  --qrels evaluation/mcp_academic_scope/scoring/qrels.json --out /new/result.json
```
