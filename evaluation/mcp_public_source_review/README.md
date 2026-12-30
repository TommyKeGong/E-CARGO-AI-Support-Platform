# Scholarly source review inventory (December 30, 2026)

For the later 25-work foundational coverage review, see [FOUNDATION_COVERAGE_PLAN.md](FOUNDATION_COVERAGE_PLAN.md) and its metadata-only [ranked CSV](foundation-candidates-20261230.csv). The original ten-record inventory and grant workflow remain unchanged.

Purpose: make a real E-CARGO scholarly pilot useful without implicitly
exporting the live index, licensed textbook, previous experimental fixtures
or any new content. This is a metadata-only inventory of ten specific
public DOI records already mentioned in repository research documentation.
No PDF was fetched/read/rehashed and no passage was sent to an AI provider.
No new entitlement, current source release, local-display permission,
external-transfer permission or operator grant was created.

## Observed publisher / DOI metadata

Six journal publisher pages identify open-access articles and explicitly
display CC BY 4.0. The Crossref API returned all ten DOI records; the five
MDPI records include VOR license deposits with the indicated dates. The
SciOpen page directly identifies a CC BY 4.0 license, although Crossref
has no license entry. A missing metadata deposit is not proof of copyright
restriction. Conversely the four Wiley chapter records have only TDM
license entries, not an observed VOR CC BY 4.0 redistribution license.
There is no permission for chapter text release here. The public pages
and DOI links can be shared as bibliographic references.

