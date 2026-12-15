# Benchmark v1 — Review and Execution Index

This directory contains public methodology and audit summaries. Populated benchmark records, raw pilot answers, retrieved passages, full chunk mappings, local paths, and system-ID mappings remain under the Git-ignored local-private directory.

## Documents

- [Dataset import audit](DATASET_IMPORT_AUDIT.md)
- [Candidate source-resolution report](SOURCE_RESOLUTION_REPORT.md)
- [Human review guide](HUMAN_REVIEW_GUIDE.md)
- [Phase 2.1 integration and acceptance report](PHASE_2_1_BENCHMARK_INTEGRATION_REPORT.md)
- [Executable benchmark workflow and commands](../benchmarks/README.md)

The primary reviewer materials are an 11-table CSV equivalent, not an Excel workbook, because openpyxl is not installed. Their local path is `evaluation/results/local-private/benchmark_v1/review_csv/`. The Git-ignored `evaluation/results/local-private/benchmark_v1/REVIEW_INDEX.md` provides exact local paths, review priorities, unresolved evidence references, and import commands. Pilot answers are separately blinded. Keep the system-ID map from blind reviewers until their independent review is complete.

## Current gates

The pilot confirms bounded local execution, not academic accuracy. Candidate answers are unverified. All candidate evidence references require source and claim review. Oracle-evidence execution requires human-verified passages. The held-out plan remains NOT_RUN and requires separate project-owner authorization after topic/split review.

See the Phase 2.1 report for runtime, corpus, pilot, and regression-test evidence.
