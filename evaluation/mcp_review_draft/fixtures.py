"""Wholly fictional local source fixtures for draft review; no release authority."""

from __future__ import annotations

from pathlib import Path

from app.evidence.approval_catalog import CC0, CC_BY, NORMALIZER, SYNTH_NORMALIZER
from app.evidence.operator_input import sha
from app.evidence.review_draft import PURPOSE, REQUEST_FORMAT


def private_write(path: Path, data: bytes):
    path.write_bytes(data)
    path.chmod(0o600)


def synthetic_pdf(path: Path, body: str):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {NameObject("/F1"): writer._add_object(font)}
            )
        }
    )
    stream = DecodedStreamObject()
    # Callers in this fixture use only ASCII words, no PDF metacharacters.
    assert all(c.isascii() and (c.isalnum() or c in " .-") for c in body)
    stream.set_data(("BT /F1 12 Tf 72 720 Td (" + body + ") Tj ET").encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as f:
        writer.write(f)
    path.chmod(0o600)


def source(path: Path, name: str, *, pdf=False, start=0, end=12):
    return {
        "source_ref": name,
        "source_type": "pdf" if pdf else "synthetic-text",
        "artifact": path.name,
        "expected_artifact_sha": sha(path.read_bytes()),
        "publication_version": "fictional edition one",
        "page_count": 1,
        "doi": f"10.5555/{name}" if pdf else None,
        "title": "Invented source " + name,
        "authors": "Invented fixture author",
        "year": 2025,
        "publisher_url": f"https://example.invalid/{name}/publisher",
        "source_url": f"https://example.invalid/{name}/source",
        "declared_license_url": CC_BY if pdf else CC0,
        "license_evidence_url": f"https://example.invalid/{name}/license-declaration",
        "normalization": NORMALIZER if pdf else SYNTH_NORMALIZER,
        "candidate_recipients": ["reviewer-one", "reviewer-two"],
        "excerpts": [
            {
                "candidate_ref": "part-a",
                "physical_page": 1,
                "start": start,
                "end": end,
                "expected_text_sha": None,
                "candidate_recipients": ["reviewer-one"],
            }
        ],
    }


def request(*sources):
    return {
        "format": REQUEST_FORMAT,
        "purpose": PURPOSE,
        "candidate_recipients": ["reviewer-one", "reviewer-two"],
        "sources": list(sources),
    }