| Source (publisher) | Crossref VOR license | Historical exact PDF pages / previously screened spans | Current triage |
|---|---|---:|---|
| [AGRA](https://www.mdpi.com/2076-3417/16/20/10298) | [CC BY 4.0, 2026-10-17](https://api.crossref.org/works/10.3390/app162010298) | 35 / 107 | Eligible for metadata review |
| [Training](https://www.mdpi.com/2075-5309/13/2/482) | [CC BY 4.0, 2023-02-10](https://api.crossref.org/works/10.3390/buildings13020482) | 16 / 46 | Eligible for metadata review |
| [Privacy](https://www.mdpi.com/2227-7390/10/10/1675) | [CC BY 4.0, 2022-05-13](https://api.crossref.org/works/10.3390/math10101675) | 33 / 48 | Eligible for metadata review |
| [Maintenance](https://www.mdpi.com/2076-3417/13/22/12483) | [CC BY 4.0, 2023-11-18](https://api.crossref.org/works/10.3390/app132212483) | 25 / 64 | Eligible for metadata review |
| [Offload](https://www.mdpi.com/2079-9292/13/2/313) | [CC BY 4.0, 2024-01-10](https://api.crossref.org/works/10.3390/electronics13020313) | 31 / 50 | HOLD: publisher page currently displays 32 pages, historical pin 31 |
| [GMRACCF](https://www.sciopen.com/article/10.26599/TST.2023.9010145) | [No license deposited](https://api.crossref.org/works/10.26599/tst.2023.9010145); publisher explicit CC BY 4.0 | 15 / 69 | Eligible for metadata review; confirm exact bytes |
| [RBC chapter](https://onlinelibrary.wiley.com/doi/10.1002/9781119693123.ch3) | [TDM only](https://api.crossref.org/works/10.1002/9781119693123.ch3) | None | HOLD, rights/version not established |
| [E-CARGO model chapter](https://onlinelibrary.wiley.com/doi/10.1002/9781119693123.ch4) | [TDM only](https://api.crossref.org/works/10.1002/9781119693123.ch4) | None | HOLD, rights/version not established |
| [GRA chapter](https://doi.org/10.1002/9781119693123.ch5) | [TDM only](https://api.crossref.org/works/10.1002/9781119693123.ch5) | None | HOLD, direct publisher page also unavailable in this check |
| [GRA+ chapter](https://onlinelibrary.wiley.com/doi/10.1002/9781119693123.ch6) | [TDM only](https://api.crossref.org/works/10.1002/9781119693123.ch6) | None | HOLD, rights/version not established |

The historical edition SHA-256, page counts, source dates and provenance
are preserved in inventory.json, derived from the prior public
[metadata-only recovery record](../evaluation/mcp_coverage_error_audit/source-recovery.json).
These are prior documented hashes, not freshly measured bytes. The
live landing page's page count or Crossref's content-version field
does not establish byte-identical PDF identity.

The [Offload publisher notes](https://www.mdpi.com/2079-9292/13/2/313/notes)
distinguish original January 10, 2024 VOR from the January 11 updated
VOR. The prior test pinned the latter 31-page version. Do not substitute
the displayed 32-page article or another PDF. [Maintenance version notes](https://www.mdpi.com/2076-3417/13/22/12483/notes)
identify the 2023-11-18 VOR corresponding to prior metadata, not a
current PDF byte check. AGRA, Training, Privacy notes were unavailable
in this lookup, so their previous pin is retained only as a candidate
for exact-byte review; current page count matching the earlier pin is
not proof of version continuity. SciOpen lists printed pages 247-261,
not a measured physical PDF page count; verify the prior 15-page PDF.
The article's publication is 2024-09-11 online, 2025 volume/issue.

CC BY 4.0 normally permits reuse under conditions including attribution,
license link, notice of changes, and other applicable rights; see the
[Creative Commons deed and linked legal code](https://creativecommons.org/licenses/by/4.0/).
This is not a legal opinion or a warranty for each excerpt, third-party
figure or recipient. An open-access label is not a license; Crossref
metadata is a deposited record, not proof of policy for every PDF
version. Prior internal tests, local possession and data-mining licenses
do not establish permission to use a commercial AI processor. Distinguish
rights from an operator's actual deliberate release decision.

## Deterministic source-level triage

Run the standard-library script:

    python -B evaluation/mcp_public_source_review/triage.py

It validates exact metadata fields; unknown approval/content fields,
duplicates or invalid edition pins fail. Five records are
ELIGIBLE_FOR_METADATA_REVIEW and five HOLD. Neither state releases data.
Historical 384 screened intervals across six fixed research PDFs are
not a production bank, not currently authorized, and not validated in
this run. The candidate count in this inventory is 10 sources, not 384
current passage grants. Current source bytes, spans, approval, local
display authorization and external transfer are all false/unverified.

## Batch review worksheet (private operator, never passed as an approval)

Do this in order for each candidate source and each deliberately proposed
excerpt. Keep completed records, excerpt text and identities in a private
operator-controlled folder, not Git or an AI prompt.

1. **Source choice and version:** select a publisher DOI/version, license
   reference, artifact acquisition authorization, current SHA-256 and
   physical page count. Compare against the historical pin. If changed
   or unknown, HOLD and make a new independent edition record; do not
   reuse normalized offsets or prior evidence IDs.
2. **Rights and content:** separately inspect exact author-origin prose;
   exclude reproduced figures/tables, third-party quotations, author
   contact blocks and scope-unclear material. Record attribution, title,
   original URL/license, modification/normalization note and version.
3. **Span:** identify physical page and exact normalized start/end,
   then exact excerpt hash using the pinned extraction environment.
   Supplied prior metadata does not establish current bytes or review.
4. **Scope:** explicitly record intended reader/recipient label, AI host
   (and model provider if it processes tool results), purpose, whether
   local-only or external text transfer is requested, retention/processing
   considerations and revocation conditions. No blanket grant.
5. **Independent approval and release:** review the entire batch and
   use the existing [L3 review-draft workflow](../../docs/mcp-review-draft.md)
   with separately specified local paths, expected artifact SHA, candidate
   recipients and exact coordinates. L3 is pending review, not a release.
   Then use the independently approved [operator lifecycle](../../docs/mcp-operator.md)
   or [reviewed local export](../mcp_pack_export/README.md) for the
   appropriate host; never map metadata eligibility to transfer=true.
   Verify the exact current recipient/scope and next-call revocation.
   Local-only PDF display must never be used as a cloud-host export.

## Recommended genuinely useful academic pilot

1. Start with AGRA and GMRACCF (direct assignment applications), then
   Training (collaboration application). The other reviewed articles can
   diversify application contexts. Target a small human-reviewed group of
   precise substantive questions and exact evidence, not a large number
   of loosely related chunks. Prior research showed the application's
   retrieved evidence does not replace formal RBC, E-CARGO, GRA and GMRA
   definitions; see the [documented foundation gap](../../docs/mcp-foundation-coverage.zh.md).
2. For the foundational four chapters, keep bibliographic links pending
   scope-specific rights review. A separately authored, professor-reviewed
   glossary or worked explanation with explicit permission for the
   intended recipient is a useful alternative; do not copy book prose.
3. The actual existing ChatGPT-account Codex host works on explicitly
   transferable fictional sources only as verified in the current
   branch. An authorized scholarly export can use the retrieval-only
   STDIO pack once the exact rights/recipient/release steps pass; this
   inventory does not yet provide a real scholarly host. Existing
   two-excerpt local-only workflow retains its narrower separate boundary.

A publishable comparison still needs domain-reviewed questions,
claim-level evidence, adequate theory coverage and a fair same-model
comparison. No new quality/recall/answer claims arise from the inventory.

## Reproduce tests

    python -B evaluation/mcp_public_source_review/test_triage.py

Seven tests exercise metadata-only synthetic fixtures, hold conditions,
missing license caveat, exact fields and deterministic output. Actual
CLI repeat and duplicate rejection tested. Publisher and Crossref
observations recorded as of December 30, 2026; no full-paper download,
real data transfer, grants, database, model calls, or website change.
