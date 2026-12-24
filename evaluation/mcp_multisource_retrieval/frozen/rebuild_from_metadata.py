"""Rebuild E3 local corpus from metadata-only offsets and the exact licensed publisher PDFs.
Requires pypdf 6.21.4. Does not download files, search, rank, call AI or alter metadata.
Run in a directory containing corpus-metadata.jsonl, all-versions.json and four exact PDFs.
"""

import argparse
import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

import pypdf


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def norm(t):
    return " ".join(
        unicodedata.normalize(
            "NFKC", re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", t)
        ).split()
    )


FROZEN_MANIFEST_SHA256 = (
    "6be9bdf8bdff1a95faf43bce4c9a739bdfd9165429ba5e2d2e1b0dc0acadedea"
)


def verify(root, target, new_target):
    manifest_path = root / "frozen_manifest.json"
    if sha(manifest_path.read_bytes()) != FROZEN_MANIFEST_SHA256:
        raise ValueError("Unexpected frozen E3 manifest revision")
    frozen = json.loads(manifest_path.read_text())
    for filename in (
        "corpus-metadata.jsonl",
        "all-versions.json",
        "versions.json",
        "sources.json",
        "queries.jsonl",
    ):
        if sha((root / filename).read_bytes()) != frozen["hashes"][filename]:
            raise ValueError("Frozen metadata changed: " + filename)
    if target.resolve() == new_target.resolve():
        raise ValueError("Distinct output paths are required")

    if pypdf.__version__ != "6.21.4":
        raise ValueError("Require pypdf 6.21.4")
    meta = [
        json.loads(s)
        for s in (root / "corpus-metadata.jsonl").read_text().splitlines()
        if s
    ]
    versions = json.loads((root / "all-versions.json").read_text())
    pages = {}
    for key in ["agra", "training", "privacy", "maintenance"]:
        path = root / (key + ".pdf")
        v = versions[key]
        if sha(path.read_bytes()) != v["sha256"]:
            raise ValueError("Wrong edition: " + key)
        reader = pypdf.PdfReader(path)
        if len(reader.pages) != v["pages"]:
            raise ValueError("Wrong page count")
        pages[key] = [norm(p.extract_text()) for p in reader.pages]
    ids = set()
    slices = defaultdict(list)
    for row in meta:
        key, page, lo, hi = (
            row["paper"],
            row["page"],
            row["start_char"],
            row["end_char"],
        )
        assert row["id"] not in ids
        ids.add(row["id"])
        assert row["edition"] == versions[key]["sha256"]
        assert 1 <= page <= len(pages[key]) and 0 <= lo < hi <= len(
            pages[key][page - 1]
        )
        assert row["locator"] == f"p{page}:{lo}-{hi}"
        assert row["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
        assert all(hi <= a or lo >= b for a, b in slices[key, page])
        slices[key, page].append((lo, hi))
        body = pages[key][page - 1][lo:hi]
        if sha(body) != row["sha256"]:
            raise ValueError("Wrong evidence hash: " + row["id"])
        row["text"] = body

    def encoded(rows):
        return "".join(
            json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in rows
        ).encode()

    all_bytes = encoded(meta)
    new_bytes = encoded([r for r in meta if r["paper"] in {"privacy", "maintenance"}])
    old_bytes = encoded([r for r in meta if r["paper"] in {"agra", "training"}])
    value = sha(all_bytes)
    if (
        value != frozen["hashes"]["corpus.jsonl"]
        or sha(new_bytes) != frozen["hashes"]["new-corpus.jsonl"]
        or sha(old_bytes) != frozen["distractor_sha256"]
    ):
        raise ValueError("Wrong reconstructed full/new/distractor corpus hash")
    # Validate before changing output; do not persist paper bodies inside Git.
    target.write_bytes(all_bytes)
    new_target.write_bytes(new_bytes)
    print(
        json.dumps(
            {
                "passages": len(meta),
                "sha256": value,
                "new_sha256": sha(new_bytes),
                "distractor_sha256": sha(old_bytes),
                "edition_checks": len(versions),
                "disjoint": True,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--directory", type=Path, default=Path(__file__).resolve().parent)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument(
        "--new-output", type=Path, help="Default: new-corpus.jsonl next to --output"
    )
    a = p.parse_args()
    verify(
        a.directory, a.output, a.new_output or a.output.with_name("new-corpus.jsonl")
    )
