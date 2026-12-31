# Frozen six-source ranking experiment, 2026-12-31

Purpose: compare general lightweight retrieval over the exact 284 B excerpt
release (SHA 62f586aec3334733a12563f7a54c2d4031f0264236dd08659d6dfc03abb9cb4c).
No model, corpus expansion, privileged text, private user data or live grant.

Question splits predetermined before new methods run: E2 development/tuning
(27 existing prompts); E3 locked validation (28 existing prompts) excluding
any cross-split normalized exact duplicates or token Jaccard >=0.80; P1,
P2 narrow, CE1 A/B additional independently labeled historical diagnostic
suites (never tune). P2 broad is single-source location diagnostic, not
semantic accuracy; no duplicate CE1 reviewers pooled. These are historical
nonexpert labels and published prior corpus-only aggregate results were
known; not a prospective blind or statistical generalization result. No
individual new candidate result available before this protocol.

Predeclared fixed arms:
- current title+body+identifier BM25, production baseline, unchanged.
- body-only BM25, historical strong lexical comparator.
- field-normalized BM25F: English general function words excluded,
  Unicode NFKC/casefold, body weight 1/title weight .25, corpus field length
  mean, b=.75, k1=1.2; IDF across authorized title/body document presence.
- char TF-IDF cosine: Unicode NFKC/casefold, padded word character trigrams
  (general non-stopword words), body+title weighted by adding .25 title
  term frequency, log frequency, IDF over authorized documents, minimum
  cosine .12 predeclared. No hand-mapped terms or answer-derived synonyms.
- equal RRF field BM25F + char TF-IDF, top20 of each arm, k=60.
  Explicit DOI/ISBN queries retain existing lexical behavior in every new arm;
  exact-match scoping remains enforced by EvidenceService, no hidden rows.
  No learned weights, no external model download. No corpus/source-specific words.

Selection: freeze winner on E2 only using descending packed-complete,
packed-group count, top5-complete, top5-group count, ascending nonempty
unanswerable controls, and deterministic preference baseline then body then
field then char then RRF on ties. E3 evaluated once afterward; compare all
arms transparently for diagnosis but no reselection based on held-out data.
Recommendation gate: elected candidate E3 must strictly improve packed
complete, not decrease top5 complete, not increase nonempty controls;
no qualitative claim based on P1/P2/CE1. Others remain experimental.
Budget: exactly top5 listings and greedily pack <=3 passages <=1500 chars
using the same IDs/text/order rules across arms. Positive coverage ceiling:
count groups satisfiable by any available excerpt alternative; oracle
complete coverage is a ceiling irrespective of candidate rank. Report
retrieval conditional on available complete groups, per-question complete
wins/losses and group differences, source location, rank median/p95.
No query or answer text in stored receipts; publish IDs and group counts
only. Compare repeated deterministic outputs excluding timing; latency
measured in-process with no DB/TLS, no production capacity claim.
