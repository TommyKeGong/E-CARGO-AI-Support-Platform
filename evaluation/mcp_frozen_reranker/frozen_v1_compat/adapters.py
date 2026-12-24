"""Explicit, lossless adapters for independent metadata-only source labels."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from bounds import HEX, Group, Question, Span, unique


@dataclass(frozen=True)
class Page:
    paper: str
    edition: str
    page: int
    sha256: str
    length: int

    def __post_init__(self):
        if (
            not self.paper
            or not HEX.fullmatch(self.edition)
            or not HEX.fullmatch(self.sha256)
            or type(self.page) is not int
            or self.page < 1
            or type(self.length) is not int
            or self.length < 1
        ):
            raise ValueError("Invalid verified page entry")


class CanonicalPages:
    """Only consume independently reconstructed exact PDF page receipts."""

    def __init__(self, rows: list[dict[str, Any]]):
        self.pages = {}
        for row in rows:
            p = Page(
                row["paper"],
                row["edition"],
                row["physical_pdf_page"],
                row["normalized_page_sha256"],
                row["normalized_chars"],
            )
            key = p.paper, p.edition, p.page
            if key in self.pages:
                raise ValueError("Repeated page receipt")
            self.pages[key] = p

    def span(
        self,
        id: str,
        paper: str,
        edition: str,
        page: int,
        start: int,
        end: int,
        declared_page_hash: str | None = None,
        char_cost: int | None = None,
    ) -> Span:
        receipt = self.pages.get((paper, edition, page))
        if receipt is None:
            raise ValueError("Unverified normalized physical page")
        if (
            declared_page_hash is not None and declared_page_hash != receipt.sha256
        ) or end > receipt.length:
            raise ValueError("Canonical page mismatch")
        return Span(
            id,
            paper,
            edition,
            page,
            receipt.sha256,
            start,
            end,
            end - start if char_cost is None else char_cost,
        )


def approved_bank(rows: list[dict], pages: CanonicalPages) -> tuple[Span, ...]:
    """Old repo approved-metadata-v1 fields, optional declared page hash.

    Upstream verification MUST establish that the actual runtime excerpt is
    the identified source slice. This adapter adds its canonical page digest
    from the separate sidecar, not from an arm-specific page claim.
    """
    spans = []
    for row in rows:
        # Reject accidental article-body transfer in the scoring process.
        if any(key in row for key in ("text", "body", "excerpt", "content")):
            raise ValueError("Expected metadata only")
        if not HEX.fullmatch(row["sha256"]):
            raise ValueError("Missing exact source span hash")
        if "pdf_page" in row and row["pdf_page"] != row["page"]:
            raise ValueError("Conflicting physical page aliases")
        if "source_key" in row and row["source_key"] != row["paper"]:
            raise ValueError("Conflicting paper aliases")
        spans.append(
            pages.span(
                row["id"],
                row["paper"],
                row["edition"],
                row["page"],
                row["start_char"],
                row["end_char"],
                row.get("normalized_page_sha256"),
                row.get("char_cost"),
            )
        )
    return unique(spans)


def canonical_bank(rows: list[dict], pages: CanonicalPages) -> tuple[Span, ...]:
    """Explicit normalized bank schema, separate from the old bank adapter."""
    spans = []
    for row in rows:
        ident, paper, edition, page, start, end = (
            row["id"],
            row["paper"],
            row["edition"],
            row["physical_pdf_page"],
            row["start_char"],
            row["end_char"],
        )
        if any(key in row for key in ("text", "body", "excerpt", "content")):
            raise ValueError("Expected metadata only")
        if not HEX.fullmatch(row["span_sha256"]):
            raise ValueError("Missing exact source span hash")
        spans.append(
            pages.span(
                ident,
                paper,
                edition,
                page,
                start,
                end,
                row["normalized_page_sha256"],
                row["char_cost"],
            )
        )
    return unique(spans)


def author_labels(
    qrels: dict, origins: dict, pages: CanonicalPages
) -> tuple[Question, ...]:
    """Question author's labels: preserve all groups and alternatives exactly."""
    refs = {}
    declared = {q["id"]: q for q in origins["origins"]}
    for ref in qrels["source_references"]:
        if ref["id"] in refs or not HEX.fullmatch(ref["sha256"]):
            raise ValueError("Invalid original source reference")
        refs[ref["id"]] = pages.span(
            ref["id"],
            ref["paper"],
            ref["edition"],
            ref["physical_pdf_page"],
            ref["start_char"],
            ref["end_char"],
        )
    result = []
    for q in qrels["questions"]:
        origin = declared[q["id"]]
        groups = tuple(
            Group(
                group["id"],
                tuple(
                    tuple(refs[id] for id in alt)
                    for alt in group["alternative_source_sets"]
                ),
            )
            for group in q["groups"]
        )
        if any(
            s.paper != origin["paper"]
            for g in groups
            for a in g.alternatives
            for s in a
        ):
            raise ValueError("Cross-source candidate reference")
        result.append(Question(q["id"], origin["answerable_candidate"], groups))
    if len(result) != len(declared) or {q.id for q in result} != declared.keys():
        raise ValueError("Question origin set mismatch")
    return tuple(result)


def independent_labels(qrels: dict, pages: CanonicalPages) -> tuple[Question, ...]:
    """Independent source-reader V1 labels: no reconciliation with author."""
    if qrels["schema"] != "v1-independent-source-qrels-1":
        raise ValueError("Unknown independent reviewer schema")
    refs = {}
    for id, ref in qrels["spans"].items():
        if not HEX.fullmatch(ref["span_sha256"]):
            raise ValueError("Invalid independently stated range hash")
        if ref["chars"] != ref["end_char"] - ref["start_char"]:
            raise ValueError("Invalid independently stated span length")
        refs[id] = pages.span(
            id,
            ref["source"],
            ref["edition_sha256"],
            ref["physical_page"],
            ref["start_char"],
            ref["end_char"],
            ref["normalized_page_sha256"],
        )
    result = []
    for q in qrels["questions"]:
        if q["source_status"] not in ("complete", "insufficient_scope"):
            raise ValueError("Unsupported answerability status")
        # Reviewer defines group order, not IDs; make stable ordinal IDs.
        groups = tuple(
            Group(
                f"G{i}",
                tuple(tuple(refs[id] for id in alt) for alt in group["alternatives"]),
            )
            for i, group in enumerate(q["required_claim_groups"], 1)
        )
        if any(
            s.paper != q["source"] for g in groups for a in g.alternatives for s in a
        ):
            raise ValueError("Cross-source independent reference")
        result.append(Question(q["id"], q["source_status"] == "complete", groups))
    if len({q.id for q in result}) != len(result):
        raise ValueError("Repeated independent question")
    return tuple(result)
