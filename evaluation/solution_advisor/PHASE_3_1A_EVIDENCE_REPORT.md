# Phase 3.1A Engineering Evidence Report

Date: 2026-12-15

Scope: W00 → W10 → W20 → W30 → W40 → W50 → W60

Status: **Local engineering packages implemented; academic and live-model acceptance not established.**

## Summary

This work implements the authorized local benchmark contracts, Solution Advisor scoring/state handling, benchmark execution gates, and external payload-integrity policy. It does not establish academic quality, run a real solver, or integrate Solution Advisor into the user-facing Research Copilot. No live model request, hosted request, deployment, database operation, Cloudflare change, commit, or push occurred.

| Package | Status | Evidence |
| --- | --- | --- |
| W00 baseline | VERIFIED — LOCAL | Initial branch `main`, HEAD `7ed46b81f33b0b0fe85f1e44ced72b4bed57bb31`; working tree clean before this task. Python 3.13 host and existing Python 3.12 API image were available. No private evaluation assets were used as fixtures. |
| W10 run/annotation contract | VERIFIED — LOCAL | Strict parser, identity/digest checks, runtime matching, annotation eligibility, and fail-closed missing-witness behavior; 19 contract tests passed. |
| W20 Advisor artifact scoring | VERIFIED — LOCAL | Run identity and exact typed scoring checks plus six synthetic cases; 8 score tests passed. No CLI path self-promotes an artifact to verified. |
| W30 Copilot benchmark runner/metrics | VERIFIED — LOCAL | Strict input preflight, injected fake transport only, model-visible evidence is unavailable without a witness, and reviewed metrics exclude stale/orphan/duplicate/unjudged annotations. 15 runner/metric tests passed. |
| W40 staffing clarification vertical slice | VERIFIED — LOCAL | One-role, exact integer clarification lifecycle with atomic transitions, version checks, provenance, validation and confirmation gates; 22 isolated Docker tests passed. This is not a solver or general constraint engine. |
| W50 external payload gate | VERIFIED — LOCAL (targeted) | Exact component-set and SHA-256 checks, explicit `SYNTHETIC_APPROVED` classification, default-disabled policy, and fail-closed conversation gating; 3 targeted `unittest` methods passed. Full pytest module and Ruff were not run. |
| W60 evidence/reporting | VERIFIED — LOCAL | This report and `PROJECT_STATE.md` updated; final compile, diff, JSON, Markdown, and Git-scope checks recorded below. |

“VERIFIED — LOCAL” applies only to the stated deterministic local test. It does not mean production-ready, academically valid, externally secure, or end-to-end integrated.

## Implementation record

### W10 — Run identity and annotations

Added `evaluation/benchmarks/run_contract.py` and `evaluation/benchmarks/tests/test_run_contract.py`. The strict contract validates JSON/scalar shapes, complete run keys, phase manifest and observed-runtime identity, canonical digests, result/artifact matching, evidence visibility, and annotation identity. Missing runtime witnesses, model-visible evidence, or valid annotation identity fail closed. Empty JSONL records are rejected; answer-digest matching is enforced where specified; FORMAL capture does not require an optional answer hash.

### W20 — Advisor artifact scoring and cases

Updated `backend/app/solution_advisor/cli.py`, `evaluation/solution_advisor/score.py`, and `evaluation/solution_advisor/test_score.py`; added `evaluation/solution_advisor/phase31a_cases.json`. Run flags must identify the run, model/fixture identity comes from observed execution metadata, fixture output cannot count as a model run, and typed IDs/aliases are compared exactly. Missing, duplicate, unknown, or unjudged facts are not converted into passing scores. Six synthetic cases are kept separate from the pre-existing case/gold files.

### W30 — Copilot benchmark execution and metrics

Updated `evaluation/benchmarks/experiment_runner.py`, `evaluation/benchmarks/metrics.py`, and their tests. Strict execution requires an injected local witness/runner and verified input identity before dispatch. Tests use fake transport; no HTTP request was issued. User-visible retrieved evidence is not treated as model-visible evidence. Technical errors, deterministic routes, refusals, citation failures, and retrieval insufficiency remain distinct outcomes. Legacy results and incomplete human ratings do not enter the strict primary denominator.

### W40 — Exact staffing clarification lifecycle

