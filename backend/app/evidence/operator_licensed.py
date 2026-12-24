"""Pinned candidate-only E2 publisher excerpts; no network or general ingest."""

from __future__ import annotations

import io
import json
import re
import unicodedata
from pathlib import Path

from .operator_input import Excerpt, exact_dict, local_file, principals, sha, token, unique_pairs
from .service import Evidence

METADATA_SHA = "322fef5a108270bb4612baa393a35a458284fe7613eac6ec15bea1b079f214bb"
VERSIONS = {
    "agra": ("758cb987c81a620ca589cf6eb49fc70cd55d0f5c419993b0ba3d630a2a1a8d14", 35),
    "training": ("c35926967506fa6c9d8968c07bb3d0a5e8632fa556cf2a9f0a8878ea0cb99be3", 16),
}
LICENSE = "https://creativecommons.org/licenses/by/4.0/"


class LicensedLoader:
    def __init__(self, metadata: Path, pdf_dir: Path):
        raw = local_file(metadata, 524288)
        if sha(raw) != METADATA_SHA:
            raise ValueError("Unapproved excerpt metadata")
        rows = [
            json.loads(line, object_pairs_hook=unique_pairs) for line in raw.splitlines() if line
        ]
        self.rows = {r["id"]: r for r in rows}
        if len(rows) != 153 or len(self.rows) != 153:
            raise ValueError("Wrong frozen metadata")
        self.pdf_dir = pdf_dir
        self.readers = {}

    def __call__(self, row, allowed):
        exact_dict(row, "kind frozen_id edition excerpt_sha principals rights metadata_sha")
        if (
            row["rights"] != "reviewed-CC-BY-4.0-exact-excerpt-explicit-transfer"
            or row["metadata_sha"] != METADATA_SHA
        ):
            raise ValueError("Unreviewed license scope")
        meta = self.rows.get(token(row["frozen_id"]))
        if (
            meta is None
            or meta["license_url"] != LICENSE
            or row["edition"] != meta["edition"]
            or row["excerpt_sha"] != meta["sha256"]
        ):
            raise ValueError("Unapproved exact excerpt")
        key = meta["paper"]
        version, page_count = VERSIONS[key]
        if version != meta["edition"]:
            raise ValueError("Incorrect edition")
        if key not in self.readers:
            import pypdf

            if pypdf.__version__ != "6.21.4":
                raise ValueError("Wrong extraction version")
            data = local_file(self.pdf_dir / (key + ".pdf"), 8_000_000)
            if sha(data) != version:
                raise ValueError("PDF SHA mismatch")
            reader = pypdf.PdfReader(io.BytesIO(data))
            if len(reader.pages) != page_count:
                raise ValueError("Wrong page count")
            self.readers[key] = reader
        page, lo, hi = meta["page"], meta["start_char"], meta["end_char"]
        whole = " ".join(
            unicodedata.normalize(
                "NFKC",
                re.sub(
                    r"(?<=[a-z])-\s*\n(?=[a-z])",
                    "",
                    self.readers[key].pages[page - 1].extract_text(),
                ),
            ).split()
        )
        if (
            not 1 <= page <= page_count
            or not 0 <= lo < hi <= len(whole)
            or meta["locator"] != f"p{page}:{lo}-{hi}"
        ):
            raise ValueError("Invalid PDF span")
        body = whole[lo:hi]
        if sha(body.encode()) != meta["sha256"]:
            raise ValueError("Excerpt SHA mismatch")
        item = Evidence(
            meta["source_key"],
            version,
            meta["locator"],
            meta["title"],
            body,
            meta["url"],
            page,
            meta["doi"],
            attribution=meta["attribution"],
            license_url=LICENSE,
        )
        return Excerpt(
            item, version, page_count, principals(row["principals"], allowed), "licensed"
        )
