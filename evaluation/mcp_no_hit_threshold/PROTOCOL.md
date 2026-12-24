# NT1: frozen post-BM25 empty-result diagnostic

Diagnostic only; never alter deployed ranking, authorize new material or call a model.
Final questions are independently authored using source bibliography without reading
rankings; another independent reviewer determines whether the six-source corpus
actually supplies answer evidence before ranking. The execution worker does not
see labels or author evidence notes. No tuning after seeing questions/results.

- Baseline: existing `EvidenceService` BM25 implementation, exactly the current
  ranking and Top5 order, same principal, independently frozen 384 approved
  passages from six exact licensed editions (P2 bank; local experiment permission
  only, never an external host grant).
- Candidate: one fixed postcondition for non-identifier queries. Use the code's
  existing `_tokens`, unique qualifying terms with length >= 3 and at least one
  alphabetic Unicode character. Corpus field representation for candidate terms
  is exactly lexical's title, text, DOI, ISBN fields. Set document incidence;
  N and df from authorized pool only. Term weight 1+ln((N+1)/(df+1)); unknown
  term df=0 contributes to denominator. A current Top5 item qualifies iff
  it overlaps at least one term with 0<df<=N/3 and the fraction of weighted
  qualifying query terms present in that item is at least 1/3. If no item qualifies,
  return empty, otherwise retain entire original Top5 list unchanged, including
  nonqualifying items. No qualifying query terms means empty. No reranking,
  additional search, query rewriting or altered candidate pool. Preserve baseline
  DOI/ISBN resolver behavior for explicit identifiers. Error returns no evidence,
  separately flagged; never count internal errors as successfully suppressed.
- Four separately frozen strata, six each: supported related; same topic but
  insufficient evidence; explicitly unrelated; missing referent. Independent
  reviewer labels source and approved-pool sufficiency, not simply topic.
  Primary: zero newly emptied independently confirmed supported questions,
  and each unrelated and missing-referent stratum reduces prior nonempty results
  by at least half (when baseline nonempty denominator is >0). Report count and
  proportion for every stratum, plus baseline/candidate empty counts; same-topic
  insufficient reported separately, no optimization target. Failure on any
  primary requirement means no adoption. No statistical generalization or claim
  of answer correctness from an empty/nonempty retrieval decision.
- Reconstruct approved P2 bank from exact versioned sources and compare metadata
  against frozen P2 bank receipt, no new data collection or authorization.
  Local in-process only, no SDK wire/host/database/provider. Two byte-identical
  executions of fixed query list show deterministic replay, not independent samples.
  Output only q digest, candidate ID/metadata, rule booleans/counts and error status;
  no query or excerpt text. No rank-dependent label changes, no additional trials.

Synthetic checks must cover baseline empty, qualifying term absence, OOV
weight denominator, authorized-only df, unchanged full baseline list and order,
known/unknown identifiers, error fail-closed. Frozen query list SHA is supplied
by team lead after independent annotations are frozen; the runner must refuse
an unexpected question hash and any identifier-bearing main question.
