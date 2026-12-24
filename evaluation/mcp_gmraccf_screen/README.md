# P2 GMRACCF candidate source and question screen

This independently frozen source-specific question set is **not** P1/R1,
a professor-reviewed benchmark, an authorized live external corpus release,
or an executed model evaluation. No rank results were viewed during question
drafting. Six answerable prompts include one same-family paraphrase variant
(P2-02/P2-03), so there are only five independent answerable topic families,
plus two bounded insufficient controls. Each has a natural broad thematic
query and narrower question naming the paper/DOI. These are not strictly
identical strings or identical information demands: narrow questions may
make the intended claim requirements more explicit. To draw causal conclusions
about filtering scope, hold the question string fixed and change only scope,
or separately report natural broad-to-narrow prompt comparisons as combined
query/scope effects. Treat questions as candidate clinical review-style
evidence labels from a single reviewer, not exhaustive relevance or independent
expert gold. No answer-generation or retrieval score is claimed.

## Candidate publication verification

Beiteng Yang, Haibin Zhu and Dongning Liu, *Improve GMRACCF Qualifications via
Collaborative Filtering in Vehicle Sales Chain*. Tsinghua Science and
Technology 30(1), February 2025, pp. 247–261. DOI
10.26599/TST.2023.9010145. Article online publication 2024-09-11 (issue publication
2025-02; the local PDF creation metadata reads 2024-09-03 and is not a publication
date). The publisher [article page](https://www.sciopen.com/article/10.26599/TST.2023.9010145)
lists open access under CC BY 4.0 and the author copyright, and the local PDF's
first-page printed publication record and license agree. The journal's
[publishing ethics](https://www.sciopen.com/journal/join_journal/publishing_ethics?id=1395347759390302209&issn=1007-0214)
and [copyright policy](https://www.sciopen.com/journal/join_journal/copyright_agreement?id=1395347759390302209&issn=1007-0214)
restrict separately credited third-party content. Preserve attribution,
publisher, [license](https://creativecommons.org/licenses/by/4.0/), version,
and disclosed normalization. Not a claim of new individual permission to
release the paper through a service; separate operator authorization required.

Local isolated publisher-format PDF: 1,603,104 bytes, 15 physical pages,
SHA256 `774f4991be07f83bc3fb10902b75150a19920ae159fa4d0d32fb8cbf59ed7167`.
First-page title/authors/DOI/volume/range/license match official metadata; page
footers and last-page number verify physical pages correspond to printed
pages 247–261. The local copy is pinned to that exact digest. A matching
publisher-format artifact and online metadata do not prove publisher bytes can
never change; a different hash must be reviewed separately, not substituted.

## Evidence ranges and reproduction

`frozen.json` is a metadata-only manifest containing original question text and
draft answer paraphrases, evidence targets, span IDs and physical page/Unicode
offsets with exact SHA and normalized page SHA; 18 manually screened
non-overlapping authorial-prose spans across selected pages, not full paper
coverage. Mathematical formulas, figure/table content, reference lists,
contact details and third-party credits excluded. Two adjacent pages separate
one experimental observation; S09 and S10 can be read together. The PDF
extractor warned about CFF-font decoding on pages with mathematical glyphs;
selected ranges were screened as readable prose, with exact recomputation
hashes. No mathematical claims, equation/table structure verification or
numerical field outcomes inferred. Insufficient controls are limited to this
paper: simulation/example is not demonstrated live profit measurement, and
Nash equilibrium is explicitly described as future work. No claim about
absence in other publications.

The range inventory and question labels were frozen before retrieval rank
observation. Evidence groups are candidate target-level alternatives, not
proof no other passage supports a claim. `terms.json` is a short original glossary,
not retrieval expansion prompts or an algorithm-specific query transformation.

In an environment with pypdf 6.21.4, acquire the exact publisher PDF by authorized
local means, then:

```bash
python evaluation/mcp_gmraccf_screen/verify.py --pdf /private/path/gmraccf.pdf
```

The verifier enforces exact frozen JSON and PDF SHA, page count, normalized
physical page and selected passage hashes, printed-page mapping and
nonoverlapping ranges. It outputs only metadata counts; source text never
written to repository. The frozen manifest, term file and verification receipt
can be used for a separately labeled, local source-specific screen. Do not add
this PDF or source excerpts to the open repository or existing P1/R1 dataset.
