"""Local metadata-only candidate review queue; never a release/authorization catalog."""

from __future__ import annotations

import argparse
import io
import json
import logging
import os
import re
import stat
import tempfile
import unicodedata
import warnings
from pathlib import Path

from .approval_catalog import CC0, CC_BY, LEGACY_DOIS, NORMALIZER, SYNTH_NORMALIZER, strict_https
from .operator_input import canonical, exact_dict, hexhash, local_file, read_object, sha, token

REQUEST_FORMAT = "ecargo-candidate-review-request-v1"
QUEUE_FORMAT = "ecargo-candidate-review-queue-v1"
PURPOSE = "unapproved-local-candidate-excerpt-review"
SOURCE_KEYS = (
    "source_ref source_type artifact expected_artifact_sha publication_version "
    "page_count doi title authors year publisher_url source_url declared_license_url "
    "license_evidence_url normalization candidate_recipients excerpts"
)
SPAN_KEYS = "candidate_ref physical_page start end expected_text_sha candidate_recipients"
MAX_SOURCES = 20
MAX_SPANS = 2000
MAX_ARTIFACT = 8_000_000
MAX_PAGE_CHARS = 2_000_000


def _safe_dir(path: Path, *, private=False) -> Path:
    if os.name != "posix" or not path.is_absolute() or path != path.resolve(strict=True):
        raise ValueError("Use an explicit real POSIX directory")
    info = path.stat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & (0o077 if private else 0o022)
    ):
        raise ValueError("Unsafe directory ownership or mode")
    return path


def _nullable_text(value, limit, name, holds):
    if value is None or value == "":
        holds.append("missing-" + name)
        return None
    if (
        not isinstance(value, str)
        or len(value) > limit
        or not value.strip()
        or any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF for c in value)
    ):
        raise ValueError("Invalid declared metadata")
    return value


def _nullable_hash(value, name, holds):
    if value is None:
        holds.append("missing-" + name)
        return None
    return hexhash(value)


def _nullable_url(value, name, holds):
    if value is None or value == "":
        holds.append("missing-" + name)
        return None
    if not isinstance(value, str) or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("Invalid declared URL")
    return strict_https(value)