Updated `backend/app/solution_advisor/engine.py`, `backend/app/solution_advisor/schemas.py`, and `backend/tests/test_solution_advisor.py`. The supported typed transition is limited to one role's `exact_staff` field and ASCII integer replies from 0 through 100. Reply, interpretation, application, deterministic validation, and confirmation are separate versioned events. A reply alone does not change staffing bounds or close a blocker; contradictory bounds, stale revisions, unsupported related constraints, and invalid event order fail closed. Substantive revisions invalidate the binding. Math/solver readiness remains false.

The prototype has no trusted human-review authentication context. `ConfirmationSource.HUMAN` therefore returns `HUMAN_REVIEW_AUTH_REQUIRED`; the synthetic-only confirmation path exists for local fixtures. Trusted reviewer identity and authorization are `ARCHITECT_DECISION_REQUIRED`.

### W50 — Outbound payload-component gate

Updated `backend/app/llm/contracts.py`, `backend/app/llm/policy.py`, and `backend/tests/test_provider_architecture.py`. Each serialized message, tool declaration, and response schema must have a unique exact component grant, an approved classification, and a matching canonical SHA-256 digest. Conversation requests no longer skip the payload gate. Malformed grant fields are rejected before provider dispatch. The external policy remains disabled by default.

The grants tested here are synthetic and can be constructed by application code; their digest is an integrity check, not a signature or proof of consent/rights. There is no trusted production grant issuer, sensitive-prompt classification/redaction policy, or network egress control in this work. Production grant authority, user-consent basis, local runtime witness issuance, and any external inference activation are `ARCHITECT_DECISION_REQUIRED`. No real provider call was made.

## Test and validation results

### Executed package tests

| Package(s) | Command/environment | Result |
| --- | --- | --- |
| W10 + W30 | `py -3.13 -B -X utf8 -m unittest -v evaluation.benchmarks.tests.test_run_contract evaluation.benchmarks.tests.test_experiment_tools evaluation.benchmarks.tests.test_metrics` on host | **34/34 passed**: 19 run-contract, 10 experiment-runner, 5 metrics tests. No network transport; runner tests inject fakes. |
| W20 | Docker `e-cargorag-api:latest`, `--network none`, read-only source mounts: `python -B -m unittest -v evaluation.solution_advisor.test_score` | **8/8 passed**. |
| W40 | Docker `e-cargorag-api:latest`, `--network none`, read-only backend/evaluation mounts: `python -B -m unittest -v tests.test_solution_advisor` | **22/22 passed**. |
| W50 | Same network-isolated Docker image; in-memory pytest import shim used only to load `PayloadGrantRegressionTests` as `unittest` | **3/3 passed**: disabled-policy pre-dispatch denial, conversation payload gating, and exact grants for all payload components including malformed-grant rejection. |

The W20/W40 Docker tests ran against the isolated existing image with source directories mounted read-only. No service/container was started or restarted as part of this work. The W50 shim was not written to the repository.

There are **67 distinct test methods passed** across the package suites: W10 19 + W20 8 + W30-only 15 + W40 22 + W50 3. The combined W10/W30 invocation reports 34 tests and is counted once, not twice.

### NOT RUN / blocked checks

- Full `backend/tests/test_provider_architecture.py` pytest run: **NOT RUN**. `pytest` is absent in the host and existing image. The targeted `unittest` class is not a substitute for the full pytest module.
- Ruff lint/import-order check: **NOT RUN**. Ruff is absent in the host and existing image. No dependency was downloaded or installed.
- Live model, live HTTP transport, local inference, hosted/Worker request, full database-backed evaluation, and academic held-out evaluation: **NOT RUN** by scope. No results are inferred from service availability.
- Ruff/pytest failures are environment limitations, not passing checks. W50 is targeted rather than fully verified until a supported test environment runs the full suite.

### Synthetic six-case scorer sanity

`phase31a_cases.json` parsed successfully and its six case IDs were unique. The pure scorer was fed hand-built synthetic state objects; no extractor/provider was invoked:

