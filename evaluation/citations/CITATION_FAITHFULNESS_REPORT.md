# Citation Faithfulness Audit

Audit date: 2026-12-03. Citation outcomes below separate identifier/provenance validation from whether a citation entails the associated statement.

## Citation quality levels

| Level | Question | Current evidence |
|---|---|---|
| 1. Source identity | Does the cited document exist in the indexed corpus? | Enforced by persisted document lookup. |
| 2. Evidence provenance | Does the citation resolve to a persisted chunk/page visible in this request? | Strict validator checks document/chunk/page provenance and request-visible evidence. Live samples had zero structurally invalid citations. |
| 3. Claim support | Does the cited passage support the particular claim? | Not manually or automatically assessed in the two current live samples. |
| 4. Academic interpretation | Is the source interpreted with appropriate qualifications, methods, scope, and limitations? | Not assessed. Requires expert review. |

## Bounded live observations

- Literature A01: one citation, zero structurally invalid citations.
- Research Agent R01: five citation references, zero structurally invalid citations.
- Neither answer body was retained. Consequently, it is not possible to determine whether a cited source supports any claim, whether citations are attached to the right sentences, or whether the answer overstates the paper.

The artifacts are in [`../results/`](../results/README.md). They store counts, timings, and permitted identifiers only; no answer or private evidence text is stored.

## Current safeguards and limits

- Citation objects are resolved against stored documents/chunks and physical PDF pages; model output cannot invent database provenance and pass structural validation merely by naming an arbitrary paper.
- The Research Agent uses request-local evidence aliases before mapping citations back to persisted source records.
- The final validator is intentionally strict. This audit makes no change to its acceptance rules.
- Structural validity is not semantic entailment; an authentic citation can still be irrelevant, weak, misattributed, or insufficient for a broad claim.

## Next work and acceptance criteria

Build human-reviewed claim–evidence pairs containing claim span, source chunk/page, support label (`supports`, `partially_supports`, `contradicts`, `not_supported`), and reviewer rationale. Keep a separate set for methodological/statistical claims and cross-paper synthesis. A citation-faithfulness score must use reviewed claims and report denominator, source coverage, and inter-reviewer disagreement. Require each material factual claim to have the correct persisted source, no unsupported numerical or causal claim, and wording calibrated to the cited passage.

Current status: **VERIFIED — LOCAL** for source/chunk/page identity and request-scoped structural provenance in the bounded samples; **UNVERIFIED** for claim support and scholarly interpretation.
