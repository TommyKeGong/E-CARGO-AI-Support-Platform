# Z1. Legacy RAG admission gap and offline metadata triage

This is not an MCP importer, an authorization service, or an integration with
an existing RAG instance. It reads only an operator-provided, private
metadata JSON on POSIX; no database, network, PDF, content, embeddings, DSN,
filename, title, author names, recipient identities, user account, or environment
credential is read. The CLI writes no files; output is JSON on stdout. Keep
the report private; its geometry/digests and derived row references are not
anonymity guarantees. Do not redirect over an existing file.

| Legacy ORM fact | Deficit at MCP release boundary | Required independent local review |
|---|---|---|
| papers.document_id and content_hash | Internal ID and artifact bytes digest, not a publisher version or current release | Exact local PDF artifact, edition/provenance and review record |
| papers.page_count and paper_chunks.pdf_page_index/pdf_page_number | Physical page, not printed label nor a normalized exact passage range | Exact physical PDF page and half-open Unicode coordinates using named extractor |
| chunk_index and chunk_id | Ordinal and a digest fragment derived from chunk text, not a stable exact excerpt SHA | Separately observed normalized page digest and exact excerpt UTF-8 SHA; independent alignment to legacy row |
| papers.title/authors/publication_year/doi etc. | Nullable/bibliographic hints, not verified attribution/version/rights; excluded from input to avoid incidental data | Verify publication source, provenance and authorship independently, provide private review-record hash |
| papers.rights_status | Free legacy classification; no exact publisher license/attribution/scope or live recipient-specific grant | Independent record of permission to perform local candidate review, explicit scope, fresh review; then separate L1 approval + U1 recipient policy |
| chunk_text and vectors | Existing local retrieval, not evidence of permission | Excluded entirely; L3 is the existing actual source/range verifier |
| No legacy MCP recipient binding, approved slice release or authority digest | Cannot infer external rights from local search or CC BY label | L1 human review and exact source release; U1 fresh recipient binding/transfer; M2 only exports already approved rows |

No extra ingestion feature is needed. A gap-free result is merely a pointer for
an operator to reconstruct a separate L3 unapproved manual-review request from
the exact source. It cannot automatically create an L3 request because source
path, attribution and scope identities are intentionally excluded here. L3
must independently re-extract and verify PDF bytes, edition, page bounds,
normalized range and excerpt digest; its results still cannot be used as a
release catalog. Existing M2 derives copies only from approved live records.
No automatic conversion, grant, catalog, document upload or release is permitted.
Do not treat this bridge as an MCP connection to the old system.

## Input and handling

Use an explicit absolute metadata path, regular owner-owned POSIX file mode
0600, at most 1MiB. No final symlink. Root exact keys: format
legacy-rag-admission-input-v1, candidate_scope_sha256, papers, paper_chunks,
observations. Maximum 128 papers and 1024 chunks/observations. No unknown JSON
fields, duplicate object keys, duplicate row IDs or ordinal, orphan rows, or
overlapping reported ranges on same observed edition/page.

Papers exact columns: document_id, content_hash, rights_status, page_count.
This is the input subset of legacy columns. The legacy importer emits
DOC- followed by 20 lower-case digest characters; chunk ID is that doc ID
followed by -C plus its zero-padded ordinal and a 16-hex digest fragment.
Chunk exact columns: chunk_id, document_id, chunk_index, pdf_page_index,
pdf_page_number (zero-/one-based physical positions, must agree).
A null artifact digest is a gap in the provided projection, not a legal
nullable ORM field. Raw row IDs never appear in the report; deterministic
SHA-256 references are produced. Accepted legacy rights vocabulary is strictly
limited to unknown, restricted, no_transfer, local_only, open_access, cc_by,
cc0, approved_excerpt_only. Legacy rights strings are unrestricted upstream:
other values are rejected rather than silently interpreted. Explicit operator
mapping may conservatively use unknown. Unknown/restrictive labels hold even
if separate favorable assertions are provided.

Observation exact fields (not legacy ORM columns):
chunk_id, artifact_sha256, physical_page, start, end, normalized_page_sha256,
excerpt_sha256, profile, edition_review_sha256, attribution_review_sha256,
rights_review_sha256, scope_review_sha256, reviewed_scope_sha256,
review_status, reviewed_at, expires_at, rights_finding.
The four review digests must reference independently checked private records
binding this exact edition, range/row, rights, attribution and proposed local
review scope; not names, paths or arbitrary strings. Assertions are trusted
operator inputs only; this CLI cannot verify signatures, original evidence,
actual authorship or permissions from a hash. The exact scope digest must
match; broadened **or narrowed** scope is held for new review. The declared
artifact must match legacy artifact and ID prefix, page and numeric range must
agree with legacy page, and profile must be
pypdf-6.21.4-nfkc-lower-hyphen-space-v1. The maximum range is 3600 codepoints.
Review status: pending, independent_local_verified, withdrawn;
rights_finding: unknown, no_transfer, local_review_allowed. UTC Unix review
time and expiry must be currently valid. Every output, even candidate,
sets grant_created/catalog_created/recipient_authorized/external_transfer_authorized
false. A candidate identity hash binds exact inputs and scope; changes do not
carry a prior approval. Unknown/changed/revoked or incomplete assertions hold;
structurally inconsistent metadata fails the whole input. Missing observations
hold with explicit gap codes. No actual passage alignment is validated here.

## Reproduce and interpret

    python -B evaluation/mcp_legacy_admission/admit.py --manifest /absolute/private/metadata.json
    python -B evaluation/mcp_legacy_admission/test_admit.py

Standard library only. Tests execute actual CLI with invented legacy ingestion
shape and positive/negative guard cases. The two-paper demonstration reads only
previously frozen metadata for known local licensed AGRA and training excerpts,
with pinned bank/manifest SHA. It creates **mock** legacy IDs, not records from
the user's old database; exact geometry is previously verified, but scope and
attribution/rights records for this bridge remain pending, so both are held.
The synthetic positive only demonstrates classification when an operator
supplies all required assertions; not real authorization. The receipt contains
only aggregate counts and gap codes. No original PDF or extract was accessed.
