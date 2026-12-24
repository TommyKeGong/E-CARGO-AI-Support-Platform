# V1 source-side question freeze (candidate annotation)

This is the question-author lane, independent of the new extraction variants. It
does not contain retrieval output and does not endorse either segmentation.
The questions file was frozen before constructing the precise source ranges.
The author did read these two PDFs to propose questions and previously knew
their earlier evaluation topics, so this is a **new question-family holdout
within previously studied documents**, not a source-disjoint or double-blind
test. The labels are AI-authored candidate judgments, not professor-approved
ground truth. No proposed V1 blocks, candidate rankings or results were read.

* 10 natural English questions, 8 independent answerable families (four per
  article), two article-bounded insufficient controls (one per article).
* Do not count the controls as retrieval failures or claim that the missing
  facts are unknowable in general. Previous evaluation question texts were
  checked for overlapping themes before freezing; a duplicate independently
  identified during semantic review must be disclosed and excluded before
  unblinding.
* A claim group is satisfied only if at least one of its alternative source
  sets is supported in full; every member of that set is needed. Multiple
  groups are conjunctive. These are original physical-source references, not
  chunk IDs. Coverage of the actual approved intervals and semantic sufficiency
  of candidate passages are separate measurements. Do not import new content
  solely because this annotation identifies it; an approved range can fail to
  include a source-essential passage.
* Some prose uses symbolic parameter labels, and several GMRACCF PDF lines emit
  reordered or malformed glyphs. The questions require no formula derivation;
  these exact source locators are conservative and may include notation
  adjacent to explanatory prose. A reviewed passage that is independently
  sufficient may support a claim without mechanically reproducing irrelevant
  symbols; any alternate range decision must occur before ranking unblinding.
* Literature source licenses and precise editions are documented below and in
  the JSON. They do not constitute operational approval for arbitrary public
  distribution or indexing of third-party material. No original PDF, article
  body, screenshot, embeddings, or private source data are included here.

## Versions and reconstruction

* Xue Yan, Ruisi Yang, Heap-Yih Chong and Minyu Feng. *Multi-Role Collaborative
  Behavior in the Construction Industry through Training Strategies*. Buildings
  2023, 13(2), 482, DOI 10.3390/buildings13020482. Publisher:
  https://www.mdpi.com/2075-5309/13/2/482. 16 physical pages; CC BY 4.0.
  Exact SHA256 c35926967506fa6c9d8968c07bb3d0a5e8632fa556cf2a9f0a8878ea0cb99be3.
* Beiteng Yang, Haibin Zhu and Dongning Liu. *Improve GMRACCF Qualifications via
  Collaborative Filtering in Vehicle Sales Chain*. Tsinghua Science and
  Technology 30(1), 247–261 (February 2025), DOI 10.26599/TST.2023.9010145.
  Publisher: https://www.sciopen.com/article/10.26599/TST.2023.9010145.
  15 physical pages, CC BY 4.0. Exact SHA256
  774f4991be07f83bc3fb10902b75150a19920ae159fa4d0d32fb8cbf59ed7167.

Run with pypdf==6.21.4 and the exact copies already verified for this local
study. Do not silently substitute matching DOI documents with different bytes:
edition digest and physical page boundaries are integral to these annotations.

```bash
python evaluation/mcp_boundary_comparison/questions/verify.py \
  --training /private/exact/training.pdf \
  --gmraccf /private/exact/gmraccf.pdf
```

Physical pages are one-based. Zero-based, half-open Unicode offsets are on the
canonical normalized page (lowercase line-break-hyphen repair, NFKC and
whitespace collapse). The SHA is over the UTF-8 normalized range. The receipt
validates identity, offsets and the annotation skeleton, not semantic truth
or retrieval accuracy. No extraction-variant files are required.
