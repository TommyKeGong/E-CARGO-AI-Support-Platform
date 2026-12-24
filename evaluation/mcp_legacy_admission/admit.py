"""Offline legacy metadata triage: no DB, body, network, release or authorization."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import time
from pathlib import Path

FORMAT = "legacy-rag-admission-input-v1"
MAX_BYTES = 1_048_576
HASH = re.compile(r"[0-9a-f]{64}")
DOCKEY = re.compile(r"DOC-[0-9a-f]{20}")
CHUNKKEY = re.compile(r"DOC-[0-9a-f]{20}-C[0-9]{4,8}-[0-9a-f]{16}")
RIGHTS = {
    "unknown",
    "restricted",
    "no_transfer",
    "local_only",
    "open_access",
    "cc_by",
    "cc0",
    "approved_excerpt_only",
}
PROFILE = "pypdf-6.21.4-nfkc-lower-hyphen-space-v1"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(ok):
    if not ok:
        raise ValueError("Invalid metadata")


def exact(x, keys):
    require(isinstance(x, dict) and set(x) == set(keys.split()))


def hashval(v, optional=False):
    require(
        (optional and v is None)
        or (isinstance(v, str) and HASH.fullmatch(v) and v != "0" * 64)
    )


def integer(v, lo, hi):
    require(type(v) is int and lo <= v <= hi)


def no_duplicates(items):
    result = {}
    for k, v in items:
        require(k not in result)
        result[k] = v
    return result


def read_private(path):
    require(path.is_absolute() and not path.is_symlink())
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as f:
        before = os.fstat(f.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_size <= MAX_BYTES)
        require(
            os.name == "posix"
            and before.st_uid == os.getuid()
            and before.st_mode & 0o077 == 0
        )
        raw = f.read(MAX_BYTES + 1)
        after = os.fstat(f.fileno())
        current = path.stat(follow_symlinks=False)
        stamp = lambda x: (
            x.st_dev,
            x.st_ino,
            x.st_size,
            x.st_ctime_ns,
            x.st_mtime_ns,
            x.st_mode,
            x.st_uid,
        )
        require(
            len(raw) == before.st_size
            and stamp(before) == stamp(after) == stamp(current)
        )

    def reject(_):
        raise ValueError("Invalid JSON constant")

    obj = json.loads(raw, object_pairs_hook=no_duplicates, parse_constant=reject)
    return raw, obj


def classify(obj, now):
    exact(obj, "format candidate_scope_sha256 papers paper_chunks observations")
    require(obj["format"] == FORMAT)
    scope = obj["candidate_scope_sha256"]
    hashval(scope)
    documents = {}
    doc_hashes = set()
    chunks = {}
    ordinals = set()
    for name, bound in (
        ("papers", 128),
        ("paper_chunks", 1024),
        ("observations", 1024),
    ):
        require(isinstance(obj[name], list) and len(obj[name]) <= bound)
    for d in obj["papers"]:
        exact(d, "document_id content_hash rights_status page_count")
        key = d["document_id"]
        require(isinstance(key, str) and DOCKEY.fullmatch(key) and key not in documents)
        hashval(d["content_hash"], optional=True)
        if d["content_hash"] is not None:
            require(d["content_hash"] not in doc_hashes)
            doc_hashes.add(d["content_hash"])
        require(isinstance(d["rights_status"], str) and d["rights_status"] in RIGHTS)
        integer(d["page_count"], 1, 100000)
        documents[key] = d
    for c in obj["paper_chunks"]:
        exact(c, "chunk_id document_id chunk_index pdf_page_index pdf_page_number")
        key = c["chunk_id"]
        require(isinstance(key, str) and CHUNKKEY.fullmatch(key))
        require(
            isinstance(c["document_id"], str)
            and c["document_id"] in documents
            and key not in chunks
        )
        d = documents[c["document_id"]]
        integer(c["chunk_index"], 0, 10_000_000)
        require(key.startswith(f"{c['document_id']}-C{c['chunk_index']:04d}-"))
        integer(c["pdf_page_index"], 0, d["page_count"] - 1)
        integer(c["pdf_page_number"], 1, d["page_count"])
        require(c["pdf_page_number"] == c["pdf_page_index"] + 1)
        ordinal = (c["document_id"], c["chunk_index"])
        require(ordinal not in ordinals)
        ordinals.add(ordinal)
        chunks[key] = c
    observations = {}
    ranges = {}
    for o in obj["observations"]:
        exact(
            o,
            "chunk_id artifact_sha256 physical_page start end normalized_page_sha256 excerpt_sha256 profile edition_review_sha256 attribution_review_sha256 rights_review_sha256 scope_review_sha256 reviewed_scope_sha256 review_status reviewed_at expires_at rights_finding",
        )
        key = o["chunk_id"]
        require(isinstance(key, str) and key in chunks and key not in observations)
        for field in (
            "artifact_sha256",
            "normalized_page_sha256",
            "excerpt_sha256",
            "edition_review_sha256",
            "attribution_review_sha256",
            "rights_review_sha256",
            "scope_review_sha256",
            "reviewed_scope_sha256",
        ):
            hashval(o[field], optional=True)
        require(o["profile"] in (None, PROFILE))
        require(
            o["review_status"] in ("pending", "independent_local_verified", "withdrawn")
        )
        require(
            o["rights_finding"] in ("unknown", "no_transfer", "local_review_allowed")
        )
        integer(o["reviewed_at"], 0, 2**63 - 1)
        integer(o["expires_at"], 0, 2**63 - 1)
        require(o["reviewed_at"] < o["expires_at"])
        integer(o["physical_page"], 1, 100000)
        integer(o["start"], 0, 2_000_000)
        integer(o["end"], o["start"] + 1, min(o["start"] + 3600, 2_000_000))
        # Reject overlapping claims in the same legacy document/observed edition/page,
        # including held ones: no ambiguous mapping or double-counted candidate.
        rkey = (chunks[key]["document_id"], o["artifact_sha256"], o["physical_page"])
        prior = ranges.setdefault(rkey, [])
        require(all(o["end"] <= a or o["start"] >= b for a, b in prior))
        prior.append((o["start"], o["end"]))
        observations[key] = o
    rows = []
    for key, c in sorted(chunks.items()):
        d = documents[c["document_id"]]
        o = observations.get(key)
        gaps = []
        if d["content_hash"] is None:
            gaps.append("legacy_artifact_hash_missing")
        elif d["document_id"] != f"DOC-{d['content_hash'][:20]}":
            gaps.append("legacy_document_id_hash_mismatch")
        if d["rights_status"] in {"unknown", "restricted", "no_transfer", "local_only"}:
            gaps.append("legacy_rights_unknown_or_restrictive")
        if o is None:
            gaps.extend(
                (
                    "independent_exact_range_missing",
                    "publication_version_review_missing",
                    "attribution_review_missing",
                    "rights_review_missing",
                    "candidate_scope_review_missing",
                )
            )
        else:
            if (
                o["artifact_sha256"] is None
                or o["artifact_sha256"] != d["content_hash"]
            ):
                gaps.append("edition_hash_missing_or_changed")
            if o["physical_page"] != c["pdf_page_number"]:
                gaps.append("physical_page_changed")
            if (
                not o["normalized_page_sha256"]
                or not o["excerpt_sha256"]
                or o["profile"] != PROFILE
            ):
                gaps.append("normalized_range_provenance_missing")
            for key_field, code in (
                ("edition_review_sha256", "publication_version_review_missing"),
                ("attribution_review_sha256", "attribution_review_missing"),
                ("rights_review_sha256", "rights_review_missing"),
                ("scope_review_sha256", "candidate_scope_review_missing"),
            ):
                if not o[key_field]:
                    gaps.append(code)
            if o["reviewed_scope_sha256"] != scope:
                gaps.append("candidate_scope_changed_or_narrowed")
            if o["review_status"] != "independent_local_verified":
                gaps.append("independent_review_pending_or_withdrawn")
            if not o["reviewed_at"] <= now < o["expires_at"]:
                gaps.append("review_stale_or_future")
            if o["rights_finding"] != "local_review_allowed":
                gaps.append("local_review_rights_unknown_or_denied")
        row = {
            "legacy_row_ref_sha256": sha((c["document_id"] + ":" + key).encode()),
            "status": "hold" if gaps else "candidate_for_L3_manual_review",
            "gaps": sorted(gaps),
            "external_transfer_authorized": False,
            "recipient_authorized": False,
        }
        if not gaps:
            row["candidate_identity_sha256"] = sha(
                json.dumps(
                    {"paper": d, "chunk": c, "observation": o, "scope": scope},
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode()
            )
            row["candidate_geometry"] = {
                k: o[k]
                for k in (
                    "artifact_sha256",
                    "physical_page",
                    "start",
                    "end",
                    "normalized_page_sha256",
                    "excerpt_sha256",
                    "profile",
                )
            }
        rows.append(row)
    return {
        "format": "legacy-rag-admission-report-v1",
        "candidate_scope_sha256": scope,
        "rows": rows,
        "paper_count": len(documents),
        "chunk_count": len(chunks),
        "candidate_count": sum(r["status"] != "hold" for r in rows),
        "hold_count": sum(r["status"] == "hold" for r in rows),
        "external_transfer_authorized": False,
        "recipient_authorized": False,
        "grant_created": False,
        "catalog_created": False,
        "observation_assertions_not_independently_verified_by_cli": True,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", type=Path, required=True)
    args = p.parse_args()
    try:
        raw, obj = read_private(args.manifest)
        result = classify(obj, int(time.time()))
        result["input_sha256"] = sha(raw)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (OSError, ValueError, TypeError, KeyError, UnicodeError, RecursionError):
        print(
            '{"status":"invalid-metadata","grant_created":false,"catalog_created":false,"external_transfer_authorized":false}'
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
