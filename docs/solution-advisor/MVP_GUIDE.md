# Solution Advisor Local MVP Guide

## Scope

This is an isolated local CLI prototype for one vertical slice: user description → typed candidate extraction → exact-source checks → deterministic validation/readiness → clarification items → review-event support. It is not wired to FastAPI, the frontend, academic retrieval, PostgreSQL, or hosted Cloudflare resources. It does not generate a formal E-CARGO/GRA/GMRA formulation, run a solver, or claim a feasible solution.

The current extraction schema and candidate records are generic engineering representations. See [the domain contract](DOMAIN_CONTRACT.md) before interpreting them as E-CARGO theory.

## Run deterministic synthetic fixture

From the repository root in the existing backend Python environment:

```powershell
$env:PYTHONPATH = "backend"
python -m app.solution_advisor.cli --case software-team --provider fixture --output evaluation/solution_advisor/results/software-team.json
```

The checked-in case descriptions and fixture extraction are synthetic software-team examples. `--simulate-review` is available only with the fixture provider and is explicitly marked synthetic in the output; it is not a real user approval.

## Optional local Ollama smoke

Use only a locally authorized Ollama endpoint. The CLI defaults to loopback and enforces a 30-second provider timeout and 768 output-token ceiling:

```powershell
$env:PYTHONPATH = "backend"
python -m app.solution_advisor.cli --case software-team --provider ollama --model qwen3:4b --base-url http://127.0.0.1:11434 --output evaluation/solution_advisor/results/software-team-qwen-smoke.json
```

The output contains structured state and safe inference metadata; raw model output is not written. A completed request only verifies technical execution. It does not establish useful extraction quality.

## Evaluation and tests

```powershell
$env:PYTHONPATH = "backend"
python -m unittest backend.tests.test_solution_advisor
python -m unittest evaluation.solution_advisor.test_score evaluation.solution_advisor.test_demo
python -m evaluation.solution_advisor.score --output-dir evaluation/solution_advisor/results
```

Run the complete synthetic state-transition demo (fixture extraction, a clearly synthetic clarification answer, synthetic review events, and a JSON export) with:

```powershell
$env:PYTHONPATH = "backend;."
python -m evaluation.solution_advisor.demo
```

The export marks all demo responses and review events as synthetic. A `READY_FOR_HUMAN_REVIEW` result means only that the blocking intake clarification was answered in the demo; mathematical feasibility and solver readiness remain false.

Scoring uses synthetic engineering fixtures, not human gold. Missing case output is reported as `NOT_RUN`, never scored as a failure. Do not interpret fixture score as model accuracy.

## Data and safety boundary

- The CLI accepts only bundled synthetic case IDs; it does not ingest documents or connect to the academic database.
- Export paths are restricted to `evaluation/solution_advisor/results/`.
- The Ollama adapter is local only for this prototype; no online provider, external evidence transfer, or secret is configured here.
- Do not place real personnel, business-confidential, or private research data in the synthetic fixtures or tracked results.
- No API exposure, deployment, database writes, migrations, embeddings, or Research Copilot changes are part of this prototype.
