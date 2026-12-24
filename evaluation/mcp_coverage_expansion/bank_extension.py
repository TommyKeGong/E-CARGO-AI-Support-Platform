"""Rebuild exact pre-frozen CE1 A/B banks; no queries, labels, or retrieval."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import logging
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from app.evidence.service import Evidence

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PINS = {
    "source_editor/expansion-metadata.jsonl": "5d81535eeeb7b2fd83f1c6ceffa8517a0bd4403fde76eca59ed01c36b77b36af",
    "source-audit.json": "61fab0af7cf2deb8ec523c6c3fb64cc76be91c7f392e2b3bae27dfef5f0419ae",
    "admission.json": "7e99567e3bd05d265ca6f900fc09fcf313d7a6321ca7bd2848ea65a1bf0ac10e",
}
OLD_BANK_CODE = "42305ae79d0dd6d60205bfced104f56b18d1244f48524b37baa60589a0df5fa8"
OLD_BANK_SHA = "075aaad17052f6392a07280a38ff028afbaa5c20bdfc78e1149aefbe843c307c"
OLD_IDS = "0c92b4a0830a4a12c70501585e1d3120eb8672232c024dcb6e7c9742a7695611"
SOURCES = {
    "training": (
        "../e3-frozen/training.pdf",
        "c35926967506fa6c9d8968c07bb3d0a5e8632fa556cf2a9f0a8878ea0cb99be3",
        16,
        "https://www.mdpi.com/2075-5309/13/2/482",
    ),
    "offload": (
        "../p1-approved/offload-v2.pdf",
        "eb7b903406b28c4a9e2a6d3e60c1381af7247532936667ee7f1339540cb5da5a",
        31,
        "https://www.mdpi.com/2079-9292/13/2/313",
    ),
}


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def bytes_pin(path, digest):
    raw = path.read_bytes()
    require(sha(raw) == digest, "Frozen material metadata/code mismatch")
    return raw


def load_old():
    path = ROOT / "evaluation/mcp_candidate_depth/bank.py"
    bytes_pin(path, OLD_BANK_CODE)
    spec = importlib.util.spec_from_file_location("ce1_old_bank", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    require(mod.BANK_SHA == OLD_BANK_SHA, "Wrong baseline")
    bank = mod.load_bank()
    require(len(bank) == 384 and ids_sha(bank) == OLD_IDS, "Baseline IDs mismatch")
    return bank, mod.Entry, mod.normalize


def ids_sha(bank):
    return sha(json.dumps(sorted(bank), separators=(",", ":")).encode())


def build_banks():
    import pypdf

    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    require(pypdf.__version__ == "6.21.4", "Wrong extraction profile")
    baseline, Entry, normalize = load_old()
    metadata = {
        row["id"]: row
        for row in map(
            json.loads,
            bytes_pin(HERE / "source_editor/expansion-metadata.jsonl",
                      PINS["source_editor/expansion-metadata.jsonl"]).splitlines(),
        )
    }
    audit = json.loads(bytes_pin(HERE / "source-audit.json", PINS["source-audit.json"]))
    admit = json.loads(bytes_pin(HERE / "admission.json", PINS["admission.json"]))
    allowed = set(admit["eligible_ids"])
    held = set(admit["held_ids"])
    require(
        len(metadata) == 65
        and len(allowed) == 58
        and len(held) == 7
        and allowed.isdisjoint(held)
        and allowed | held == set(metadata)
        and {r["id"] for r in audit["items"] if r["decision"] == "eligible"} == allowed
        and {r["id"] for r in audit["items"] if r["decision"] == "hold"} == held
        and admit["old_ids_sha256"] == OLD_IDS
        and admit["no_replacements"] is True,
        "Frozen admission mismatch",
    )

    from io import BytesIO

    pdfs = {}
    for key, (path, digest, page_count, _) in SOURCES.items():
        pdfs[key] = pypdf.PdfReader(BytesIO(bytes_pin(ROOT / path, digest)))
        require(len(pdfs[key].pages) == page_count, "Wrong physical page count")
    old_ranges = defaultdict(list)
    template = {}
    old_hashes = set()
    for entry in baseline.values():
        e = entry.evidence
        old_hashes.add(sha(e.text.encode()))
        match = re.fullmatch(r"p(\d+):(\d+)-(\d+)", e.locator)
        require(match is not None, "Unexpected old source locator")
        pg, lo, hi = map(int, match.groups())
        old_ranges[e.source, pg].append((lo, hi))
        if e.source in SOURCES:
            template[e.source] = e
    require(set(template) == set(SOURCES), "Wrong old source identity")
    new_ranges = defaultdict(list)
    new_hashes = set()
    cache = {}
    union = dict(baseline)
    added = {}
    for row in sorted(metadata.values(), key=lambda r: (
        r["source_key"], r["page"], r["start_char"], r["end_char"])):
        source, page, lo, hi = (
            row["source_key"], row["page"], row["start_char"], row["end_char"]
        )
        _, digest, page_count, publisher = SOURCES[source]
        require(
            type(page) is type(lo) is type(hi) is int
            and 1 <= page <= page_count and 0 <= lo < hi
            and row["edition"] == digest
            and row["paper"] == source
            and row["pdf_page"] == page
            and row["publisher"] == publisher
            and row["title"] == template[source].title
            and row["doi"].casefold() == template[source].doi
            and row["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
            and row["url"] == publisher + f"/pdf#page={page}"
            and row["locator"] == row["loc"] == f"p{page}:{lo}-{hi}",
            "Unexpected supplemental source provenance",
        )
        require(not any(lo < b and a < hi for a, b in
                        old_ranges[source, page] + new_ranges[source, page]),
                "Overlapping approved excerpt")
        new_ranges[source, page].append((lo, hi))
        if (source, page) not in cache:
            cache[source, page] = normalize(pdfs[source].pages[page - 1].extract_text())
        full = cache[source, page]
        body = full[lo:hi]
        require(
            0 <= lo < hi <= len(full)
            and 1 <= len(body) <= 640
            and len(body) == row["unicode_chars"]
            and sha(full.encode()) == row["normalized_page_sha256"]
            and sha(body.encode()) == row["sha256"]
            and row["sha256"] not in old_hashes | new_hashes,
            "Supplemental normalized excerpt differs",
        )
        new_hashes.add(row["sha256"])
        if row["id"] in held:
            continue  # checked source but not admitted; never substituted
        # Keep the historical Evidence attribution/provenance recipe for the
        # exact same source. Generic publisher link does not prove live edition.
        e = Evidence(source, digest, row["locator"], row["title"], body,
                     row["url"], page, row["doi"].casefold(), None,
                     template[source].attribution, row["license_url"])
        require(e.id not in union, "Duplicate evidence identity")
        entry = Entry(e, row["id"], page_count)
        added[e.id] = entry
        union[e.id] = entry
    require(
        len(added) == 58 and len(union) == 442
        and Counter(x.evidence.source for x in added.values())
        == {"training": 6, "offload": 52}
        and sum(len(x.evidence.text) for x in added.values()) == 8408
        and all(union[k] is v for k, v in baseline.items()),
        "Final corpus mismatch",
    )
    return baseline, union


def alias_map(union):
    # Fixed opaque labels. All 442 rows mixed before reviewer inspection.
    ids = sorted(union, key=lambda key: sha(("ce1-masked-pool-v1|" + key).encode()))
    return {evidence_id: f"M{i:04d}" for i, evidence_id in enumerate(ids, 1)}


def metadata_rows(baseline, union):
    aliases = alias_map(union)
    return [
        {
            "alias": aliases[key],
            "evidence_id": key,
            "excerpt_id": item.excerpt_id,
            "in_A": key in baseline,
            "source": item.evidence.source,
            "edition": item.evidence.edition,
            "page": item.evidence.page,
            "locator": item.evidence.locator,
            "unicode_chars": len(item.evidence.text),
            "text_sha256": sha(item.evidence.text.encode()),
        }
        for key, item in sorted(union.items(), key=lambda kv: aliases[kv[0]])
    ]