def _recipients(values, allowed=None):
    if not isinstance(values, list) or not 1 <= len(values) <= 100:
        raise ValueError("Explicit candidate recipient scope required")
    result = [token(x, r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}") for x in values]
    if len(result) != len(set(result)) or (allowed is not None and not set(result) <= set(allowed)):
        raise ValueError("Duplicate or out-of-request candidate recipient")
    return sorted(result)


def _span(raw, scope):
    exact_dict(raw, SPAN_KEYS)
    page, start, end = raw["physical_page"], raw["start"], raw["end"]
    if (
        any(type(n) is not int for n in (page, start, end))
        or not 1 <= page <= 1000
        or not 0 <= start < end <= MAX_PAGE_CHARS
        or end - start > 3600
    ):
        raise ValueError("Invalid physical page or half-open normalized character range")
    return {
        "candidate_ref": token(raw["candidate_ref"]),
        "physical_page": page,
        "start": start,
        "end": end,
        "expected_text_sha": hexhash(raw["expected_text_sha"])
        if raw["expected_text_sha"] is not None
        else None,
        "candidate_recipients": _recipients(raw["candidate_recipients"], scope),
    }


def _source(raw, allowed):
    exact_dict(raw, SOURCE_KEYS)
    holds = []
    source_type = raw["source_type"]
    if source_type not in {"pdf", "synthetic-text"}:
        raise ValueError("Only explicit PDF or synthetic UTF-8 source is supported")
    suffix = "pdf" if source_type == "pdf" else "txt"
    artifact = token(raw["artifact"], r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,100}\." + suffix)
    profile = NORMALIZER if source_type == "pdf" else SYNTH_NORMALIZER
    normalization = _nullable_text(raw["normalization"], 100, "normalization", holds)
    if normalization != profile:
        holds.append("unsupported-extraction-profile")
    expected = _nullable_hash(raw["expected_artifact_sha"], "expected-artifact-sha", holds)
    pub_version = _nullable_text(raw["publication_version"], 240, "publication-version", holds)
    title = _nullable_text(raw["title"], 240, "title", holds)
    authors = _nullable_text(raw["authors"], 200, "authors", holds)
    doi = raw["doi"]
    if source_type == "pdf":
        if doi is None or doi == "":
            holds.append("missing-doi")
            doi = None
        elif (
            not isinstance(doi, str)
            or len(doi) > 256
            or not re.fullmatch(r"10\.[0-9]{4,9}/[a-z0-9._;()/:+-]+", doi)
        ):
            raise ValueError("Invalid declared canonical DOI")
        elif doi in LEGACY_DOIS:
            holds.append("legacy-doi-requires-separate-review")
    elif doi is not None:
        raise ValueError("Synthetic source cannot claim a DOI")
    year = raw["year"]
    if year is None:
        holds.append("missing-publication-year")
    elif type(year) is not int or not 1500 <= year <= 2100:
        raise ValueError("Invalid publication year")
    expected_pages = raw["page_count"]
    if expected_pages is None:
        holds.append("missing-expected-page-count")
    elif type(expected_pages) is not int or not 1 <= expected_pages <= 1000:
        raise ValueError("Invalid expected page count")
    publisher = _nullable_url(raw["publisher_url"], "publisher-url", holds)
    source_url = _nullable_url(raw["source_url"], "source-url", holds)
    license_url = _nullable_url(raw["declared_license_url"], "declared-license-url", holds)
    license_evidence = _nullable_url(raw["license_evidence_url"], "license-evidence-url", holds)
    if license_url is not None and license_url != (CC_BY if source_type == "pdf" else CC0):
        holds.append("unsupported-declared-license")
    scope = _recipients(raw["candidate_recipients"], allowed)
    excerpts = raw["excerpts"]
    if not isinstance(excerpts, list) or not 1 <= len(excerpts) <= 300:
        raise ValueError("Candidate excerpt capacity")
    spans = [_span(x, scope) for x in excerpts]
    refs = set()
    ranges = {}
    for x in spans:
        if x["candidate_ref"] in refs:
            raise ValueError("Duplicate candidate reference")
        refs.add(x["candidate_ref"])
        occupied = ranges.setdefault(x["physical_page"], [])
        if any(x["start"] < hi and lo < x["end"] for lo, hi in occupied):
            raise ValueError("Duplicate or overlapping candidate ranges")
        occupied.append((x["start"], x["end"]))
    return {
        "source_ref": token(raw["source_ref"]),
        "source_type": source_type,
        "artifact": artifact,
        "expected_artifact_sha": expected,
        "publication_version": pub_version,
        "expected_page_count": expected_pages,
        "doi": doi,
        "title": title,
        "authors": authors,
        "year": year,
        "publisher_url": publisher,
        "source_url": source_url,
        "declared_license_url": license_url,
        "license_evidence_url": license_evidence,
        "normalization": normalization,
        "candidate_recipients": scope,
        "metadata_verification": "operator-declared; not independently verified by this tool",
        "holds": sorted(set(holds)),
    }, sorted(spans, key=lambda x: (x["physical_page"], x["start"], x["end"], x["candidate_ref"]))


def normalized_pdf_page(page) -> str:
    # Same extraction profile as L1. Offset unit is Unicode codepoints after normalization.
    return " ".join(
        unicodedata.normalize(
            "NFKC", re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", page.extract_text())
        ).split()
    )


def _artifact(source, directory):
    """Read only an explicitly named local regular file. Never infer publisher rights."""
    holds = list(source["holds"])
    observed = None
    page_count = None
    page_reader = None
    # Unknown extraction profile is never silently replaced.
    try:
        body = local_file(directory / source["artifact"], MAX_ARTIFACT)
        observed = sha(body)
    except (OSError, ValueError):
        holds.append("artifact-unavailable")
        return observed, page_count, page_reader, holds
    if source["expected_artifact_sha"] is None:
        # Give the operator the actual artifact hash for a new explicit version pin.
        return observed, page_count, page_reader, holds
    if observed != source["expected_artifact_sha"]:
        holds.append("artifact-hash-mismatch")
        return observed, page_count, page_reader, holds
    if "unsupported-extraction-profile" in holds:
        return observed, page_count, page_reader, holds
    try:
        if source["source_type"] == "pdf":
            import pypdf

            if pypdf.__version__ != "6.21.4":
                holds.append("extraction-runtime-version-mismatch")
                return observed, page_count, page_reader, holds
            doc = pypdf.PdfReader(io.BytesIO(body))
            if doc.is_encrypted:
                holds.append("artifact-encrypted")
                return observed, page_count, page_reader, holds
            page_count = len(doc.pages)
            if page_count > 1000 or not page_count:
                holds.append("artifact-page-count-out-of-range")
                return observed, page_count, page_reader, holds

            def page_reader(page):
                return normalized_pdf_page(doc.pages[page - 1])
        else:
            text = body.decode("utf-8", errors="strict")
            page_count = 1

            def page_reader(_page):
                return text
    except Exception:
        # PDF parsing exception details can contain source content/path. Keep a fixed hold.
        holds.append("artifact-extraction-unavailable")
        return observed, page_count, None, holds
    if source["expected_page_count"] is None or page_count != source["expected_page_count"]:
        holds.append("artifact-page-count-unpinned-or-mismatch")
        page_reader = None
    return observed, page_count, page_reader, holds


def create_queue(request, source_dir: Path):
    exact_dict(request, "format purpose candidate_recipients sources")
    if request["format"] != REQUEST_FORMAT or request["purpose"] != PURPOSE:
        raise ValueError("Not an unapproved candidate request")
    allowed = _recipients(request["candidate_recipients"])
    sources = request["sources"]
    if not isinstance(sources, list) or not 1 <= len(sources) <= MAX_SOURCES:
        raise ValueError("Candidate source capacity")
    directory = _safe_dir(source_dir)
    parsed = [_source(s, allowed) for s in sources]
    refs, files, dois = set(), set(), set()
    if sum(len(spans) for _, spans in parsed) > MAX_SPANS:
        raise ValueError("Total candidate capacity")
    for source, _ in parsed:
        if (
            source["source_ref"] in refs
            or source["artifact"] in files
            or (source["doi"] is not None and source["doi"] in dois)
        ):
            raise ValueError("Duplicate source reference, artifact or DOI")
        refs.add(source["source_ref"])
        files.add(source["artifact"])
        if source["doi"] is not None:
            dois.add(source["doi"])
    output = []
    seen_artifact_sha = set()
    for source, spans in sorted(parsed, key=lambda x: x[0]["source_ref"]):
        observed, page_count, page_reader, source_holds = _artifact(source, directory)
        if observed is not None:
            if observed in seen_artifact_sha:
                raise ValueError("Duplicate exact artifact bytes under different names")
            seen_artifact_sha.add(observed)
        source_meta = {
            **source,
            "observed_artifact_sha": observed,
            "observed_page_count": page_count,
            "holds": sorted(set(source_holds)),
        }
        source_id = "draft-source-v1_" + sha(canonical(source_meta))
        # Spans are sorted by page; retain at most one normalized page at a time.
        cached_page_number = None
        cached_page = None
        candidates = []
        for span in spans:
            holds = list(source_holds)
            ph = span["physical_page"]
            observed_hash = None
            normalized_length = None
            if page_reader is not None:
                if not 1 <= ph <= page_count:
                    holds.append("physical-page-out-of-range")
                else:
                    if ph != cached_page_number:
                        cached_page_number = ph
                        cached_page = None
                        try:
                            page = page_reader(ph)
                            # Huge or empty normalized pages are unavailable; do not emit text.
                            if len(page) <= MAX_PAGE_CHARS and page.strip():
                                cached_page = page
                        except Exception:
                            cached_page = None
                    page = cached_page
                    if page is None:
                        holds.append("page-extraction-unavailable")
                    else:
                        normalized_length = len(page)
                        if span["end"] > normalized_length:
                            holds.append("normalized-range-out-of-bounds")
                        else:
                            text = page[span["start"] : span["end"]]
                            if not text.strip():
                                holds.append("empty-candidate-excerpt")
                            else:
                                observed_hash = sha(text.encode("utf-8"))
                                if (
                                    span["expected_text_sha"] is not None
                                    and observed_hash != span["expected_text_sha"]
                                ):
                                    holds.append("candidate-text-hash-mismatch")
            else:
                holds.append("exact-extraction-not-available")
            item = {
                **span,
                "source_draft_id": source_id,
                "normalized_page_characters": normalized_length,
                "observed_text_sha": observed_hash,
                "holds": sorted(set(holds)),
                "status": "hold" if holds else "pending",
            }
            item["candidate_id"] = "draft-excerpt-v1_" + sha(canonical(item))
            candidates.append(item)
        output.append(
            {
                **source_meta,
                "source_draft_id": source_id,
                "candidates": candidates,
                "status": "hold" if any(c["status"] == "hold" for c in candidates) else "pending",
            }
        )
    queue = {
        "format": QUEUE_FORMAT,
        "purpose": PURPOSE,
        "release_authority": False,
        "notice": "No approval or transfer grant. All candidates require separate human review.",
        "offset_unit": (
            "one-based physical page; zero-based half-open Unicode codepoints in declared "
            "normalized page; SHA256 of UTF-8 excerpt bytes"
        ),
        "candidate_recipients": allowed,
        "sources": output,
    }
    queue["queue_id"] = "draft-queue-v1_" + sha(canonical(queue))
    return queue


def _publish_new(path: Path, data: bytes):
    # No existing file or symlink is modified. A publication error can be
    # uncertain after link; the CLI reports generic unconfirmed status, no rollback.
    _safe_dir(path.parent, private=True)
    if not path.is_absolute() or path.exists() or path.is_symlink():
        raise ValueError("Output must be an explicit new path")
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".pending-draft-", delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            os.link(tmp, path, follow_symlinks=False)
        finally:
            tmp.unlink(missing_ok=True)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    for option in ("request", "source-dir", "output"):
        p.add_argument("--" + option, type=Path, required=True)
    a = p.parse_args(argv)
    previous_disable = logging.root.manager.disable
    try:
        # Suppress parser/font warnings; metadata-only output and generic error status.
        logging.disable(logging.CRITICAL)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if (
                not a.request.is_absolute()
                or not a.source_dir.is_absolute()
                or not a.output.is_absolute()
            ):
                raise ValueError("Explicit absolute local paths required")
            _safe_dir(a.output.parent, private=True)
            if a.output.exists() or a.output.is_symlink():
                raise ValueError("Output exists")
            request, _ = read_object(a.request, 524288)
            queue = create_queue(request, a.source_dir)
            data = canonical(queue) + b"\n"
            _publish_new(a.output, data)
        statuses = [x["status"] for s in queue["sources"] for x in s["candidates"]]
        print(
            json.dumps(
                {
                    "status": "draft-created",
                    "pending": statuses.count("pending"),
                    "hold": statuses.count("hold"),
                    "queue_id": queue["queue_id"],
                    "queue_sha256": sha(data),
                    "release_authority": False,
                },
                sort_keys=True,
            )
        )
        return 0
    except Exception:
        # A final-file link may have succeeded even if staging cleanup failed.
        # No overwrite/rollback; inspect only operator-selected destination.
        print(
            json.dumps(
                {"status": "draft-unavailable-or-unconfirmed", "release_authority": False},
                sort_keys=True,
            )
        )
        return 1
    finally:
        logging.disable(previous_disable)


if __name__ == "__main__":
    raise SystemExit(main())
