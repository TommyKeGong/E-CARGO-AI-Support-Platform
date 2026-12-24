# V1 corpus geometry: exact negative and budget hold

Frozen before inspecting candidate prose: primary protocol SHA
`428026a3767328871602ad48e01883d16ce36107ec912d6dc32a781a628ffc77`.
Separate optional 640-envelope sensitivity SHA
`0831fafd7285adbbba1169eeebdde89ab8f3ab17bfd07a58b22382828c93fff6`.
No question files, labels, models, rankings, scoring, grants or public deployment
were accessed. Two exact locally available publisher editions only; CC BY4
declaration/edition verification supports local research, not external transfer
or human release approval.

## A0 and A1

The exact normalized-page hashes, every original span SHA, coordinate union and
UTF-8 bytes of each continuous run were verified. The three synthetic geometry/
dual-extraction/budget tests passed before real extraction. All A0 same-page
neighboring spans have a positive gap: training 34 gaps (19 exactly one
character), GMRACCF 57 gaps (34 exactly one character). Even a one-character
unapproved gap cannot be filled. There are **zero** contiguous merges; no
artificial split or source concatenation is introduced.

| Source | A0/A1 items | Unicode chars | UTF-8 bytes | Min/median/max length | Physical pages represented | Items >640 |
|---|---:|---:|---:|---|---:|---|
| Training | 46 | 16,337 | 16,379 | 118 / 371 / 692 | 12 | 1 (692 chars, 692 bytes) |
| GMRACCF | 69 | 11,143 | 11,147 | 85 / 157 / 302 | 12 | 0 |

A1 retains individual component source, range and hash even for the identical
geometry, and never changes production evidence IDs. The common A0/A1 bound
is 692, and all arms are under the universal 692 ceiling. B's more restrictive
construction cap is 640, not evidence of identical per-item length distribution
or generation cap. Full counts/bins/page spread are in geometry-audit.json.
The A0/A1 gate marks the comparison ineligible for a boundary-only treatment:
identical inputs are an honest negative, not an experiment showing improvement.

## B exploratory geometry

The pinned pypdf 6.21.4 normalized extraction was compared with Poppler
pdftotext 25.03.0 bbox-layout blocks plus independent raw-page text. Known
optional CFF font parsing warnings occurred in the primary PDF extraction;
no dependency/model was downloaded and exact A0 hashes remained verified.
Unique exact match and conservative prefiltering were required; no OCR, gap
joining, table/formula stripping or query-conditioned selection. Mechanical
blocks are not approved authorial text; the loss counts are layout proposals,
not a character-union or license revocation census.

| Source | Nonempty layout blocks | Prefilter holds | Dual-extractor holds | Mechanical pass (chars) | First manual accepted draft (chars) |
|---|---:|---:|---:|---:|---:|
| Training | 562 | 557 | 2 | 3 (926) | 2 (557) |
| GMRACCF | 356 | 351 | 1 | 7 (3,201) | 0 (0) |

Most blocks were too short/layout fragments; others failed the preregistered
prose, reference, symbol or exact-match checks. The ten mechanically passing
candidates were then independently screened question-blind for actual
author-origin and self-contained sense: six author biographies, one dependent
transition and one publisher disclaimer were held. Two training authorial
method/experimental overview drafts remained for independent second review.
No part of the ten was shortened or added. No raw excerpts in these artifacts.

Primary required lower budget is 16,011 training / 10,921 GMRACCF characters.
Even the entire mechanical pool cannot attain that. After first-pass review,
557 / 0 characters remain, deficits 15,454 / 10,921. The separate common-640
sensitivity removes the one 692-character training A0 span, making target
15,645 and lower15,333; B remains 557, deficit14,776 (GMRACCF unchanged).
Thus B and B640 are **HOLD**, not valid matched-budget comparison arms. No
threshold relaxation, forced fragmentation, source widening or scoring.
The two accepted-draft rows are purely a private geometry diagnostic and
require a separate independent check; no transfer authorization.

## Metadata handoff

manifest.json enumerates locked metadata files and SHA-256 values.
a0-a1-gate.json identifies exact source versions and both metadata files.
b-mechanical-candidates.jsonl and b-first-review.json contain all ten review
coordinates/hashes/reason codes for the second reviewer; b-first-reviewed-draft-pool.jsonl
merges metadata and first review; b-stage-losses.json and b-budget-audit.json
separate mechanical exclusions, authorial review, length/count/page spread
and budget deficits. Both held draft tables are explicitly not released.
Only source metadata, coordinates, hashes and reason codes are persisted.

Reproduce synthetic:
```sh
../.venv/bin/python -B -m pytest -q -p no:cacheprovider evaluation/mcp_boundary_comparison/corpora/test_geometry.py
```

Reproduce preparation with the exact already authorized local PDF files in the
pinned locations (redirect parser diagnostics to an ignored private log;
never distribute it), then apply the frozen ten decisions:
```sh
mkdir -p evaluation/mcp_boundary_comparison/corpora/.work/replay
../.venv/bin/python -B evaluation/mcp_boundary_comparison/corpora/prepare.py \
  --out evaluation/mcp_boundary_comparison/corpora/.work/replay/prepared \
  > evaluation/mcp_boundary_comparison/corpora/.work/replay/private-parser.log 2>&1
../.venv/bin/python -B evaluation/mcp_boundary_comparison/corpora/finalize.py \
  --prepared evaluation/mcp_boundary_comparison/corpora/.work/replay/prepared \
  --out evaluation/mcp_boundary_comparison/corpora/.work/replay/final
```
The exact first-review decisions are fixed from the initial question-blind local
screen. No automated selection may convert them to rights approval. The
separate reviewer must not be given questions, targets or rankings.
