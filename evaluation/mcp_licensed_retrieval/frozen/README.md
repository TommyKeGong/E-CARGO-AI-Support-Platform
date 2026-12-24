# E-CARGO MCP E2: pre-ranking frozen two-paper retrieval diagnostic set

**Prepared 2026-12-24, before observing any retrieval result.** English conceptual and experimental-method questions only; no formula derivation or computation. Not a full-corpus benchmark, independently reviewed QA set or evidence of answer quality.

## Editions and rights
- Yin Sheng, Haibin Zhu, Xiaopeng Huang and Yuhang Zhang (2026), *Adaptive Group Role Assignment for Reducing Project Makespan*, DOI 10.3390/app162010298, https://www.mdpi.com/2076-3417/16/20/10298, 35 physical PDF pages, SHA-256 `758cb987c81a620ca589cf6eb49fc70cd55d0f5c419993b0ba3d630a2a1a8d14`.
- Xue Yan, Ruisi Yang, Heap-Yih Chong and Minyu Feng (2023), *Multi-Role Collaborative Behavior in the Construction Industry through Training Strategies*, DOI 10.3390/buildings13020482, https://www.mdpi.com/2075-5309/13/2/482, 16 physical PDF pages, SHA-256 `c35926967506fa6c9d8968c07bb3d0a5e8632fa556cf2a9f0a8878ea0cb99be3`.

Both PDFs carry Creative Commons Attribution licensing; the same editions were used in the earlier C2 smoke. License: https://creativecommons.org/licenses/by/4.0/. Publisher CDN furnished the 16-page training PDF matching C2; CDN also furnished a **different 34-page AGRA edition** (SHA-256 b1bb0e91e90400cd87285318bb0c58028ddc6139bd61658ac6f15478a1e555df), explicitly excluded from this evaluation and saved separately. The 35-page AGRA source was retrieved from the previously verified C2 file, then rechecked. All passage offsets reference the pinned edition, not a live PDF that might change later.

## Design and verification
- 153 non-overlapping, individually screened prose excerpts in a two-paper universe, 107 AGRA and 46 training. Physical page, normalized Unicode codepoint start/end offsets, passage SHA, title, edition hash, DOI, source URL, locator, author attribution and license travel with every passage.
- The reviewer chose passages from author narrative and prose discussion. Tables, algorithm listings, raw equations, bibliography, headings, names in author/contact block, reproduced Figure 1 (credited to Wiley), and figure captions are not included. Inline symbols, numbered citations and references to tables/figures in author prose may appear. Prose only, not a complete ingestion of either article.
- Normalization: pypdf 6.21.4 extract_text, NFKC, remove line-end hyphenation between lower-case letters, collapse whitespace. No paraphrase of paper text, no ranking-based evidence window selection.
- 23 answerable queries, 13 single/support-group questions, 5 same-paper comparisons and 5 cross-paper comparisons. 34 required evidence groups across the 23. Four scoped controls (topic absent despite related text, outside corpus, unavailable explicit DOI) test retrieval behavior, not model refusal or abstention.
- Own paraphrased reference answers and designated supporting IDs; all labels written by one reviewer before ranking, not expert-reviewed and not exhaustive qrels. Related alternative passages beyond labeled support may be correct. Query quality and edition provenance require independent review before a scientific performance claim.
- No external inference, paid provider, generation, real user records or private books involved. No retrieval algorithms run during preparation.

## Consume fixture
Private local `corpus.jsonl`: one JSON line per released passage, with `id,paper,page,title,text,doi,url,start_char,end_char,sha256,edition,locator,attribution,license_url` and alias metadata fields.
`queries.jsonl`: `id,question,gold,groups,answerable,category,answer_reference,review`. `gold` is the union of designated IDs; one ID from each group is sufficient, and every group must be represented to count complete question evidence. Treat missing `groups` as invalid for answerable rows. Controls have `answerable=false` and empty gold/groups. No unsupported claim of a strict zero hit is made for topical controls; an unknown exact source should yield no hit.
`frozen_manifest.json`: SHA-256 of frozen corpus, questions and generation artifacts for pre-ranking lineage. Do not update it after seeing model rankings. `corpus-metadata.jsonl` contains the same fields except `text` and lets a metadata-only archive rebuild a local corpus from separately obtained verified publisher PDFs; do not put actual PDFs or corpus contents in Git.

## Reproduce
Use Python 3.12 and pypdf 6.21.4. Obtain and verify both exact editions independently, named agra.pdf and training.pdf. In a clean local directory place `versions.json, corpus-metadata.jsonl, frozen_manifest.json, rebuild_from_metadata.py`, and both PDFs. Run:
```sh
python rebuild_from_metadata.py --output corpus-reconstructed.jsonl
```
The verifier checks both edition hashes and page counts, disjointness of passage intervals, every text SHA and final whole corpus hash against the original freeze. A reconstruction receipt is included separately. No content or queries are uploaded by the verifier.
