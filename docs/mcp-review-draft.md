# L3: Local review draft (not a release catalog)

The independent `app.evidence.review_draft` CLI prepares metadata for an
operator to inspect **before** constructing a separately human-reviewed L1
catalog. It does not create an approval, validate publisher rights, grant
access, export passage text, write a database, retrieve from a network, or
approve external transfer. Its only output file is the explicitly requested
metadata queue; the source files are read-only. All recipients are **candidate
scope labels**, not authenticated principals or current grants.

If your starting point is an old Research Copilot index rather than a source PDF, the [legacy metadata triage](../evaluation/mcp_legacy_admission/README.md) explains which facts the old schema actually stores. It examines only a separately supplied bounded metadata manifest. A legacy `rights_status` field, an existing chunk or a vector proves no right to export. Even a gap-free row remains only a candidate for independent L3 review, not a grant, transfer or migration. No production database is read or changed.

## Prepare and run

Use the project's isolated Python environment with pypdf 6.21.4 for PDF
extraction. The CLI supports POSIX local paths only; it verifies regular-source
ownership/mode and a real source directory not group/world writable. The output
directory must be private (0700), and all three command paths must be absolute.
There is no recursive scan, remote URI retrieval, or default source folder.

```sh
mkdir -m 700 /absolute/private/review-queues
sha256sum /absolute/selected-sources/example.pdf
PYTHONPATH=backend /path/to/venv/bin/python -B -m app.evidence.review_draft \
  --request /absolute/private/request.json \
  --source-dir /absolute/selected-sources \
  --output /absolute/private/review-queues/new-draft.json
```

An operator-authored request example (all values illustrative; replace exact
file hash, version, locations, bibliographic details and scope with the reviewed
source's known metadata):

```json
{
  "format": "ecargo-candidate-review-request-v1",
  "purpose": "unapproved-local-candidate-excerpt-review",
  "candidate_recipients": ["reviewer-one"],
  "sources": [{
    "source_ref": "example-source",
    "source_type": "pdf",
    "artifact": "example.pdf",
    "expected_artifact_sha": null,
    "publication_version": "Publisher version of record, explicit edition date",
    "page_count": 12,
    "doi": "10.5555/example",
    "title": "Example title",
    "authors": "Example author",
    "year": 2025,
    "publisher_url": "https://example.invalid/article",
    "source_url": "https://example.invalid/article",
    "declared_license_url": "https://creativecommons.org/licenses/by/4.0/",
    "license_evidence_url": "https://example.invalid/article",
    "normalization": "pypdf-6.21.4-nfkc-lower-hyphen-space-v1",
    "candidate_recipients": ["reviewer-one"],
    "excerpts": [{
      "candidate_ref": "candidate-prose",
      "physical_page": 2,
      "start": 0,
      "end": 120,
      "expected_text_sha": null,
      "candidate_recipients": ["reviewer-one"]
    }]
  }]
}
```

With a null expected artifact SHA the queue is deliberately held and reports the
observed file SHA without extracting text. An operator can inspect the specific
version locally, explicitly pin that SHA and rerun to a **new** destination. A
null expected excerpt SHA is permitted when generating a new candidate: after
exact source/version/page-count/profile checks, its computed SHA is included
for review. A supplied expected excerpt SHA must match. Never infer an exact
publisher version from a filename alone. Bibliographic/rights/link fields are
operator declarations, not verified online by this tool; a valid HTTPS URL is
not proof of authorship/license. Use a real publisher source URL; do not invent
PDF endpoints or claim that an article landing page opens at a physical page.

Physical pages are one-based PDF positions, not printed page labels.
Coordinates are zero-based, half-open Unicode codepoints of one normalized
extracted page, using exactly the L1 pypdf 6.21.4 profile (NFKC, lowercase
hyphen-line-break join, whitespace joining). The reported SHA256 hashes the
UTF-8 bytes of that precise normalized slice. Each candidate is at most 3600
characters. Wholly fictional test sources can use `source_type: synthetic-text`,
one physical page, null DOI, `utf8-exact-v1` and a declared CC0 URL. A synthetic
draft also has no grant, and must never be represented as a publisher article.

## Meaning and identity

- **pending:** the local candidate has syntactically complete declarations,
  matching explicitly pinned file SHA/page count/profile, valid coordinates and
  observed excerpt hash; if an expected excerpt hash was provided it matches.
  It still requires human inspection of precise text, metadata, license and
  rights, recipient purpose/scope. A CC BY or CC0 declaration never approves it.
- **hold:** missing/unsupported declarations, unknown or changed version,
  unreadable source, bad extraction runtime, mismatched page count/hash,
  empty/out-of-range slice, mismatching excerpt hash, or DOI requiring a
  separate legacy review. A version mismatch does not extract the new file or
  silently retain an old excerpt hash.
- Invalid structure (including injected approval fields), duplicate identities,
  overlapping candidate spans, malformed values, excessive bounds, or
  recipient scope outside its explicit parent scope fails without producing a
  new queue. The source-level status is held if any child is held.

The queue is deterministic for the same semantic request and unchanged source
files, including order-independent source/span/recipient lists. Each source ID
binds declared metadata, expected/observed artifact SHA and observed page count;
each candidate ID additionally binds physical normalized coordinates,
observed/expected slice SHA, and candidate recipient scope. Source/version/URL,
coordinate, or scope changes produce new identifiers and queue SHA. No prior
approval is carried over. The queue uses an intentionally incompatible schema
and namespaced `draft-*` identifiers; the actual unchanged L1 catalog parser
rejects it even if the draft's exact SHA is supplied. The L1 release request
parser likewise rejects the draft itself. There is **no automatic conversion**
and no automatic release. A trusted human must perform separate L1 review
under its existing strict approval/target-policy process.

Output contains metadata, hashes and status/reason codes only, no excerpt text;
a parser/extraction error reports a fixed hold/rejection rather than source
content or stack trace. The operator-selected output is a new mode-0600 file
published by a no-overwrite atomic link. Outputs are never deleted or
overwritten on retry; if publication is unconfirmed, inspect the chosen
private destination before starting another draft. The CLI reads no
environment credentials and invokes no SQL or network client. PDF parsing
still consumes local resources; bounded artifact/span/page counts apply and
normalized-page retention is one selected page at a time.

## Verification

See `evaluation/mcp_review_draft/README.md` and metadata-only receipt
`evaluation/mcp_review_draft/observed.json`. No original PDF or excerpt text,
real credentials, user data, approval catalog, or grant is part of these
deliverables.


## December 30 public source planning inventory

Before preparing individual L3 requests, the [public source review inventory](../evaluation/mcp_public_source_review/README.md)
separates publisher license, Crossref license deposit, historical edition
pin and actual recipient/excerpt approvals. Six known open journal articles
and four foundational chapter DOI records were reviewed as metadata only.
Five eligible for metadata review, five HOLD, no real data access/transfer
or grants. The inventory is not an L3 request or L1 catalog; follow the
existing operator steps only after independent permission and local exact
version/span review.
