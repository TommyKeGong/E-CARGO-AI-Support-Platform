"""Bridge an explicitly reviewed catalog to unchanged H1b evidence lifecycle."""

from __future__ import annotations

from .approval_catalog import ApprovalCatalog
from .operator_input import Excerpt, exact_dict, principals
from .service import Evidence


def evidence_for_entry(item, body):
    locator = f"p{item.page}:{item.low}-{item.high}"
    evidence = Evidence(
        item.source_key,
        item.artifact_sha,
        locator,
        item.title,
        body,
        item.citation_base + ("#page=" + str(item.page) if item.source_type == "cc-by-pdf" else ""),
        item.page,
        item.doi,
        attribution=item.attribution,
        license_url=item.license_url,
    )
    return evidence


class ReviewedLoader:
    def __init__(self, catalog: ApprovalCatalog):
        self.catalog = catalog

    def __call__(self, row, allowed):
        exact_dict(row, "kind catalog_sha approval_id excerpt_id edition excerpt_sha principals")
        if row["kind"] != "reviewed" or row["catalog_sha"] != self.catalog.sha:
            raise ValueError("Requested grant does not reference active catalog")
        item = self.catalog.get(row["approval_id"], row["excerpt_id"])
        if row["edition"] != item.artifact_sha or row["excerpt_sha"] != item.text_sha:
            raise ValueError("Requested edition/excerpt differs from reviewed scope")
        callers = principals(row["principals"], allowed & frozenset(item.recipients))
        body = self.catalog.text(item)
        evidence = evidence_for_entry(item, body)
        approval = {
            "catalog_sha": self.catalog.sha,
            "catalog_id": self.catalog.id,
            "review_revision": self.catalog.revision,
            "approval_id": item.approval_id,
            "excerpt_id": item.excerpt_id,
            "authority_sha": item.authority_sha,
        }
        if self.catalog.review_profile:
            approval.update(
                review_profile=self.catalog.review_profile, source_limit=self.catalog.source_limit
            )
        return Excerpt(
            evidence,
            item.artifact_sha,
            item.page_count,
            callers,
            "licensed" if item.source_type == "cc-by-pdf" else "synthetic",
            approval,
        )