| Case | Synthetic scorer result | Unknown slots | Anchors |
| --- | --- | ---: | ---: |
| `sa-01` | SCORED, pass | 0/0 | 7/7 |
| `sa-02` | SCORED, pass | 2/2 | 4/4 |
| `sa-03` | SCORED, pass | — | 3/3 |
| `sa-04` | SCORED, pass | — | 3/3 |
| `sa-05` | SCORED, pass | — | 4/4 |
| `sa-06` | SCORED, pass | — | 3/3 |

These rows demonstrate scorer handling of synthetic expected states only. They are not model scores, domain-expert review, or evidence of extraction quality.

### B4 manual arithmetic checks

The four small examples were calculated by hand from their synthetic inputs; no solver/library was run:

| Example | Manual result |
| --- | --- |
| M01 | Four feasible assignments have objective values 11, 10, 5, and 6; unique maximum is 11. |
| M02 | Infeasible: two staffing positions require capacity 2, but the only eligible agent has capacity 1. |
| M03 | Two feasible permutations both score 8; this is a tie, not a unique optimum. |
| M04 | Unknown `d` is `BLOCKED_UNKNOWN`; conditional checks only: `d=0` gives empty objective 0, while `d=1` makes Ava's value 2 best. |

The M04 cases are explicit counterfactuals and do not resolve the unknown. None of these arithmetic checks verifies any E-CARGO formulation.

## Current blockers and quality boundary

1. **ARCHITECT_DECISION_REQUIRED — human identity:** the prototype cannot authenticate a trusted reviewer; human confirmation is blocked rather than inferred from a free-form reviewer label.
2. **ARCHITECT_DECISION_REQUIRED — outbound data authority:** there is no trusted grant issuer/local runtime witness or egress restriction. Synthetic digest grants prove payload equality only, not authorization. External inference must remain disabled.
3. **Test environment:** use the supported Python 3.12 development environment with pytest and Ruff to run the full provider architecture/backend and lint suites. Existing host is Python 3.13; the Docker image lacks pytest/Ruff. No package installation was attempted.
4. **Advisor extraction quality:** the prior bounded smoke produced 0/3 expected agents, roles, and qualifications and missed a constraint category. That remains a failed quality smoke; this task ran no model to reassess it.
5. **Academic verification:** no expert-verified formulas, source-grounded gold, held-out model output, solver verification, independent review, or quality acceptance is available. Benchmark identity improvements do not supply these missing labels/evidence.
6. **Product integration:** Solution Advisor remains a local prototype, with no user-facing/API integration and no solver. Research Copilot remains the existing product scope; the existing two-tool MVP boundary is unchanged.
7. **Benchmark witness:** current UI evidence traces do not establish which text was sent to the model. Strict formal execution stays blocked until an authorized local observer provides a real model-visible evidence witness and matching runtime identity.

Recommended next direction: resolve the reviewer and outbound-payload trust boundaries with the architecture owner while keeping external inference disabled; then run the full suites under supported Python 3.12 and obtain domain review/verified gold before any authorized, bounded model evaluation.

## Files changed and scope controls

W10–W50 implementation files:

- `evaluation/benchmarks/run_contract.py`
- `evaluation/benchmarks/tests/test_run_contract.py`
- `evaluation/benchmarks/tests/test_experiment_tools.py`
- `evaluation/benchmarks/tests/test_metrics.py`
- `evaluation/benchmarks/experiment_runner.py`
- `evaluation/benchmarks/metrics.py`
- `backend/app/solution_advisor/cli.py`
- `backend/app/solution_advisor/engine.py`
- `backend/app/solution_advisor/schemas.py`
- `backend/tests/test_solution_advisor.py`
- `evaluation/solution_advisor/phase31a_cases.json`
- `evaluation/solution_advisor/score.py`
- `evaluation/solution_advisor/test_score.py`
- `backend/app/llm/contracts.py`
- `backend/app/llm/policy.py`
- `backend/tests/test_provider_architecture.py`

W60 documentation-only changes: this report and `PROJECT_STATE.md`. No README, roadmap, governance policy, public API, source-ingest data, database, private result, PDF, secret, deployment, Cloudflare resource, commit, push, or tag was changed.

The final privacy scan examined all 18 changed/added files. It found no local absolute paths or private-file extensions. One credential-shaped mocked `Authorization` assertion in `backend/tests/test_provider_architecture.py` is identical to the line at the initial HEAD; it is a pre-existing test fixture, not a real credential and was not added or altered here. The root `.env` was not read.
