# Qwen Inference Performance

Three sequential, bounded requests used the same E-CARGO definition question and the existing
`OllamaProvider`, evidence selector, JSON schema, and PostgreSQL citation validator. The run did not save answer
text or paper evidence. Each configuration was measured once, in this order; the first call loaded the model,
so these figures are observations rather than a controlled multi-run comparison.

| Profile | Evidence items / chars | Prompt chars / tokens | Ollama wall time | Model load | Eval tokens / generation rate | Valid / invalid citations |
|---|---:|---:|---:|---:|---:|---:|
| Current request settings | 3 / 3,600 | 4,436 / 1,364 | 55.29 s | 6.95 s | 3,383 / 70.73 tok/s | 1 / 0 |
| `think: false` | 3 / 3,600 | 4,436 / 1,364 | 1.87 s | 0.007 s | 101 / 75.63 tok/s | 1 / 0 |
| Reduced evidence context | 1 / 1,800 | 2,556 / 690 | 24.15 s | 0.009 s | 1,802 / 75.08 tok/s | 1 / 0 |

All three returned provider status `answered`. Returned answer lengths were 214, 438, and 112 characters;
answer contents were intentionally not retained. Structural citation validation found one valid selected
database citation and no invalid citations for each profile. Semantic support and answer completeness have
not been human-reviewed, so the faster profile is not declared better or activated.

## Stage timings

Embedding took 27.6 ms and dense PostgreSQL retrieval 20.2 ms for this query. Evidence selection took 0.19–0.33
ms, prompt construction about 0.01 ms, structural/database citation validation 1.13–2.69 ms, and provider parse
plus local overhead was estimated at under 1 ms. Ollama dominated elapsed time.

The existing provider sets `stream=false`, `temperature=0`, a JSON response schema, and a 120-second request
timeout. It does **not** set `think`, `num_ctx`, `num_predict`, or `keep_alive`. The first result had
`prompt_eval_count=1364`, `eval_count=3383`, and `eval_duration≈47.83 s`; the second had 1364 prompt tokens and
101 eval tokens; the reduced-context result had 690 prompt tokens and 1,802 eval tokens. The provider currently
discards Ollama's telemetry envelope; the evaluation wrapper captured only numeric telemetry in this run.

## Hardware and safety

- Model: existing local `qwen3:4b`; no model was downloaded and no global Ollama setting was changed.
- `nvidia-smi` snapshots before/after the sequence showed 37%/41% utilization and 1,415/1,500 MiB of 8,188
  MiB used. `ollama ps` showed no resident model at both snapshots. These snapshots cannot attribute GPU usage
  or VRAM to an individual request; Ollama's request-level load durations are the per-call evidence available.
- Calls were sequential, not concurrent. The local database session was explicitly read-only.

## Decision

The measured `think:false` request was substantially shorter in this one warm/cold-ordered sample, while still
producing structurally valid output. Its answer's semantic support was not reviewed, and one run per setting
is insufficient to establish a safe default. No provider code, model option, environment variable, or deployed
configuration was changed. Follow-up should use multiple randomized repetitions and human claim/evidence
review before considering a production default.
