"""Reconstruct exact local source ranges for validation, never emit source prose."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import unicodedata
from pathlib import Path

import pypdf

FROZEN_SHA = "6fe569e0d34dafcacb4d7bfa949a6a0a8a1191409c0edd573536ffcb1da2f5b7"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize(body: str) -> str:
    return " ".join(
        unicodedata.normalize(
            "NFKC", re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", body)
        ).split()
    )


def verify(path: Path):
    frozen = Path(__file__).with_name("frozen.json").read_bytes()
    if sha(frozen) != FROZEN_SHA or pypdf.__version__ != "6.21.4":
        raise ValueError("Frozen metadata or extraction version mismatch")
    config = json.loads(frozen)
    source = config["source"]
    raw = path.read_bytes()
    if len(raw) != source["bytes"] or sha(raw) != source["sha256"]:
        raise ValueError("Unverified PDF edition")
    logger = logging.getLogger("pypdf")
    logger.setLevel(logging.CRITICAL)
    pdf = pypdf.PdfReader(path)
    if len(pdf.pages) != source["physical_pages"]:
        raise ValueError("Unverified page count")
    normalized = {}
    intervals = {}
    for span in config["spans"]:
        page = span["physical_pdf_page"]
        low, high = span["start_char"], span["end_char"]
        if page not in normalized:
            normalized[page] = normalize(pdf.pages[page - 1].extract_text())
        text = normalized[page]
        local = intervals.setdefault(page, [])
        if (
            not 1 <= page <= len(pdf.pages)
            or span["printed_page"] != 246 + page
            or span["locator"] != f"p{page}:{low}-{high}"
            or not 0 <= low < high <= len(text)
            or any(low < b and a < high for a, b in local)
            or sha(text.encode()) != span["normalized_page_sha256"]
            or sha(text[low:high].encode()) != span["sha256"]
        ):
            raise ValueError("Frozen excerpt reconstruction mismatch")
        local.append((low, high))
    return {
        "frozen_sha256": FROZEN_SHA,
        "source_sha256": source["sha256"],
        "source_pages": len(pdf.pages),
        "spans_verified": len(config["spans"]),
        "distinct_physical_pages": len(normalized),
        "question_count": len(config["questions"]),
        "no_source_text_emitted": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.pdf), indent=2))
