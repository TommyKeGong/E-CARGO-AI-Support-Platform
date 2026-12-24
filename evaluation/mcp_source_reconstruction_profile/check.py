"""Local source-integrity extraction comparison; no text outputs, relevance or ranking."""

import argparse
import hashlib
import importlib.metadata as md
import json
import logging
import os
import re
import sys
import unicodedata
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EDITION = "774f4991be07f83bc3fb10902b75150a19920ae159fa4d0d32fb8cbf59ed7167"
BANK = "075aaad17052f6392a07280a38ff028afbaa5c20bdfc78e1149aefbe843c307c"
PAGES = "a614378c92c4606d770cbb75f32e9d224fdf11b6633b3278c497212dcafdab52"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(path, expected):
    raw = path.read_bytes()
    if sha(raw) != expected:
        raise ValueError("Frozen input mismatch")
    return raw


def normalize(text):
    return " ".join(
        unicodedata.normalize(
            "NFKC", re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", text)
        ).split()
    )


def match(pages, refs, spans):
    good = {p for p, r in refs.items() if p in pages and sha(pages[p].encode()) == r}
    span_ok = sum(
        0 <= x["start_char"] < x["end_char"] <= len(pages[x["physical_page"]])
        and sha(pages[x["physical_page"]][x["start_char"] : x["end_char"]].encode())
        == x["excerpt_sha256"]
        for x in spans
    )
    return {
        "pages_total": len(refs),
        "pages_exact": len(good),
        "pages_mismatch": sorted(set(refs) - good),
        "spans_total": len(spans),
        "spans_exact": span_ok,
        "referenced_pages_total": len({x["physical_page"] for x in spans}),
        "referenced_pages_exact": len({x["physical_page"] for x in spans} & good),
    }


def version(name):
    try:
        return md.version(name)
    except md.PackageNotFoundError:
        return None


EXPECTED_DEPENDENCIES = {
    "pypdf": "6.21.4",
    "fonttools": None,
    "cryptography": "51.0.1",
    "pillow": None,
    "charset-normalizer": None,
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate manifest key")
        result[key] = value
    return result


def load_manifest(raw):
    return json.loads(raw, object_pairs_hook=unique_pairs)


def digest_shape(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


def metadata(bank, page_rows):
    require(
        type(bank) is dict and type(bank.get("bank")) is list, "invalid bank schema"
    )
    require(type(page_rows) is list, "invalid page schema")
    require(
        all(type(row) is dict and "edition" in row for row in bank["bank"]),
        "invalid bank row",
    )
    require(
        all(type(row) is dict and "edition" in row for row in page_rows),
        "invalid page row",
    )
    refs = {}
    lengths = {}
    for row in page_rows:
        if row["edition"] != EDITION:
            continue
        p = row.get("physical_pdf_page")
        n = row.get("normalized_chars")
        h = row.get("normalized_page_sha256")
        require(row.get("paper") == "gmraccf", "unknown edition key")
        require(
            type(p) is int and 1 <= p <= 15 and p not in refs,
            "invalid or duplicate physical page",
        )
        require(type(n) is int and n >= 0 and digest_shape(h), "invalid page metadata")
        refs[p] = h
        lengths[p] = n
    require(set(refs) == set(range(1, 16)), "incomplete physical reference pages")
    spans = [row for row in bank["bank"] if row["edition"] == EDITION]
    require(len(spans) == 69, "wrong approved span count")
    seen = set()
    for row in spans:
        p, lo, hi = (row.get(k) for k in ("physical_page", "start_char", "end_char"))
        require(
            type(p) is int and p in refs and type(lo) is int and type(hi) is int,
            "noninteger coordinate",
        )
        require(
            0 <= lo < hi <= lengths[p] and (p, lo, hi) not in seen,
            "invalid or duplicate span",
        )
        require(
            row.get("normalized_page_sha256") == refs[p]
            and digest_shape(row.get("excerpt_sha256")),
            "approved span provenance mismatch",
        )
        require(
            type(row.get("unicode_chars")) is int and row["unicode_chars"] == hi - lo,
            "invalid approved span length",
        )
        seen.add((p, lo, hi))
    require(len({p for p, _, _ in seen}) == 12, "wrong approved-page count")
    return refs, lengths, spans


def exact_result(result, lengths, pages):
    return (
        result["pages_exact"] == result["pages_total"] == 15
        and result["spans_exact"] == result["spans_total"] == 69
        and result["referenced_pages_exact"] == result["referenced_pages_total"] == 12
        and all(len(pages[p]) == lengths[p] for p in lengths)
    )


def run(require_exact=False):
    import pypdf

    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    require(pypdf.__version__ == "6.21.4", "pypdf version mismatch")
    dependencies = {name: version(name) for name in EXPECTED_DEPENDENCIES}
    if require_exact:
        require(sys.version.split()[0] == "3.12.16", "Python version mismatch")
        require(
            dependencies == EXPECTED_DEPENDENCIES,
            "historical optional dependency profile mismatch",
        )
    pdf_path = ROOT.parent / "p1-approved/gmraccf.pdf"
    raw = pin(pdf_path, EDITION)
    bank = load_manifest(
        pin(ROOT / "evaluation/mcp_external_source_pairs/bank-verified.json", BANK)
    )
    page_rows = load_manifest(
        pin(
            ROOT
            / "evaluation/mcp_boundary_comparison/scoring/canonical-pages-six.json",
            PAGES,
        )
    )
    refs, lengths, spans = metadata(bank, page_rows)
    # Parse the verified bytes, not a second open of a mutable path.
    pdf = pypdf.PdfReader(BytesIO(raw))
    require(len(pdf.pages) == 15, "wrong physical page count")
    pages = {i: normalize(p.extract_text()) for i, p in enumerate(pdf.pages, 1)}
    result = match(pages, refs, spans)
    exact = exact_result(result, lengths, pages)
    result.update(
        mode="strict" if require_exact else "diagnostic_only",
        exact_extraction=exact,
        historical_dependency_profile=(dependencies == EXPECTED_DEPENDENCIES),
        seed=os.environ.get("PYTHONHASHSEED"),
        python=sys.version.split()[0],
        interpreter="isolated-venv" if sys.prefix != sys.base_prefix else "system",
        dependencies=dependencies,
        edition_sha256=EDITION,
        bank_sha256=BANK,
        page_sidecar_sha256=PAGES,
        page_digest=sha(
            json.dumps(
                {i: sha(p.encode()) for i, p in pages.items()}, sort_keys=True
            ).encode()
        ),
    )
    if require_exact:
        require(exact, "frozen extraction mismatch")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--require-exact",
        action="store_true",
        help="Fail closed; no diagnostic output on mismatch.",
    )
    args = parser.parse_args()
    try:
        result = run(args.require_exact)
    except Exception as exc:  # noqa: BLE001 - avoid exposing parser details
        # Error types only: PDF parser failures may embed source/path text.
        print(
            json.dumps(
                {
                    "status": "failed",
                    "mode": "strict" if args.require_exact else "diagnostic_only",
                    "error_type": type(exc).__name__,
                }
            ),
            file=sys.stderr,
        )
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
