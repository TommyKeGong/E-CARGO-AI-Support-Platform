# Research Copilot Fine-Tuning Dataset Plan

Status: preparation standard only. No training examples, private paper excerpts, model weights, or fine-tuning runs were created in this mission.

## Purpose and boundary

Future experiments may test whether a domain-specific Qwen fine-tune improves Research Copilot behavior on reviewed tasks. Fine-tuning must not be assumed to improve retrieval, factual grounding, citation identity, or answer quality. The held-out evaluation set must remain independent from training and validation data. Retrieval-augmented generation remains responsible for current paper evidence and citations.

Do not include unpublished lab material, private user documents, credentials, personal information, or source text whose training rights are unknown. Public access to a paper does not by itself establish model-training permission. Keep full source passages in an authorized local workflow; tracked candidate records should reference stable source/document/chunk IDs and record rights provenance.

## Candidate categories

Use the categories in [`../evaluation/benchmarks/finetuning-example.schema.json`](../evaluation/benchmarks/finetuning-example.schema.json):

- Domain knowledge Q&A
- Evidence-grounded Q&A
- Mathematical explanation
- Cross-paper comparison
- Abstention and uncertainty
- Citation-aware generation

Prefer contrastive and failure-aware examples: answerable versus unsupported, direct answer versus topic drift, properly qualified versus overstated conclusion, valid evidence reference versus absent evidence, and correct terminology disambiguation. Every expected answer must be reviewed against authorized source material and contain traceable evidence references where applicable.

## Required record and gates

Each record needs a unique example ID; task category; input; expected response; evidence document/chunk/page references; source provenance and rights status; topic group; dataset split; verification status; reviewer status; and model-training license flag. `licensed_for_model_training=true` is valid only when the response is human-verified, reviewer status is `reviewed`, and every source provenance entry says `authorized_for_training`; the JSON Schema now enforces this condition.

Before training:

1. Obtain documented authorization for every source and generated target.
2. Have a qualified reviewer confirm factual accuracy, claim support, citation mapping, and acceptable uncertainty.
3. Deduplicate normalized prompts and near-duplicate topics; group related questions and papers before assigning splits.
4. Keep the held-out evaluation set immutable and exclude it from prompt synthesis, training, hyperparameter selection, and early stopping.
5. Store no confidential raw passages in Git or broadly accessible logs; maintain an access-controlled dataset manifest and review trail.
6. Record model/base revision, tokenizer, training recipe, licenses, data hashes, and evaluation configuration for each experiment.

## Evaluation before any adoption

Compare base Qwen+RAG with the fine-tuned model+the same RAG pipeline on the same reviewed held-out queries, retrieved evidence, output limits, and deadlines. Report relevance, evidence grounding, citation provenance, semantic claim support, abstention, regression rate, latency, and resource use separately. Require no regression in refusal/abstention and citation correctness before considering adoption. Evaluate against a general-purpose LLM only as an additional baseline, never as the sole acceptance gate.

The current 63-case matrix and 32-query retrieval set are not ready as training or final evaluation truth: their labels/targets are unreviewed or automatically proposed. This plan does not authorize data collection, rights assumptions, training, downloads, or deployment.
