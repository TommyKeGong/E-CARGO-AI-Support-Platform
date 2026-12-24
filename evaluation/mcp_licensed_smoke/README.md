# Two-paper evidence-only MCP smoke (December 24)

**Result:** a real SDK client received evidence over loopback Streamable HTTP from a
disposable SQLite index, using the same read-only service as the synthetic preview.
Article bodies, embeddings, and database files are not shipped in Git.

| Actual client turn | Expected support / outcome | Observed |
|---|---|---|
| Role productivity assumption and applicable work | Adaptive assignment paper, PDF p. 11 | Rank 1/4, fixed excerpt/hash and page match |
| Follow-up about tightly coupled workers | Same paper, PDF p. 11 | Rank 1/4, different passage; overhead/discount factor in source |
| Switch to the construction training paper's cost unit | Training paper, PDF p. 2 | Rank 1/4, source specifies days, not dollars |
| Unknown explicit DOI | No eligible source | 0 results |
| Training-day to USD conversion | No conversion in the paper's four released intervals | 4 topic-related passages; none supplies the conversion |

Five queries and 16 fetches (21 tool calls), eight edition-checked excerpts in total,
zero sampling callbacks and no platform-side generation. Every returned item's text hash,
publisher URL, page, version-scoped ID and license are checked. PDF links were obtained
from the publisher and both PDFs downloaded successfully; an external AI host was not used.
These are hand-chosen, targeted cases. The host explicitly supplies the DOI even on the
follow-up; no automatic conversation rewriting, semantic answer accuracy, full-corpus
retrieval gain, or external-host connection was tested. Search returns relevant evidence,
not a verdict on whether that evidence sufficiently answers a question.

## Exact inputs and rights

- [Adaptive Group Role Assignment for Reducing Project Makespan](https://www.mdpi.com/2076-3417/16/20/10298)
  by Yin Sheng, Haibin Zhu, Xiaopeng Huang and Yuhang Zhang (2026). Official 35-page
  publisher edition, DOI 10.3390/app162010298.
- [Multi-Role Collaborative Behavior in the Construction Industry through Training Strategies](https://www.mdpi.com/2075-5309/13/2/482)
  by Xue Yan, Ruisi Yang, Heap-Yih Chong and Minyu Feng (2023). Official 16-page publisher
  edition, DOI 10.3390/buildings13020482.

Both articles' publisher notices link to [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Only eight reviewed prose intervals are released to the **local** test client: no figures,
tables, raw pages or unrelated licensed/private material. Returned attribution names the
authors, source, license and normalization; page-level text stays inside the disposable DB.

## Reproduce

Use a fresh Python 3.12 virtual environment. Obtain the two publisher PDFs separately using
their article pages' PDF buttons; save as `agra.pdf` and `training.pdf`. Do not substitute
another version: PDF and passage hashes are frozen in `manifest.json`. The script performs
no download and refuses input files or extracted passages whose hashes do not match.
From the repository root:

```sh
python -m pip install -r backend/requirements-mcp-sql.txt pypdf==6.21.4
python evaluation/mcp_licensed_smoke/run.py --pdf-dir PATH_TO_THE_TWO_PDFS --receipt local-receipt.json
```

The script builds only a temporary database, starts an ephemeral loopback listener,
calls the two tools over HTTP, writes a metadata-only receipt at the specified path,
then stops and closes its own resources. Prose intervals are fixed Unicode codepoint
offsets in a normalized physical page (NFKC, whitespace, line-end hyphenation).
No external inference, production database, running Qwen or other AI accounts are used.
