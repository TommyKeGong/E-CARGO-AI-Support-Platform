# Fixed 26-source reviewed SQL catalog batch diagnostic plan

Before testing, independently author 26 distinct synthetic-text artifacts,
one exact excerpt each. Batch A sources 0–19, batch B 20–25. Each source
independently explicit recipient one; source 19 (A) and 25 (B) also two.
Predeclare four gates:

1. One 26-source L1 catalog denied; duplicate identity, conflicting edition
   and byte-identical artifact across batches denied by metadata comparison.
2. One dedicated target A with 20 releases: a disjoint B rotation without
   explicit retirement fails with zero DB change. Correct retirement list
   may produce a plan but must not be applied; wrong plan approval fails.
   A failed rotation cannot alter other rights. No result is cumulative
   under a single active 20-source catalog.
3. Two independent targets A/B can each install their separately authorized
   catalog via actual dry-run and separately confirmed apply. Before apply
   every DB empty; wrong plan or artifact change leaves DB intact; replay
   same approved operation is no-op. Verify all 26 distinct source IDs
   via exact token search/fetch for one, scoped recipient two only expected
   two sources, old/wrong/unknown ID and other-target query denial.
4. Withdraw recipient one's B grant for source 20 through actual operator,
   verify next live calls deny fetch/search for it, source 25 and all A rights
   preserved. Both DBs private disposable, zero model calls, no query merge,
   cap raise, real source or production system.

This is a correctness and lifecycle diagnostic, not another retrieval latency
experiment, real academic quality evaluation or complete corpus release.
