# Citation Validity and Claim Support

## Structural validity

The current chain has two structural guards: Ollama may return only integer `evidence_ref` values within the
request's selected evidence list, and `CitationValidator` checks each resulting document/chunk/page tuple
against both selected evidence and the PostgreSQL chunk record. The Phase 3 parser regression test confirms
that `evidence_ref=1` resolves to the selected record and an out-of-range `evidence_ref=2` is rejected when
only one evidence item was selected. Existing citation rules were not weakened or modified.

Three local Qwen profiles on the E-CARGO definition prompt returned `answered`; each had one structurally
valid database citation and zero invalid citations. This is a structural result only. The generated answer
text was not retained, and the cited claim was not checked for entailment. Therefore:

| Measure | Result |
|---|---:|
| Structural citation validity in the three measured calls | 3/3 calls had one valid citation |
| Invalid citations in those calls | 0 |
| Semantically supported citations | Not measured |
| Unsupported/overstated claims | Not measured |
| False abstentions / false answers | Not measured |

The existing project-state record separately documents two prior website responses with rendered, structurally
validated citations. Those prior UI results do not substitute for claim-level semantic review in this Phase 3
sample.

## Review queue

`citation_review_queue.jsonl` records the three bounded profile outputs as pending replay for human review.
Generated answers and private evidence text were intentionally omitted from stored results. A reviewer must
replay the same prompt in an authorized local session, inspect each cited source passage, then fill in the
claim-level fields. No automated evaluator is marked human-verified.

The retrieval benchmark also has four unsupported/false-premise questions. The dense evidence selector still
returns two or three chunks for each; that is not itself a false answer, but these prompts need Qwen abstention
checks and human adjudication before false-acceptance rates can be calculated.

## Next evaluation protocol

For each answer, split the answer into factual claims and record: source record exists; cited passage is
relevant; passage entails the specific claim; claim strength is no greater than the passage; numerical claims
match; E-CARGO/RBC/GRA/GMRA concepts are not conflated. Report structural validity separately from semantic
support and correctness. RAGChecker describes fine-grained retrieval/generation diagnosis with claim-level
checks; this evaluation deliberately reports those semantic measures as unavailable until appropriate labels
exist ([NeurIPS 2024 paper](https://proceedings.neurips.cc/paper_files/paper/2024/hash/27245589131d17368cccdfa990cbf16e-Abstract.html)).
