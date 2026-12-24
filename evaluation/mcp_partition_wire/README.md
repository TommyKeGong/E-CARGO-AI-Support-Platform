# V2W paired partition retrieval

Frozen PROTOCOL.md predates question visibility. Reconstructed only exact independently
approved geometry: three local CC BY source editions (AGRA, privacy, maintenance),
37 parents, 74 children per arm, 17,695 normalized Unicode codepoints per arm.
No raw source text or token samples appear in retained artifacts. Pinned PDF editions,
full normalized pages, parent hashes, child hashes, half-open ranges, disjoint
coverage and exact UTF-8 concatenation verified in memory. A/B have different
length distributions and tokenization, not an identical token budget.

The runner uses the previously verified T2 native PG/actual candidate factory
and read-only database-role helper, but never the T2 ranking diagnostic or
old queries. In-memory study-specific local grants are used only in disposable
loopback fixtures; no external rights or reusable service credentials. Four
separately initialized native clusters in order A/B then B/A, BM25 only,
same official SDK (auto), no synthetic embedding or generation. Each natural
question has one actual search with at most five returned IDs, and at most five
fetches; independently compare canonical listing and fetched document to intended
immutable evidence, then pack up to three/2400 codepoints in rank order without
truncation. ranked_ids are observed standard MCP tool IDs; packed_ids are
local evaluation packing simulation, not an actual host/model context or answer.
Protocol and tool schema digests match across arms. No broad source fallback;
anonymous, separate no-grant recipient, unknown DOI, and revoked-item controls
are verified outside the timed question rows. Any unexpected tool error aborts
instead of writing a misleading partial receipt. Control questions do not prove
abstention or hallucination behavior.

Commands from repository root:

    PYTHONPATH=backend PYTHONHASHSEED=0 ../.venv/bin/python evaluation/mcp_partition_wire/run.py --pg-bin ../pg/bin --scratch .. --out evaluation/mcp_partition_wire/synthetic.json --timing evaluation/mcp_partition_wire/synthetic-timing.json
    PYTHONPATH=backend PYTHONHASHSEED=0 ../.venv/bin/python evaluation/mcp_partition_wire/run.py --pg-bin ../pg/bin --scratch .. --out evaluation/mcp_partition_wire/formal/captures.json --timing evaluation/mcp_partition_wire/formal/timing.json --query evaluation/mcp_partition_questions/queries.json --query-sha 66221b2ed17c545233a34654acb24fb88d72f221590677220b43d6c84bfbb612 --clearance

The second is the specifically authorized query-only frozen path. The independent
gold and reviewer pins are opaque hashes in formal/clearance.json. The runner
author did not access the labels or examine observed rankings. Technical
preaudit captures, begun on initial clearance before the independent review
freeze, were retained separately without scoring or tuning, and were excluded
from formal evidence. Formal repeated runs use unchanged BM25 method, queries
and budget; formal/captures.json contains the four actual run rows and full ID
coordinate map, with timing and aggregate resource receipt separate. POSIX
child process max RSS is not concurrent system memory, not per-arm RSS;
latency includes actual SDK tool-call time, not model generation.
