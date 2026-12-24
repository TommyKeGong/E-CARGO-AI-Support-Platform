"""V1 exact interval geometry; metadata only, no question/ranking access."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PROTOCOL_SHA = "428026a3767328871602ad48e01883d16ce36107ec912d6dc32a781a628ffc77"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(
        obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode()


def protocol():
    raw = (HERE / "protocol.json").read_bytes()
    assert sha(raw) == PROTOCOL_SHA
    return json.loads(raw)


def normalize(text):
    return " ".join(
        unicodedata.normalize(
            "NFKC", re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", text)
        ).split()
    )


def read_sources():
    """Read only exact independently pinned files and metadata. No query or qrel path."""
    import pypdf

    assert pypdf.__version__ == "6.21.4"
    result = {}
    for key, pin in protocol()["source_pins"].items():
        pdf = (ROOT / pin["pdf"]).resolve(strict=True)
        assert sha(pdf.read_bytes()) == pin["pdf_sha256"]
        read = pypdf.PdfReader(pdf)
        assert len(read.pages) == pin["physical_pages"]
        metadata = (ROOT / pin["a0_metadata"]).read_bytes()
        assert sha(metadata) == pin["a0_metadata_sha256"]
        rows = [
            r
            for line in metadata.splitlines()
            if (r := json.loads(line))["paper"] == key
        ]
        assert len(rows) == pin["a0_count"]
        page_text = {
            i: normalize(page.extract_text()) for i, page in enumerate(read.pages, 1)
        }
        base = rows[0]
        a0 = []
        for row in rows:
            page, low, high = row["page"], row["start_char"], row["end_char"]
            assert row["source_key"] == key and row["edition"] == pin["pdf_sha256"]
            assert (
                row["doi"].casefold() == pin["doi"].casefold()
                and row["license_url"] == LICENSE_URL
            )
            assert (
                row["title"] == base["title"] and row["publisher"] == base["publisher"]
            )
            assert row["pdf_page"] == page and row["locator"] == f"p{page}:{low}-{high}"
            assert (
                0 <= low < high <= len(page_text[page])
                and sha(page_text[page][low:high].encode()) == row["sha256"]
            )
            a0.append(
                {
                    "source": key,
                    "doi": pin["doi"],
                    "edition_sha256": pin["pdf_sha256"],
                    "physical_page": page,
                    "start": low,
                    "end": high,
                    "unicode_chars": high - low,
                    "utf8_bytes": len(page_text[page][low:high].encode()),
                    "text_sha256": row["sha256"],
                    "release_authority": False,
                    "production_id": False,
                    "original_metadata_id": row["id"],
                    "license_url": LICENSE_URL,
                }
            )
        assert sum(x["unicode_chars"] for x in a0) == pin["a0_characters"]
        assert max(x["unicode_chars"] for x in a0) == pin["a0_max"]
        result[key] = {
            "pdf": pdf,
            "pages": page_text,
            "a0": a0,
            "source_metadata": {
                "source": key,
                "doi": pin["doi"],
                "title": base["title"],
                "edition_sha256": pin["pdf_sha256"],
                "license_url": LICENSE_URL,
                "publisher": base["publisher"],
                "attribution": base["attribution"],
                "physical_pages": pin["physical_pages"],
            },
        }
    return result


def span_key(row):
    return row["source"], row["physical_page"], row["start"], row["end"]


def union(rows):
    """Reject overlaps, then combine only exactly adjacent intervals."""
    unions = defaultdict(list)
    for row in sorted(rows, key=span_key):
        page = (row["source"], row["physical_page"])
        low, high = row["start"], row["end"]
        assert 0 <= low < high and row["unicode_chars"] == high - low
        used = unions[page]
        if used and low < used[-1][1]:
            raise ValueError("Duplicate or overlapping coordinates")
        if used and low == used[-1][1]:
            used[-1] = (used[-1][0], high)
        else:
            used.append((low, high))
    return dict(unions)


def merge_a1(a0, pages, cap=692):
    """Greedy merge whole adjacent spans only; never introduce text from gaps."""
    expected = union(a0)
    result = []
    pending = []

    def emit(components):
        first, last = components[0], components[-1]
        lo, hi = first["start"], last["end"]
        text = pages[first["physical_page"]][lo:hi]
        assert len(text) == hi - lo and len(text) <= cap
        for c in components:
            assert (
                sha(pages[c["physical_page"]][c["start"] : c["end"]].encode())
                == c["text_sha256"]
            )
        row = {
            k: first[k]
            for k in ("source", "doi", "edition_sha256", "physical_page", "license_url")
        }
        row.update(
            start=lo,
            end=hi,
            unicode_chars=hi - lo,
            utf8_bytes=len(text.encode()),
            text_sha256=sha(text.encode()),
            components=[
                {
                    **{
                        k: c[k]
                        for k in (
                            "original_metadata_id",
                            "physical_page",
                            "start",
                            "end",
                            "text_sha256",
                        )
                    },
                    "unicode_chars": c["end"] - c["start"],
                    "utf8_bytes": len(
                        pages[c["physical_page"]][c["start"] : c["end"]].encode()
                    ),
                }
                for c in components
            ],
            production_id=False,
            release_authority=False,
        )
        row["geometry_id"] = "v1-a1-" + sha(canonical(row))
        result.append(row)

    for row in sorted(a0, key=span_key):
        if row["unicode_chars"] > cap:
            raise ValueError("A0 exceeds common bound")
        if pending and (
            pending[-1]["physical_page"] != row["physical_page"]
            or pending[-1]["source"] != row["source"]
            or pending[-1]["end"] != row["start"]
            or row["end"] - pending[0]["start"] > cap
        ):
            emit(pending)
            pending = []
        pending.append(row)
    if pending:
        emit(pending)
    assert union(result) == expected
    assert sum(x["unicode_chars"] for x in result) == sum(
        x["unicode_chars"] for x in a0
    )
    assert [c["original_metadata_id"] for row in result for c in row["components"]] == [
        row["original_metadata_id"] for row in sorted(a0, key=span_key)
    ]
    # Check hashes over each exact authorized continuous run (not gap-concatenated text).
    for (_, page), ranges in expected.items():
        for lo, hi in ranges:
            original_parts = [
                pages[page][r["start"] : r["end"]]
                for r in sorted(a0, key=span_key)
                if r["physical_page"] == page and lo <= r["start"] < r["end"] <= hi
            ]
            new_parts = [
                pages[page][r["start"] : r["end"]]
                for r in result
                if r["physical_page"] == page and lo <= r["start"] < r["end"] <= hi
            ]
            assert "".join(original_parts) == "".join(new_parts) == pages[page][lo:hi]
    return result


def page_counts(rows):
    chars = Counter()
    for r in rows:
        chars[r["physical_page"]] += r["unicode_chars"]
    return dict(sorted(chars.items()))


def page_audit(a0, a1, pages):
    before = union(a0)
    after = union(a1)
    assert before == after
    return [
        {
            "physical_page": page,
            "normalized_page_sha256": sha(pages[page].encode()),
            "authorized_runs": [
                {
                    "start": lo,
                    "end": hi,
                    "text_sha256": sha(pages[page][lo:hi].encode()),
                }
                for lo, hi in ranges
            ],
            "authorized_characters": sum(hi - lo for lo, hi in ranges),
        }
        for (_, page), ranges in sorted(before.items())
    ]
