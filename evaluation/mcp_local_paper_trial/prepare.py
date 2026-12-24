"""Build a private, two-excerpt pack from exact pre-reviewed CC BY editions, offline."""

from __future__ import annotations

import argparse
import io
import json
import logging
import os
import re
import sys
import unicodedata
from hashlib import sha256
from pathlib import Path

import pypdf
from app.evidence.service import Evidence, MemoryRepository
from app.evidence.stdio_pack import parse_pack

META = (
    Path(__file__).resolve().parents[1]
    / "mcp_licensed_retrieval/frozen/corpus-metadata.jsonl"
)
META_SHA = "322fef5a108270bb4612baa393a35a458284fe7613eac6ec15bea1b079f214bb"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
ATTRIBUTION = {
    "agra": "Yin Sheng, Haibin Zhu, Xiaopeng Huang & Yuhang Zhang (2026); excerpt normalized from the publisher PDF",
    "training": "Xue Yan, Ruisi Yang, Heap-Yih Chong & Minyu Feng (2023); excerpt normalized from the publisher PDF",
}
PINS = {
    "agra": (
        "758cb987c81a620ca589cf6eb49fc70cd55d0f5c419993b0ba3d630a2a1a8d14",
        35,
        "agra-project-role-model",
        "10.3390/app162010298",
        "ev1_c4c94c847dcee50e9af085ded02d00dcd06d2b090712a86dcfa9ca53e6ca926f",
    ),
    "training": (
        "c35926967506fa6c9d8968c07bb3d0a5e8632fa556cf2a9f0a8878ea0cb99be3",
        16,
        "training-abstract-growth",
        "10.3390/buildings13020482",
        "ev1_4e2f9b17c1f2dba32b3332edbfd996ed1f3cb0df0e9bf43c6f666134cae64f6d",
    ),
}


def digest(data):
    return sha256(data).hexdigest()


def read_bounded(path, limit):
    if not path.is_file() or path.is_symlink():
        raise ValueError("Expected regular file")
    with path.open("rb") as file:
        data = file.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Unexpected file size")
    return data


def normalize(text):
    # Same pinned E2 extractor/normalization; parse only the selected pages.
    return " ".join(
        unicodedata.normalize(
            "NFKC", re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", text)
        ).split()
    )


def prepare(paths, principal, reviewed=False):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", principal):
        raise ValueError("Invalid principal")
    if pypdf.__version__ != "6.21.4":
        raise ValueError("Unexpected extractor version")
    meta = read_bounded(META, 1024 * 1024)
    if digest(meta) != META_SHA:
        raise ValueError("Unexpected metadata version")
    rows = {row["id"]: row for row in map(json.loads, meta.splitlines())}
    sources, items, receipts = [], [], []
    for key, (edition, pages, label, doi, expected_id) in PINS.items():
        # Hash the exact bytes that the parser will subsequently consume.
        data = read_bounded(paths[key], 16 * 1024 * 1024)
        if digest(data) != edition:
            raise ValueError(f"Wrong PDF edition: {key}")
        row = rows[label]
        if (row["paper"], row["edition"], row["doi"], row["license_url"]) != (
            key,
            edition,
            doi,
            LICENSE,
        ):
            raise ValueError("Metadata mismatch")
        pdf = pypdf.PdfReader(io.BytesIO(data))
        page, start, end = row["page"], row["start_char"], row["end_char"]
        if len(pdf.pages) != pages or not 1 <= page <= pages:
            raise ValueError("PDF page mismatch")
        text = normalize(pdf.pages[page - 1].extract_text())
        if (
            not 0 <= start < end <= len(text)
            or row["locator"] != f"p{page}:{start}-{end}"
        ):
            raise ValueError("Invalid excerpt locator")
        text = text[start:end]
        if digest(text.encode()) != row["sha256"]:
            raise ValueError("Excerpt digest mismatch")
        url_base = row["publisher"] + "/pdf"
        if row["url"] != f"{url_base}#page={page}":
            raise ValueError("Source URL mismatch")
        evidence = Evidence(
            key,
            edition,
            row["locator"],
            row["title"],
            text,
            row["url"],
            page,
            doi,
            None,
            ATTRIBUTION[key],
            LICENSE,
        )
        if evidence.id != expected_id:
            raise ValueError("Evidence version mismatch")
        sources.append(
            {
                "source": key,
                "edition": edition,
                "title": row["title"],
                "doi": doi,
                "isbn": None,
                "url_base": url_base,
                "attribution": ATTRIBUTION[key],
                "license_url": LICENSE,
                "external_transfer": reviewed,
            }
        )
        items.append(
            {
                "id": evidence.id,
                "source": key,
                "edition": edition,
                "locator": row["locator"],
                "page": page,
                "text": text,
                "text_sha256": row["sha256"],
                "external_transfer": reviewed,
            }
        )
        receipts.append(
            {
                "doi": doi,
                "edition_sha256": edition,
                "evidence_id": evidence.id,
                "excerpt_sha256": row["sha256"],
                "pdf_page": page,
                "license_url": LICENSE,
            }
        )
    pack = {
        "schema": "ecargo-stdio-pack-v1",
        "principal": principal,
        "sources": sources,
        "items": items,
    }
    payload = (json.dumps(pack, ensure_ascii=False, indent=2) + "\n").encode()
    releases = parse_pack(payload, principal)
    if len(MemoryRepository(releases).visible(principal)) != (2 if reviewed else 0):
        raise ValueError("Invalid validated pack")
    return payload, receipts


def write_new(path, payload):
    if not path.is_absolute() or not path.parent.is_dir() or path.parent.is_symlink():
        raise ValueError("Use an existing private directory and absolute NEW filename")
    parent = path.parent.stat()
    if os.name == "posix" and (parent.st_uid != os.getuid() or parent.st_mode & 0o077):
        raise ValueError("Output directory must be private (mode 0700)")
    if path.exists() or path.is_symlink():
        raise ValueError("Will not overwrite existing path")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags, 0o600), "wb") as file:
        file.write(payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agra-pdf", required=True, type=Path)
    parser.add_argument("--training-pdf", required=True, type=Path)
    parser.add_argument("--principal", required=True)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--dry-run", action="store_true")
    choice.add_argument("--output", type=Path)
    parser.add_argument(
        "--reviewed-external-transfer",
        action="store_true",
        help="Operator explicitly reviewed both excerpts and approves delivery to their chosen host",
    )
    a = parser.parse_args()
    logging.getLogger("pypdf").disabled = True
    logging.getLogger("pypdf._cmap").setLevel(logging.CRITICAL)
    try:
        if a.output and not a.reviewed_external_transfer:
            raise ValueError("Explicit external-transfer review required")
        if a.dry_run and a.reviewed_external_transfer:
            raise ValueError("Dry-run requires no transfer approval")
        payload, receipts = prepare(
            {"agra": a.agra_pdf, "training": a.training_pdf},
            a.principal,
            reviewed=bool(a.output),
        )
        if a.output:
            write_new(a.output, payload)
        print(
            json.dumps(
                {
                    "mode": "pack-written" if a.output else "dry-run",
                    "external_transfer_reviewed": bool(a.output),
                    "metadata_sha256": META_SHA,
                    "extractor": "pypdf 6.21.4",
                    "passages": receipts,
                    "model_provider_calls": 0,
                },
                indent=2,
            )
        )
    except Exception:  # noqa: BLE001 (CLI error boundary; no parser data in logs)
        # Do not log exception messages from PDF parsers or arbitrary file paths.
        print(
            "Preparation refused: check exact edition, frozen metadata, review flag, and new private output path.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
