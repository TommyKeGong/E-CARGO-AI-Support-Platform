"""Reconstruct pinned P2 384-span bank by exact PDF offsets and metadata only.

Never reads old question files, raw corpus JSONL, scoring labels or T2 qrels.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from app.evidence.service import Evidence

ROOT = Path(__file__).resolve().parents[2]
BANK_SHA = "075aaad17052f6392a07280a38ff028afbaa5c20bdfc78e1149aefbe843c307c"
PINS = {
    "evaluation/mcp_external_source_pairs/bank-verified.json": BANK_SHA,
    "evaluation/mcp_academic_scope/scopes.json": "ee19dec9ea745bdd83749e74f24c3bd731766316ed8e6e02efa0545e1ee6de3c",
    "evaluation/mcp_academic_scope/approved-315-metadata.jsonl": "e94bce4aecc00c309fec6e881fb58b1000c493d20d16c65ca530e4c4d9f63906",
    "evaluation/mcp_licensed_smoke/manifest.json": "1ea158b1bbcaf8f03808b064efceef5d2ed6210b5d3e94e0dba56a3a74640e6a",
    "evaluation/mcp_multisource_retrieval/frozen/sources.json": "eb0d737f98382f74e33fa2a86ba0ed817c930832f1ee282925d1b44a21387cf1",
    "evaluation/mcp_gmraccf_pool/approved-metadata.jsonl": "97c79744b4fdf3de692421f05435481b6e57e180f46bb1f8f3314534c81855a4",
}
SIXTH = "gmraccf"
SIXTH_SHA = "774f4991be07f83bc3fb10902b75150a19920ae159fa4d0d32fb8cbf59ed7167"
COUNTS = {
    "agra": 107,
    "training": 46,
    "privacy": 48,
    "maintenance": 64,
    "offload": 50,
    SIXTH: 69,
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pinned(name):
    raw = (ROOT / name).read_bytes()
    if sha(raw) != PINS[name]:
        raise ValueError("Pinned bank metadata mismatch")
    return raw


def normalize(text):
    return " ".join(
        unicodedata.normalize(
            "NFKC", re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", text)
        ).split()
    )


@dataclass(frozen=True)
class Entry:
    evidence: Evidence
    excerpt_id: str
    page_count: int


def load_bank():
    import pypdf

    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    if pypdf.__version__ != "6.21.4":
        raise ValueError("Wrong exact PDF extraction profile")
    bank = json.loads(pinned("evaluation/mcp_external_source_pairs/bank-verified.json"))
    if (
        bank["source_counts"] != COUNTS
        or bank["external_transfer_authorization"] is not False
        or bank["human_review_or_production_claim"] is not False
    ):
        raise ValueError("Not the frozen evaluation-only bank")
    expected = {r["excerpt_id"]: r for r in bank["bank"]}
    if len(expected) != 384:
        raise ValueError("Unexpected bank size")
    scope = json.loads(pinned("evaluation/mcp_academic_scope/scopes.json"))
    sources = {x["key"]: x for x in scope["sources"]}
    prior = [
        *json.loads(pinned("evaluation/mcp_licensed_smoke/manifest.json"))["articles"],
        *json.loads(pinned("evaluation/mcp_multisource_retrieval/frozen/sources.json"))[
            "articles"
        ],
    ]
    authors = {x["key"]: (x["authors"], x["year"]) for x in prior}
    authors["offload"] = (
        sources["offload"]["authors"],
        int(sources["offload"]["published"][:4]),
    )
    meta = []
    for filename in (
        "evaluation/mcp_academic_scope/approved-315-metadata.jsonl",
        "evaluation/mcp_gmraccf_pool/approved-metadata.jsonl",
    ):
        meta.extend(json.loads(line) for line in pinned(filename).splitlines() if line)
    if len(meta) != 384 or {r["id"] for r in meta} != set(expected):
        raise ValueError("Metadata bank identity mismatch")
    sources[SIXTH] = {
        "pdf_path": "../p1-approved/gmraccf.pdf",
        "edition": SIXTH_SHA,
        "pages": 15,
        "doi": "10.26599/tst.2023.9010145",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
    }
    approved = {}
    for key, rows in sorted(_group(meta).items()):
        source = sources[key]
        pdf_path = (ROOT / source["pdf_path"]).resolve(strict=True)
        if sha(pdf_path.read_bytes()) != source["edition"]:
            raise ValueError("Exact local publisher PDF differs")
        pdf = pypdf.PdfReader(pdf_path)
        if len(pdf.pages) != source["pages"]:
            raise ValueError("Physical page count differs")
        cache = {}
        ranges = defaultdict(list)
        for row in rows:
            bank_row = expected[row["id"]]
            page, low, high = row["page"], row["start_char"], row["end_char"]
            if (
                row["source_key"] != key
                or row["edition"] != source["edition"]
                or row["doi"].casefold() != source["doi"].casefold()
                or row["license_url"] != "https://creativecommons.org/licenses/by/4.0/"
                or bank_row["edition"] != source["edition"]
                or bank_row["physical_page"] != page
                or bank_row["start_char"] != low
                or bank_row["end_char"] != high
                or row["locator"] != f"p{page}:{low}-{high}"
                or bank_row["locator"] != row["locator"]
                or not 1 <= page <= source["pages"]
                or any(low < b and a < high for a, b in ranges[page])
            ):
                raise ValueError("Source/span provenance mismatch")
            ranges[page].append((low, high))
            if page not in cache:
                cache[page] = normalize(pdf.pages[page - 1].extract_text())
            body = cache[page][low:high]
            if (
                not 0 <= low < high <= len(cache[page])
                or not 1 <= len(body) <= 3600
                or sha(body.encode()) != row["sha256"]
                or row["sha256"] != bank_row["excerpt_sha256"]
                or len(body) != bank_row["unicode_chars"]
                or sha(cache[page].encode()) != bank_row["normalized_page_sha256"]
            ):
                raise ValueError("Exact normalized excerpt differs")
            if key == SIXTH:
                attribution = row["attribution"]
            else:
                author, year = authors[key]
                attribution = (
                    f"{author} ({year}); excerpt normalized from the publisher PDF"
                )
            item = Evidence(
                key,
                row["edition"],
                row["locator"],
                row["title"],
                body,
                row["url"],
                page,
                row["doi"].casefold(),
                None,
                attribution,
                row["license_url"],
            )
            if item.id != bank_row["evidence_id"] or item.id in approved:
                raise ValueError("Evidence ID mismatch")
            approved[item.id] = Entry(item, row["id"], source["pages"])
    if (
        Counter(v.evidence.source for v in approved.values()) != COUNTS
        or sha(json.dumps(sorted(approved), separators=(",", ":")).encode())
        != bank["all_ids_sha256"]
    ):
        raise ValueError("Reconstructed bank differs")
    return approved


def _group(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["paper"]].append(r)
    return groups
