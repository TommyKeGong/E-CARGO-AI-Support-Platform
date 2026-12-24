# NT1 post-BM25 threshold diagnostic

See pre-rank [protocol](PROTOCOL.md). The experimental runner is not a
production service or a public deployment, uses no model or PostgreSQL, and
does not modify the retrieval implementation. The fixed screened local bank
is the prior P2 384-passage scope, not a release grant for any external host.
The query-only file and hash were supplied after independent review was
frozen; this runner never opened the independent labels or author strata.

Synthetic tests:
```sh
PYTHONPATH=backend python -m unittest discover -s evaluation/mcp_no_hit_threshold -p test_gate.py -v
```

Actual replay with the separately approved local source bank already staged:
```sh
PYTHONPATH=backend python evaluation/mcp_no_hit_threshold/run.py --questions evaluation/mcp_relevance_gate/query_freeze/query-only.jsonl --question-sha256 dd26f9d94c664574973b7a6802c336df8abf962bbfd3c58e7c5707d2d9a40948 --output evaluation/mcp_no_hit_threshold/ranking-first.json
```
Repeat independently with a separate output filename, compare bytes. The
P2 loader checks fixed prior source/offset/edition/hash and reconstructs
the original approved metadata-only bank. No source bodies enter outputs.
The 24 query rows in both actual receipts have status ok, no errors;
baseline returned five passages on each. Candidate retained exactly the
unchanged five rows for NT05 and NT13 only, emptied the other 22.
This is a drastic effect, not a performance claim; only independent
pre-frozen source sufficiency and strata can answer whether the primary
safety and specificity thresholds are met. Both actual receipts had
identical SHA-256 (see replay-receipt.json). Neither replay is a new sample.
No tuning or threshold change was made after results. Labels and question
classification remain with the independent scorer.
