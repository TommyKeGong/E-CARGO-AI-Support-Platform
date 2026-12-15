# Phase 3 Solution Advisor Synthetic Smoke Report

**Run date:** 2026-12-15. **Scope:** isolated local CLI only. **Quality status:** not verified; the Qwen sample failed the expected entity/role extraction check.

## What ran

- Synthetic case: `software-team` (three named participants, three requested roles, stated qualifications, two assignment constraints, and a role-coverage objective).
- Deterministic fixture: output in `results/software-team.json`; evaluator scored its engineering fixture against the paired synthetic target. This checks wiring and schema behavior only.
- One bounded local Ollama `qwen3:4b` call: completed in 6.442 seconds, with a 30-second request timeout and 768-token output ceiling. It used no academic document, database, API, or external provider.
- Safe diagnostic metadata retains provider/model, latency, completion status, accepted source-span counts, and a response hash, not the raw model output.

## Actual Qwen result

| Measure | Observed |
|---|---:|
| Request completion | Completed (`stop`) |
| Expected agents / extracted agents | 3 / 0 |
| Expected roles / extracted roles | 3 / 0 |
| Expected qualifications / extracted qualifications | 3 / 0 |
| Extracted constraints | 1; expected categories were `AGENT_CAPACITY` and `CONFLICT` |
| Accepted exact source spans | 2 / 2 |
| Unanchored candidate(s) | 1 dropped and represented as a clarification |
| Clarification items | 3 |
| Readiness | `INCOMPLETE` |
| Model selection / feasibility claim | None / not established |

The output is technically parseable and fail-closed for unanchored claims, but misses all expected agents and roles and does not recover the full expected constraint set. This is a failed extraction-quality smoke. One sample is not a general model-quality estimate. No further live inference was run.

## Synthetic evaluator result

The deterministic fixture scored 1/1 case with fixture-defined agent/role/category matches, 12/12 exact source spans, and 2/2 expected unknown-value checks preserved. The separate end-to-end synthetic state-transition demo completed at `results/software-team-complete-demo.json`: one blocking clarification was resolved by an explicitly synthetic response; three roles, three qualifications, two constraints, and review events were retained; validation reported zero structural errors and readiness was `READY_FOR_HUMAN_REVIEW`. Mathematical feasibility remained `NOT_ESTABLISHED`, and model/solver readiness stayed false. These are synthetic contract checks, not human labels, academic validation, or model accuracy. The 11 other synthetic cases have no model output and remain `NOT_RUN`.

## Next step

Improve extraction quality using targeted mocked/provider-contract regression cases first, then run a reviewed synthetic suite with per-field precision/recall and provenance checks. The current suite contains 15 core module tests and 4 evaluation/demo tests. Do not expose the module as a user-facing API or claim E-CARGO formulation support until expert-reviewed mappings and acceptance criteria exist.
