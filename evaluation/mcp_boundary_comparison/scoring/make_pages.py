"""Optional offline precursor: canonical PDF page receipts, never output text.

Unlike the pure stdlib scorer, reconstructing receipts needs pypdf 6.21.4.
Run only with independently authorized exact source editions.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import unicodedata
from pathlib import Path

import pypdf

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "mcp_t2_candidate_depth" / "qrels-candidate.json"
PIN = "001d0f70f60587b5938df7e3978e745946d6a69084ace77860ff185521695171"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_pages(paths: dict[str, Path]) -> list[dict]:
    if pypdf.__version__ != "6.21.4" or sha(BASE.read_bytes()) != PIN:
        raise ValueError("Wrong exact extractor or source metadata")
    versions = json.loads(BASE.read_bytes())["source_metadata"]
    if not paths or set(paths) - versions.keys():
        raise ValueError("Unknown source selection")
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    output = []
    for paper, path in sorted(paths.items()):
        expected = versions[paper]
        if sha(path.read_bytes()) != expected["edition"]:
            raise ValueError("Unexpected PDF edition")
        pdf = pypdf.PdfReader(path)
        if len(pdf.pages) != expected["physical_pages"]:
            raise ValueError("Physical page count mismatch")
        for page, raw in enumerate(pdf.pages, 1):
            normalized = " ".join(
                unicodedata.normalize(
                    "NFKC", re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", raw.extract_text())
                ).split()
            )
            output.append(
                {
                    "paper": paper,
                    "edition": expected["edition"],
                    "physical_pdf_page": page,
                    "normalized_page_sha256": sha(normalized.encode()),
                    "normalized_chars": len(normalized),
                }
            )
    return output


def main():
    ap = argparse.ArgumentParser()
    for name in ("agra", "training", "privacy", "maintenance", "offload", "gmraccf"):
        ap.add_argument(f"--{name}", type=Path)
    args = ap.parse_args()
    print(json.dumps(make_pages({k: v for k, v in vars(args).items() if v}), indent=2))


if __name__ == "__main__":
    main()
