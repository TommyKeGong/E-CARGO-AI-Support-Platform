# Evaluation runners

Reuse the existing runners instead of duplicating pipeline logic:

- [`../reliability/run_eval.py`](../reliability/run_eval.py) validates and filters the cross-mode matrix and optionally runs a serial, bounded local Literature QA or Research Agent request. Live mode caps the request count at five, supports a per-request deadline and output-token limit, kills a timed-out local worker, and emits sanitized JSON plus optional allowlisted CSV metrics. It never writes generated answers or evidence text.
- [`../phase3/run_retrieval_benchmark.py`](../phase3/run_retrieval_benchmark.py) compares dense and experimental retrieval strategies using a read-only database transaction and exports detailed JSON/CSV. Its current target labels are automatically proposed and its metrics are provisional.
- [`../phase3/profile_qwen.py`](../phase3/profile_qwen.py) profiles a small number of local Qwen generations; do not run it as a batch benchmark without reviewer-approved cases and explicit bounds.

Offline matrix validation, JSON and CSV export:

```powershell
python evaluation/reliability/run_eval.py `
  --split all --limit-cases 80 --modes all `
  --output evaluation/results/matrix-validation.json `
  --output-csv evaluation/results/matrix-validation.csv
```

A live check must be explicit and serial. Use one or two selected cases, a strict deadline, and a low output-token bound. Check the local database and Ollama state first. Stop after a timeout or provider failure; do not retry automatically. The current run outputs are described in [`../results/README.md`](../results/README.md).
