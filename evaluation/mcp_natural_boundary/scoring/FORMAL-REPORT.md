# V3N natural-question transfer: no complete-evidence gain

Both original-source reviewers were independently frozen before actual query
execution (10 complete-support questions and two partial-support questions
each; 33 and 28 labelled points respectively). Questions are title-conditioned,
non-formula natural English from an independent AI author, not sampled human
queries. No revision of any question, label, cut or ranking occurred after
unblinding. The corpus is the exact V2 jointly reviewed 37 parents/three sources,
74 children and 17,695 Unicode characters per arm, BM25, top five retrieved,
three-excerpt/2400-character delivery. No generation and no external transfer.

Four real isolated PostgreSQL/official MCP SDK builds in AB BA order reproduced
exact rank/pack results per arm; all negative checks passed. Raw capture SHA
51933dc4afec1b8b112f1eecdbbda9c2435117797503c8d1f813897563669706,
timings 8fd9f99670ef5510b1aaa806e546ea8acb1edba73ed49b75bc1e9a56310184a2,
resources 44fe747f206e30a15f373e2d42718d984918f7a03ed3a526b4d990ae3ed9fb9a.
Wrapper and all eight lower-layer code pins verified. Only one independent
rank receipt per arm is scored; replay verifies determinism, not additional
independent question observations.

The strict machine score core was frozen before opening reviewer judgments:
manifest SHA 68db4e3b5060daa1b830b5aa19e821f3cc66564079d44409ada4b1010389acde;
all three files still verify. Separate source adapter verified both reviewers'
90 total explicit support-range references (44/46), exact PDF page hashes and
37 parents/148 child coordinates: verified-inputs SHA
be80efd5638569fa2769c80100393d87dad56a415d4948506089dff50915354a.
Wire adapter SHA 55f4a9e61130e0d762ea0405bac9bb54b649558feb3ef1666602c587ee50ce71.
The first adapter trial recognized that this resources schema uses `exit`
rather than `exit_code`; fixed only the field name before any score was created.
All five output files were independently rescored byte-identically.

| Measure | Review A arm A | Review A arm B | Review B arm A | Review B arm B |
|---|---:|---:|---:|---:|
| Complete evidence Top5, all Q | 0/12 | 0/12 | 0/12 | 0/12 |
| Complete evidence packed, all Q | 0/12 | 0/12 | 0/12 | 0/12 |
| Complete packed, complete-support subset | 0/10 | 0/10 | 0/10 | 0/10 |
| Exact labelled points Top5 | 2/33 | 6/33 | 2/28 | 6/28 |
| Exact labelled points packed | 2/33 | 1/33 | 1/28 | 1/28 |
| Complete-support questions in full bank | 10/10 | 10/10 | 10/10 | 10/10 |
| Full-bank <=3/2400 complete oracle | 2/10 | 3/10 | 1/10 | 5/10 |
| Top5 <=3/2400 complete oracle | 0/10 | 0/10 | 0/10 | 0/10 |
| Correct source+edition hit, ranked/packed | 12/12 | 12/12 | 12/12 | 12/12 |

All questions score as paired ties for completeness; zero complete evidence
does not mean zero semantic relevance. Both reviewers see increased
strict Top5 known-point coverage from B, not increased delivery completeness.
Review A's packed points decrease by one; review B's are unchanged. Partial
questions remain partial even if any known claim is retrieved; both have
nonempty packs in both arms, not a hallucination judgment. No insufficient
or uncertain question was labelled in this set; no operational row failed.

Full-bank geometry oracle before ranking was sealed as
54153b20dcb4c095907adb0dc939d145ae6eea24c2e5629cb2f4c9441129e2c2.
This proves greater theoretical complete-coverage headroom for B under the
same count/char budget in these labels but does not prove actual retrieval
quality; the Top5 oracle could not assemble a single complete question.

## Source strata and sensitivity

All three source clusters have zero fully covered questions in both arms
under either reviewer. Packed known-point B−A directions:

| Source (4 questions each) | Review A | Review B |
|---|---:|---:|
| AGRA | −1 | −1 |
| Privacy | 0 | +1 |
| Maintenance | 0 | 0 |
| Leave AGRA out (8 questions) | 0 | +1 |
| Leave Privacy out (8 questions) | −1 | −1 |
| Leave Maintenance out (8 questions) | −1 | 0 |

The direction of the secondary packed point metric is source-dependent;
the zero primary completeness difference survives every source exclusion.
There are three clusters, not twelve independent studies, and no claimed
statistical significance or superior alternative.

## Measured retrieval costs

First arm executions each had 12 query searches and 60 ranked fetches, 48
query searches and 240 query fetches across four builds; additionally 4
anonymous checks, 4 control fetches, 12 control searches. These are not
multiplied by the two reviewers. Packed character totals for 12 queries:
A 8462, B 9228, both within identical per-query budget.

| Build | Search ms total | Fetch ms total |
|---|---:|---:|
| A1 | 751.709 | 3310.159 |
| B1 | 958.916 | 4068.906 |
| B2 | 790.757 | 3469.262 |
| A2 | 981.941 | 3930.008 |

All timings came from same build/ID matched actual request counts; no zeros
inserted for missing timing. The reversed timing order illustrates why
these few local measurements are not latency superiority evidence.

**Decision:** the V2 authored tightly scoped question benefit did not
transfer to V3N's more natural questions for the primary metric. Do not claim
sentence partition superiority, promote this variant on these results, or
represent coordinate coverage as answer/model accuracy. Natural questions
need several separate evidence obligations; the current small candidate
and ordinary pack lose them. A separate preregistered retrieval study would
be needed before making wider claims. This negative transfer result remains
useful evidence. No E-CARGO-specific algorithmic result, SOTA, external
release or production change was demonstrated.

Full machine-readable per-query, paired, source/leave-one-source-out and
summary receipts live in formal-results.
