# E-CARGO Benchmark v1 — Human Review Guide

The 30 records are candidate questions and GPT-generated reference material. They are not verified gold answers. The 11 CSV tables are stored in the Git-ignored directory `evaluation/results/local-private/benchmark_v1/review_csv/` because `openpyxl` is unavailable.

## Review order

1. Open only `Questions.csv` first. Confirm each question is intelligible, in scope, non-duplicative, and labeled with an appropriate category and difficulty.
2. Independently inspect the original authorized PDF. Before opening `Gold_Facts.csv`, `Source_Resolution.csv`, or `Reference_Answers.csv`, write your own essential facts, source passage(s), physical PDF page(s), printed page(s), and answerability decision in a separate reviewer note.
3. Open `Gold_Evidence.csv` and `Source_Resolution.csv`. Check each candidate document/page against the PDF. Fill the *verified* document ID, chunk ID, page, passage, and fact mapping only after confirming them. Label unsupported or unverifiable references explicitly; do not convert a page/title match into evidence support.
4. Open `Gold_Facts.csv`. Compare candidate facts with the independent facts from step 2. Mark support as supported, partially supported, unsupported, contradicted, or unverifiable. Independently fill `human_required_or_optional` (`required`, `optional`, or `unresolved`) and `human_essential_or_optional` (`essential`, `nonessential`, or `unresolved`). Do not copy the candidate essentiality label into either human field. Preserve the candidate and put corrections in the human-correction field.
5. Open `Reference_Answers.csv` only after steps 2–4. Verify each claim, source scope, answerability, and abstention. Keep corrected answers separate from the candidate answer.
6. Have the domain expert review every mathematical expression and formula, and adjudicate disagreements between reviewers.
7. Do not open the separate pilot model-output package until independent evidence and candidate gold facts are frozen. Then complete Retrieval Review, Answer Review, Citation Review, and Failure Analysis using the anonymous system IDs and attempt numbers. For each answer, identify which human-supported required/essential fact IDs were reviewed and which were covered; keep covered IDs a subset of reviewed IDs.

## Project owner / domain expert checklist

- Record first publication (2021) and copyright (2022) as separate fields, based on the publisher record; do not infer a distinct edition from those dates. Confirm the edition statement in the PDF and map physical PDF pages to printed pages.
- Review all mathematical formulations, constraints, notation, and any claim about algorithmic properties.
- Adjudicate answerability and the unanswerable case; distinguish missing evidence in the corpus from poor retrieval.
- Approve the revised split proposal before any held-out run. Five historical regression questions are already in the pilot split.

## Undergraduate research assistant checklist

- Review all 30 questions for wording, category, difficulty, language, requested aspects, and accidental duplicates.
- Independently trace each required fact to an original source passage. Record document ID, chunk ID, physical page, and printed page separately.
- Validate the 39 candidate source references. 38 candidate pages have indexed chunks; one reference has no page. None of the candidates includes a supporting passage.
- Mark each fact, human requiredness/essentiality, and citation with the supplied review labels. Do not infer relevance from lexical overlap alone.
- Keep the original candidate text unchanged. Use correction columns and reviewer comments.

## Annotation labels and import

Use the column scales shown in each CSV. For fact support, use `SUPPORTED`, `PARTIALLY_SUPPORTED`, `UNSUPPORTED`, `CONTRADICTED`, or `UNVERIFIABLE`; for human requiredness use `required`, `optional`, or `unresolved`; for human essentiality use `essential`, `nonessential`, or `unresolved`; for question review use `human_verified`, `domain_expert_approved`, `needs_review`, or `unresolved`. Leave work not yet completed blank. A blank score is not zero.

After completing the editable review columns, import the four annotation tables without changing original candidate answers:

```powershell
python -X utf8 -m evaluation.benchmarks.annotation_import `
  "evaluation/results/local-private/benchmark_v1/review_csv" `
  --dataset "evaluation/results/local-private/benchmark_v1/candidate/normalized_dataset.json" `
  --output "evaluation/results/local-private/benchmark_v1/reviewed/reviewed_dataset.json"
```

Reviewed evidence is accepted for an oracle run only when the imported record explicitly says `human_verified` or `domain_expert_approved`, contains a verified passage, and maps to the same persisted document/chunk/page. The condition runner additionally checks the passage against the stored chunk text and validates citations server-side. Human metrics count only explicitly classified, supported facts and fully judged top-K retrieval lists; missing labels remain pending.

## Privacy and blinding

The review package, source PDF, candidate answers, verified passages, and generated model responses remain local under Git-ignored storage. Do not move the private package into tracked documentation or send source passages to an external model. The actual pilot is separate at `evaluation/results/local-private/benchmark_v1/pilot/blinded_review/`; its alias-to-system mapping is outside that folder at `pilot/system_id_map.json`. Keep the pilot closed until independent evidence review is complete.

For exact local paths, question priorities, and import commands, use the Git-ignored `evaluation/results/local-private/benchmark_v1/REVIEW_INDEX.md`.
