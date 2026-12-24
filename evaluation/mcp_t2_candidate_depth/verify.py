"""Validate frozen candidate question/qrel metadata against exact approved PDFs.
No ranking, model calls or source output. Does not adjudicate semantic labels.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import unicodedata
from collections import Counter
from pathlib import Path

import pypdf

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
QUESTIONS_SHA = "56e57aa525074702ccedf1d5189fd6c30e17f38eed77187637ed6ef4c77e4fef"
QREL_SHA = "001d0f70f60587b5938df7e3978e745946d6a69084ace77860ff185521695171"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def norm(body):
    return " ".join(
        unicodedata.normalize(
            "NFKC", re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", body)
        ).split()
    )


def verify(paths):
    qraw = (HERE / "questions-frozen.jsonl").read_bytes()
    rraw = (HERE / "qrels-candidate.json").read_bytes()
    if (
        sha(qraw) != QUESTIONS_SHA
        or sha(rraw) != QREL_SHA
        or pypdf.__version__ != "6.21.4"
    ):
        raise ValueError("Frozen metadata/extractor mismatch")
    questions = [json.loads(line) for line in qraw.splitlines()]
    qrels = json.loads(rraw)
    approved = []
    for path, digest in qrels["approved_metadata_sha256"].items():
        raw = (ROOT / path).read_bytes()
        if sha(raw) != digest:
            raise ValueError("Approved metadata mismatch")
        approved.extend(json.loads(line) for line in raw.splitlines())
    if len(approved) != 384 or any("text" in row for row in approved):
        raise ValueError("Invalid approved candidate metadata")
    papers = qrels["source_metadata"]
    pages = {}
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    for paper, r in papers.items():
        raw = paths[paper].read_bytes()
        if sha(raw) != r["edition"]:
            raise ValueError("PDF edition mismatch")
        pdf = pypdf.PdfReader(paths[paper])
        if len(pdf.pages) != r["physical_pages"]:
            raise ValueError("Physical page count mismatch")
        pages[paper] = [norm(page.extract_text()) for page in pdf.pages]
    byalias = {}
    counts = Counter()
    for row in approved:
        paper = row["paper"]
        page, lo, hi = row["page"], row["start_char"], row["end_char"]
        if (
            row["id"] in byalias
            or row["edition"] != papers[paper]["edition"]
            or row["doi"] != papers[paper]["doi"]
            or not 1 <= page <= len(pages[paper])
            or not 0 <= lo < hi <= len(pages[paper][page - 1])
            or sha(pages[paper][page - 1][lo:hi].encode()) != row["sha256"]
        ):
            raise ValueError("Approved metadata identity mismatch")
        byalias[row["id"]] = row
        counts[paper] += 1
    refs = {}
    for row in qrels["physical_source_refs"]:
        paper = row["paper"]
        page, lo, hi = row["physical_pdf_page"], row["start_char"], row["end_char"]
        if (
            row["id"] in refs
            or row["edition"] != papers[paper]["edition"]
            or row["doi"] != papers[paper]["doi"]
            or not 1 <= page <= len(pages[paper])
            or not 0 <= lo < hi <= len(pages[paper][page - 1])
            or row["locator"] != f"p{page}:{lo}-{hi}"
            or hi - lo != row["unicode_chars"]
            or sha(pages[paper][page - 1][lo:hi].encode()) != row["sha256"]
        ):
            raise ValueError("Source reference mismatch")
        if row["pool_approved"] != (row["id"] in byalias):
            raise ValueError("Incorrect pool eligibility")
        if row["pool_approved"]:
            meta = byalias[row["id"]]
            if (meta["page"], meta["start_char"], meta["end_char"], meta["sha256"]) != (
                page,
                lo,
                hi,
                row["sha256"],
            ):
                raise ValueError("Pool reference ID mismatch")
        refs[row["id"]] = row
    checked = 0
    for q, r in zip(questions, qrels["questions"], strict=True):
        if (q["id"], q["paper"], q["doi"]) != (r["id"], r["paper"], r["doi"]):
            raise ValueError("Question/qrel pairing mismatch")
        for group in r["evidence_groups"]:
            all_ids = [
                *group["source_refs"],
                *group["partial_aliases"],
                *(a for alt in group["alternatives"] for a in alt),
            ]
            if any(refs[a]["paper"] != q["paper"] for a in all_ids) or any(
                not refs[a]["pool_approved"]
                for alt in group["alternatives"]
                for a in alt
            ):
                raise ValueError("Source-scope or pool provenance mismatch")
            checked += 1
    return {
        "questions_sha256": QUESTIONS_SHA,
        "draft_qrels_sha256": QREL_SHA,
        "verified_source_versions": len(papers),
        "verified_approved_spans": len(byalias),
        "per_source_approved_counts": dict(counts),
        "verified_source_and_pool_refs": len(refs),
        "verified_question_group_structures": checked,
        "source_text_emitted": False,
        "independent_semantic_review_done": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("agra", "training", "privacy", "maintenance", "offload", "gmraccf"):
        parser.add_argument("--" + name, type=Path, required=True)
    print(json.dumps(verify(vars(parser.parse_args())), indent=2))
