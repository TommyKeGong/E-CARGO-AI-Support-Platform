# Prospective independent six-source semantic retrieval evaluation

2026-12-31. Model/dependency acquisition may precede evaluation; no actual
ranking on the new question bank before this protocol. Exact B 284 public
licensed author prose items, six sources. No private corpus, network inference,
generation or user-principal grants. New author and independent review agent
had no access to previous ranking outcomes/no candidate tuning. They authored
27 English non-formula questions (22 positive, five topical no-answer controls)
and reviewed designated support against exact release. Added one pre-ranking
sufficient alternative (HX15) from reviewer. Labels not exhaustive nor expert
gold. Six known direct/partial historical overlap questions HX16,HX17,HX19,HX20,HX21,HX22
are **excluded from primary** (21 questions, 16 positive, 5 controls).
Full 27 reported only as secondary sensitivity. Remaining wording fresh,
not a claim of source/family-disjointness or human-authored benchmark.

Fixed untrained arms, no tune on these labels:
1 current BM25 (production comparator)
2 official sentence-transformers/all-MiniLM-L6-v2 Apache-2.0 quantized ONNX
  model_quint8_avx2, revision 855bcf54d21334332f75db10bdd48970ff0ef547,
  upstream LFS SHA b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21.
  Official tokenizer, 256 max length, full attention-masked mean pooling,
  L2 norm, CPU only, batch8, max2 intra-op, one inter-op thread, no remote code.
  Dense over body only; exact per-item embedding bound to release digest and
  evidence ID; authorized set only passed to ranking/scoring.
3 existing equal RRF BM25+dense k=60, current fusion logic. Exact identifiers
  still scoped by EvidenceService, same rights and no hidden document influence.
  Dense scores cosine, no arbitrary heuristic threshold or domain rules;
  controls may yield unrelated results and retrieval is not answer generation.

Same top5/<=3/1500-char greedy packing across all arms. Compare full evidence
groups and complete, MRR, scope/budget ceilings, per-question gains/losses,
negative controls, CPU RAM and timings (cold model/index cost separate from
warm per-query encoding/retrieval). No external provider; actual model used
locally for vectors only, no host answer quality. Evaluate one pass then
repeat exact released evidence and compare stable ranks. Adoption gate:
hybrid (predeclared primary candidate) improves primary packed complete
strictly, does not decrease top5 complete, does not increase nonempty
no-answer controls; no operational adoption without rights-scoped wire
tests, measured resource overhead and a separate review. Dense is comparator
only, not post-hoc substitute. B lexical stays default if no gate pass;
do not tune thresholds on this bank. No global permission to index private
source rows, no client access change.
