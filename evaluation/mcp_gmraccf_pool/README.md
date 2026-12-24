# P2 single-paper GMRACCF pool (independent, question-blind)

Pinned publisher paper: Beiteng Yang, Haibin Zhu, Dongning Liu, “Improve
GMRACCF Qualifications via Collaborative Filtering in Vehicle Sales Chain,”
Tsinghua Science and Technology 30(1), printed pp. 247–261, 2025 issue;
online publication September 11, 2024. DOI 10.26599/TST.2023.9010145.
[Publisher and CC BY 4.0 notice](https://www.sciopen.com/article/10.26599/TST.2023.9010145);
[license](https://creativecommons.org/licenses/by/4.0/). Exact publisher PDF
at sibling isolated ../p1-approved/gmraccf.pdf, SHA
774f4991be07f83bc3fb10902b75150a19920ae159fa4d0d32fb8cbf59ed7167, 15 physical
pages. Use each metadata row's direct publisher PDF URL with physical page
fragment; do not derive an MDPI-style URL or imply publisher PDF revisions
cannot change.

## Selection and coordinate verification
Protocol frozen before candidates. No P2 question, qrels, answer, benchmark
target, rank or model output read. pypdf 6.21.4 default extract_text from
one physical page; identical L1 procedure: lowercase line-end hyphen repair,
Unicode NFKC, fold whitespace. Codepoint half-open range and SHA256 of exactly
that normalized passage; the locator pN:start-end is **not** a PDF byte offset,
printed page number, or highlight rectangle. Each full normalized page SHA256
in physical order is in approved-receipt.json.

Mechanical segmentation scanned body regions in order, held ambiguous first
fragments, citations, equations, captions, headers, contact/admin and malformed
encoding. P1 abstract isolated; mixed introductory/front matter held. P13
stops before acknowledgments; p14–15 held entirely as references/admin/biography.
249 units inside scanned regions: 135 mechanically held, 114 candidates read
individually in original document order. Independent pdftotext -raw same-page
extraction corroborates 113/114 after NFKC/whitespace removal, without changing
the pypdf coordinates or reconstructing missing text. One disagreement held.
Other review holds: incomplete/referent ambiguity, missing formula variables,
merged headings, third-party attribution ambiguity, section/definition references.
69 accepted, 45 reviewed holds. All accepted spans corroborate same-page
secondary extraction, 85–302 chars (cap 640), nonduplicate, nonoverlapping.
No accepted p11 spans; structural regions/short and omitted qualifying details
are intentional scope limitation. This is conservative author-prose curation,
not a full-text extraction, exhaustive annotation or human/expert rights review.

### Real metadata-only examples (no passage text)
- p1:136-234 SHA e24ca3642ad3e9a3daf6677cba782d0d002dc4742172e04f73524794ca177cf5
- p2:1654-1739 SHA 26899537255e1458fdaba6347d707245fe3c3dfd16c00f6694825ec5f2c412ca
- p4:1574-1786 SHA 707dff2e6bf3d56a0d960315dfd21c984acb918a389010ba7ed102f4d71ea00b
- p8:3131-3256 SHA b46efa869744e7accb55ecfed01aab667f29f1afeefc7263d5b93882bc4e7620
- p13:3721-3933 SHA 867ecbf3687126b3a0a9928ba17e5afc6926ba121a4e7f802c4f1262a6b34506

## Reproduce
From repo with pinned local Python and pdftotext, no network:
```sh
PYTHONDONTWRITEBYTECODE=1 ../.venv/bin/python evaluation/mcp_gmraccf_pool/build_pool.py enumerate \
 --out ../p2-frozen-local/replay-candidates.jsonl \
 --metadata evaluation/mcp_gmraccf_pool/replay-candidate-metadata.jsonl \
 --receipt evaluation/mcp_gmraccf_pool/replay-candidate-receipt.json
PYTHONDONTWRITEBYTECODE=1 ../.venv/bin/python evaluation/mcp_gmraccf_pool/build_pool.py freeze \
 --out ../p2-frozen-local/replay-approved.jsonl \
 --metadata evaluation/mcp_gmraccf_pool/replay-approved-metadata.jsonl \
 --receipt evaluation/mcp_gmraccf_pool/replay-approved-receipt.json \
 --decisions evaluation/mcp_gmraccf_pool/review.json
```
Use new exclusive output names. Freeze replay verified identical approved private
JSONL, metadata JSONL and receipt. No PDFs or passage text in repository. Keep
raw passage JSONL only under ../p2-frozen-local/. Agent-reviewed, benchmark-to-self
loopback only; no production or real external host/reader grants. The license
allows author-prose reuse with attribution/link/notation of changes but does not
itself approve any third-party content or give service-level permission to
external readers. Independently chosen passages can differ from target-dependent
ranges; no automatic release of those ranges based on relevance. No provider
or ranking calls.
