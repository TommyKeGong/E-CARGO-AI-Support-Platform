# Evaluation benchmark data

This directory defines machine-readable contracts; it contains no answer keys or paper text.

## Existing datasets

- [`../reliability/cross_mode_matrix.jsonl`](../reliability/cross_mode_matrix.jsonl) is the 63-case Research Copilot behavior matrix. It covers ten categories, has 52 development cases and 11 provisional held-out candidates, and currently has zero human-verified labels. `expected_answer_elements` is intentionally empty until reviewers establish source-supported criteria. Its split is query/topic-group based, not a validated source-independent holdout.
- [`../phase3/benchmark.jsonl`](../phase3/benchmark.jsonl) is a separate 32-query retrieval benchmark with 28 automatically proposed supported targets and four unsupported/false-premise cases. Those labels are provisional, not verified relevance ground truth.

The cross-mode cases follow [`cross-mode-case.schema.json`](cross-mode-case.schema.json). The fine-tuning candidate contract is [`finetuning-example.schema.json`](finetuning-example.schema.json); no fine-tuning examples or training set are created by this mission.

## Annotation rules

1. A qualified reviewer verifies source identity, relevant passage(s), required answer elements, answerability, and ambiguity.
2. Keep `ground_truth_status` and `evaluation_status` at `UNLABELED` / `NEEDS REVIEW` until that review is complete. Do not infer that an empty evidence list means a query is unsupported.
3. `UNSUPPORTED BY CORPUS` requires a reviewer to inspect the authorized corpus for coverage. A top-k miss alone is not proof of corpus absence.
4. Keep all questions from one topic group in a single split. Review source overlap before using any split as a held-out test set.
5. Do not put private, unpublished, or rights-uncleared source passages in Git. Store provenance IDs in tracked artifacts; keep raw excerpts in an authorized local review workflow.

## Metrics policy

Report retrieval Recall@K/MRR/nDCG only after source relevance targets have been reviewed. Report answer relevance, abstention, citation provenance, semantic claim support, and latency separately. Structural citation validity is not semantic support. Automatically proposed labels may be used for exploratory comparisons only and must be named as proxy labels.
