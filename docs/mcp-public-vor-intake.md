# Reusable offline public VOR source intake

Purpose: admit one independently reviewed, clearly redistributable publisher
version into a **private candidate**, without writing an article-specific
importer every time. This isn't a web crawler, automatic legal assessment,
grant, actual activation, or owner PDF import. It does not contact any
publisher or model, start services, or read the owner's corpus.

## Prerequisite review

1. Obtain the exact publisher Version of Record through its authorized
   public route. Independently confirm the publisher's VOR license and
   the deposited Crossref VOR CC BY4.0/CC0 license. This initial generic
   profile deliberately requires positive Crossref corroboration: missing,
   ambiguous, preprint-only, NC/ND, free-to-read and inaccessible official
   versions are held for a separate review, not made automatically eligible.
2. Record official article/PDF/resolved URLs, SHA256/bytes/physical page count,
   attribution and verified VOR license. The PDF itself must carry the DOI
   and matching permissive license URL/notice on its first physical page.
   Every version is separate; don't substitute a PDF URL's new contents.
3. Use patched pypdf 7.2.0 and the existing normalization/screen in
   build_invited_open_evidence.py. Two actual independent reviews must
   inspect exact page ranges (60–520 complete author-prose chars). Do not
   include figures/tables, contact/admin/reference text, third-party
   passages, formulas or ambiguous edition/rights text. Preserve all holds.
   The intake checks consistency of *review references*; a string or
   self-asserted manifest is not proof of an independent reviewer or actual
   legal permission. Operators remain responsible for genuine review.
4. Use schema reviewed-public-vor-source-intake-v1. Templates with actual
   public D example (metadata only) are in evaluation/mcp_public_vor_intake.
   Candidate JSONL ranges are in evaluation/mcp_invited_adjacent.
   Primary and secondary reviewed_aliases lists must bind the exact
   candidate set; only their explicitly approved intersection is admitted.
   Unapproved aliases are held, and a mechanically rejected doubly
   approved span stops the entire candidate rather than silently changing it.
   Original pre-screen/held decisions remain in the source review artifacts.
   Use separate private operator directory outside source/base and restrict ACL.

## Plan and apply

Use a separate patched parser venv (pypdf 7.2.0), not a production encoder or
the old vulnerable parser. The example intentionally omits private absolute
paths. Replace each digest with the *actual verified* file hash.

```
PYTHONPATH=backend python -B scripts/prepare_reviewed_source_extension.py \
  --base PRIVATE_BASE --base-release-sha256 BASE_RELEASE_SHA \
  --base-receipt-sha256 BASE_RECEIPT_SHA --base-catalog-sha256 BASE_CATALOG_SHA \
  --source SOURCE.json --source-sha256 SOURCE_SHA --pdf EXACT_PUBLIC_VOR.pdf \
  --ranges REVIEWED_RANGES.jsonl --ranges-sha256 RANGES_SHA \
  --primary PRIMARY.json --primary-sha256 PRIMARY_SHA \
  --secondary SECONDARY.json --secondary-sha256 SECONDARY_SHA \
  --out PRIVATE_OUTPUT/new-candidate --mode plan --review-reference REVIEW_REF
```

Plan is read-only. Review its release/catalog/receipt digest, inherited and new
item counts, preserved catalog conflicts, and target binding. Then repeat the
same exact arguments with mode apply plus:

```
--expect-plan-sha256 EXACT_PLAN_SHA --confirm "PREPARE PRIVATE SOURCE CANDIDATE"
```

Under the cooperative per-target lock, the apply path revalidates all exact
inputs, bounds, license notices, spans, source/edition/offset/IDs and
approved intersection, recomputes the plan, and stages three immutable
artifact files. Only after full staging does it publish one fresh directory
by rename. No overwrite of existing candidate, base release, catalog or
any invitation DB. It rejects stale approval, changed target, mismatched
rights/manifest, wrong span geometry or lock contention. Enforce private
parent and cooperative writer discipline (do not manipulate the directory
concurrently outside this tool).

A local candidate is "rolled back" simply by retaining and selecting the
unchanged original candidate. There is no live operation here. For actual
activation or reversal use the distinct, previously tested invited_release_rotation
workflow with explicit operator approval and stopped origin; every body change
withdraws old scopes while preserving identities/counters/expiry/revocation/replay;
actual per-user grants are a separate reviewed step. Never restore a stale DB.

The generic example generates a different candidate/review receipt hash from
frozen D, intentionally binding actual reviewed manifests. All 317 evidence
objects, stable IDs, text, page/edition/locator/attribution and catalog are
identical to D. A future source with a previously cataloged DOI preserves
existing record fields and reports conflicts; an already released source
family/edition is not silently replaced/duplicated. Scope/cap 500 items
unchanged; further scale requires explicit architecture work.

Do not publish PDF bodies or full source texts into Git. Source and review
metadata, code, aggregate tests and digests only. No dependency on Qwen,
Docker, an AI API key or external model. This tool cannot resolve legal
rights gaps for the professor's original restricted books/papers.
