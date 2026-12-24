# T3 frozen reranker experiment

See PROTOCOL.md (freeze SHA 335228c4568f66e6c0afaff2a19479270e5f1d35c912b49f3664a7a454328048). Two fresh isolated native PG clusters; actual protected official SDK baseline search/fetch and separate private Top20 authority rechecks. Reranked order is research-only. Actual fresh SDK fetch of the research candidate Top5; nothing changed in the default route. The job-specific temporary reader has a new local loopback-only test fixture release; no live host or external transfer entitlement. The second ungranted reader returned zero. Source rights/edition/raw offsets and hashes reconstructed from exact six published local PDFs through pinned T2 bank module; each candidate text was rechecked against that approved bank before model input. No model or files sent to external services. Neither raw nor scored receipts contain passage text, token arrays, vectors or credentials.

Pinned offline model artifact upstream is Apache-2.0 cross-encoder/ms-marco-MiniLM-L6-v2 revision 233902d25c440f23af6f7d6e94d2946bac0bee0a. Model binary not stored in Git. Model-only invented smoke (4 pair evaluations, 2 batches, finite and exact repeated scores), 11 pure synthetic tests, ruff clean. The original rank source AST matches T2 diagnostic except final depth 20. T3 runner revision b5366c30460ae4eeec413651a5c16f8559a3b63735fc928d6c2b4b4d3681e19d froze before real ranking, after job-specific authorization and strict gate checks; the previous c014e195... runner differed only in authorization setup/control/gate checks, not ranking or inference. No qrels read in runner. Source-reference coordinate metric (rather than mapping whole excerpts to labels) preselected to follow the independent V1 review geometry.

## Replay and actual operation costs

Raw seals: real-first.json 97b5e6016c65ef4406a457c4b807654a08129feb6d96dd41f634539e685d69de and real-replay.json e7c73bda11179ed333724d808c59bd34b8c9e18d5ac28b1722dde61e009ed36b. Both passed 20 cells, serial and fresh. Frozen compare.py (9484491c...) accidentally retained the explicitly timed T2 field `diagnostic_ms_including_rechecks` because it does not end in `_ms`; structural diff showed 20 scalar time differences and no other differences. Keep timing-observed.json as originally produced (false). compare_live.py (e85eb998...) explicitly excludes that single time field, unchanged validator/summary, and score_coordinates_live.py swaps only its import. timing-live.json proves exact non-timing replay, including ordered candidates, actual packs, authorization/fixture controls and operation counts.

Per run: 20 actual search, 100 baseline +100 reranked fetch, 400 private depth candidate rechecks +400 immediate cross-encoder authority rechecks, 400 scored pairs in 100 batches. Additional control traffic separately: two tool lists, eight negative auth HTTP requests, six negative diagnostic auth calls, two ungranted-reader searches (no results); initialization and SDK session overhead not counted as calls to search/fetch. 384 local dense indexing calls; diagnostic and public hybrid searches separately compute existing query embeddings, not billed as model answer calls. Zero external inference or generation. Actual replay peak process RSS 1.37 GiB (includes setup, dense and cross-encoder); not system-wide or incremental isolated model memory.

| mean per question (ms) | BM25 first | BM25 replay | Hybrid first | Hybrid replay |
|---|---:|---:|---:|---:|
| existing public search | 68 | 53 | 221 | 272 |
| private rank + candidate rechecks | 179 | 109 | 284 | 367 |
| baseline public fetch total | 319 | 269 | 286 | 274 |
| extra authority rechecks | 143 | 75 | 77 | 62 |
| local cross-encoder inference wall | 912 | 661 | 581 | 735 |
| process CPU inference | 1835 | 1324 | 1165 | 1485 |
| reranked public fetch total | 245 | 226 | 225 | 263 |

Timings are measured local spots on one serial machine, not confidence intervals or production latency. Both candidate ranking arms share exact same original pool; do not add baseline measurement to candidate product latency or treat a private diagnostic ranking as an existing public API. Both modes changed Top5 ordering in 10/10 and pack ordering in 10/10. Ordering change is not quality improvement.

## Independent coordinate scoring and outcome

After both raw files were sealed but before scoring, V1 independently developed coordinate scorer updated page validation (allow receipted empty pages), bounded oracle work and optional original source-reference identity metadata. The original T3 pins rejected the new file bytes before loading labels. The V1 reviewer reconstructed original byte-identical files, now archived under `frozen_v1_compat/`. Independent newer stabilized version archived under `frozen_v1_bounded/`; both pinned privately before viewing T3 target quality. Parent approved scoring both versions without changing source references. Complete page sidecar contained 155 positive-length pages, zero empty pages; old adapter succeeded unchanged, no filters. Both geometry versions produce identical normalized bank-span identity SHA96a6b189a8fb4589a9205f55fb0dedb3767c6dfb9fa286551276bed7d971659e and independent review-reference identity SHA48b133e1d2a21c56addbbce5fce57790bdc879e605463cc0c0f77ffa40afc01b; six positive/negative synthetic truth predicates each, 40 metadata score rows per version exactly equal on quality semantics, zero indeterminate oracle verdicts, 16 completed budget witnesses verified against exact original geometry. Full quality receipts separately preserved; source labels unchanged and not human gold. No results-based parameters or label revisions.

| Source-coordinate reviewer | Pool | Top5 complete original → cross | Final pack complete original → cross | Final pack complete groups original → cross | Same K20 affordable complete | Full authorized pool affordable complete |
|---|---|---:|---:|---:|---:|---:|
| Author (18 groups) | BM25 | 0/8 → 0/8 | 0/8 → 0/8 | 0/18 → 0/18 | 0/8 | 1/8 |
| Author (18 groups) | Hybrid | 0/8 → 0/8 | 0/8 → 0/8 | 0/18 → 0/18 | 0/8 | 1/8 |
| Independent AI (20 groups) | BM25 | 0/8 → 0/8 | 0/8 → 0/8 | 0/20 → 0/20 | 0/8 | 1/8 |
| Independent AI (20 groups) | Hybrid | 0/8 → 0/8 | 0/8 → 0/8 | 0/20 → 0/20 | 0/8 | 1/8 |

Source location in final pack rises from 7/8 to 8/8 for both reviewers/modes. Partial mean best alternative character coverage in final pack (not answer accuracy): author BM25 0.00%→4.11%, hybrid 4.11%→4.11%; independent BM25 2.20%→4.11%, hybrid 4.11%→4.11%. Independent Hybrid Top5 actually declines 6.31%→4.11%. Exact complete group count is zero in all four Top5 and pack comparisons. Both unsupported scope controls returned nonempty Top5 each time, not evidence of answer support. No actual answers generated. The K20 oracle itself cannot recover any complete positive here, so a reranker restricted to these pools cannot produce complete support regardless of ordering.

Conclusion: the one predefined generic cross-encoder changes ordering and can help source location/partial overlap, but it delivers no complete question/group gain at held budgets and adds measured CPU/latency. Do not adopt as default. The chief diagnostic bottleneck is admitted evidence coverage for these new source-reference questions and the candidate pool, not proven model or reranking inferiority in general. No E-CARGO theory gain, private 26-document result, production latency or human answer-quality claim.

Quality original receipt SHA 2a847f9fc2ea57bcaa2b2a8dc3384b75d993ce0b93293f7bbefcc76d6d688aaa; bounded SHA ccddc9097eaa0e528794b2f4051af6c85f81b5d6fdd720b51f19e5dafe442c84; geometry-equivalence SHA 89c01622e35d2debc0a2da77171d368f9e73b73abf1af9bedacc8e9e970f4b85.
