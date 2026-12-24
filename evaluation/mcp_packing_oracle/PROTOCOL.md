# T1 structural packing diagnostic (post-hoc oracle, not a retrieval method)

Scope: unchanged R1 frozen 16 semantic families, 2 rewordings each, raw and
identifier-stripped, BM25/dense/hybrid. This is metadata-only post-hoc
diagnostic after R1 rankings exist; never train/tune an algorithm or revise
R1/P1 labels/score. Use the original independent AI reviewer R1 qrels
SHA 98663843a0e5c882b745cc20a482ccf59cbb2fa8d8117150befe2c97a7ba941e,
approved corpus metadata SHA
e94bce4aecc00c309fec6e881fb58b1000c493d20d16c65ca530e4c4d9f63906,
first/replay R1 SDK receipts SHA
cdf9a85a09e617b2546b9141f109d0d2295739126cbbfa0fcb2bdf0fb3f041a8.
Receipt schema inspected prior to defining this diagnostic, no oracle
computed before protocol. No PDF or original excerpt text, LLM/embedding/
database/host calls or publication; no P2 involvement. Scope is the actual
approved per-source pool for each R1 DOI, not all E-CARGO literature.

Validate all 315 alias metadata uniqueness/DOI, edition/page and normalized
Unicode length (end-start) and SHA. Validate all 192 query rows (16 families
×2 wordings×2 conditions×3 methods), exact Top5 search/fetch alias and evidence
ID correspondence, verified fetched records, packed subset and claimed count/
length, confirmed single-source scope and authorized pool count. Reject
unexpected status, duplicates, foreign DOI/alias, inconsistent length or SHA.
Do not score separately enumerated 60 functional control rows (not same family
answer qrels). Match first/replay exactly by keys/rank/pack/cost and compare
derived diagnostics independently; byte-identical receipts are expected
but actually verify both. This replay validates metadata analysis and
ranking determinism in prior receipt, not a new retrieval/model call.

Qrels: required evidence groups AND together; each group is OR of one or
more minimal jointly sufficient alias sets; every alias within a set is
needed. Zero alternatives means that group is unsupported in the approved
pool, not vacuous success. A family is structurally complete only if all
required groups are satisfied; never assume semantically sufficient answer.
The actual raw and stripped condition labels are unchanged; A/B are
correlated alternate phrasings, not independent 32-family sample.

Exclusive full-question failure decomposition:
1. pool_missing: at least one required group has no complete qualifying
   alternative among the approved source pool.
2. top5_missing: all required groups available in source pool, but at least
   one group absent in union of actual verified Top5.
3. top5_budget_impossible: Top5 union covers all groups, but no selection of
   at most 3 excerpts and total <=2400 Unicode codepoints covers all.
4. recoverable_pack_miss: same Top5 contains a feasible <=3/2400 complete
   selection, yet actual mechanically packed IDs are not complete.
5. actual_complete: actual mechanically packed IDs cover all groups.
Retain all group-level stage flags irrespective of exclusive row classification,
so partial pool rows can show reachable/missed groups without suggesting
complete recovery. Split recoverable misses by whether any complete selection
exists within the first three rank positions under original budget
versus whether every feasible complete selection needs rank 4 or 5. Report
which ranked positions selected by oracle; no candidate expansion, re-ranking,
text shortening, new source, substitutions from outside Top5 or model.

For each method/condition/wording row, enumerate all Top5 subsets with <=3
items and <=2400 total chars (at most 26 subsets before char pruning including
empty). For each use original frozen OR-AND labels; objective:
(1) complete question first, (2) number of distinct required groups covered,
(3) minimum Unicode chars, (4) lexicographically smallest sorted real evidence
ID tuple. No information about language-model comprehension or citation
entailment. This is an inaccessible hindsight optimum, not a proposed
deployable oracle or attainable performance. Subsets may include zero IDs;
duplicate group coverage counted once. If an answer requires multiple spans,
individual relevant fragments don't count unless all spans in an alternative
are selected.

Using exactly same verified Top5 and labels, repeat with item budgets
1,2,3,4,5 at fixed 2400 chars and separately with no character constraint.
Maximum 32 subsets inclusive of empty at k=5. Report complete rows and total
covered label groups, plus feasibility/resource-shortage decomposition:
if Top5 union complete but k3/2400 impossible, compare k3 uncapped and
k5/2400 to separate item cap and character cap (or jointly restrictive).
Always show actual mechanical pack result separately; budget curves are
only structural upper bounds. Costs are the sum of the fetched preexisting
excerpt lengths, not prompt/token/latency estimates. No claim that changing
a budget yields better semantic answers.

Aggregation: for each method×condition 32 rows (16 paired families), show
full/partial group totals, five exclusive classes, rank-4/5 dependency and
minimum position. Also count semantic families for which both, one or neither
wording are structurally complete at actual packing versus original-budget
oracle. Provide per-query rows, method/condition tables, paired condition
comparisons and budget CSV/plot. Never treat 192 condition/method repeated
rows as independent samples or infer general benchmark/model reliability.
The original AI reviewer labels are pre-ranking, scoped, not professor/human
gold and may miss alternatives: computed upper bounds refer only
to designated evidence; not an absolute bound on genuine evidence or answer
quality. No citations verified semantically, no answer correctness measured.
