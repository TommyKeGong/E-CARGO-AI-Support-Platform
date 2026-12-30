"""Immutable operator-reviewed local source catalog, not a copyright classifier."""

from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from .operator_input import (
    WIDE_REVIEW_PROFILE,
    WIDE_REVIEW_SOURCE_LIMIT,
    canonical,
    exact_dict,
    hexhash,
    local_file,
    positive,
    principals,
    read_object,
    sha,
    token,
    uid,
)

CC_BY = "https://creativecommons.org/licenses/by/4.0/"
CC0 = "https://creativecommons.org/publicdomain/zero/1.0/"
# Exclude the two fixture identities from this profile rather than alias them.
LEGACY_DOIS = {"10.3390/app162010298", "10.3390/buildings13020482"}
NORMALIZER = "pypdf-6.21.4-nfkc-lower-hyphen-space-v1"
SYNTH_NORMALIZER = "utf8-exact-v1"


def strict_https(value):
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError("Invalid reviewed URL")
    uri = urlsplit(value)
    if (
        uri.scheme != "https"
        or not uri.hostname
        or uri.username
        or uri.password
        or uri.query
        or uri.fragment
        or any(c.isspace() for c in value)
        or uri.port not in (None, 443)
    ):
        raise ValueError("Invalid reviewed URL")
    return value


def statement(value, limit):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > limit
        or any(ord(c) < 32 or ord(c) == 127 for c in value)
    ):
        raise ValueError("Invalid review metadata")
    return value


@dataclass(frozen=True)
class CatalogEntry:
    approval_id: str
    excerpt_id: str
    source_key: str
    title: str
    doi: str | None
    citation_base: str
    attribution: str
    license_url: str
    artifact: str
    artifact_sha: str
    page_count: int
    page: int
    low: int
    high: int
    text_sha: str
    recipients: tuple[str, ...]
    source_type: str
    authority_sha: str


class ApprovalCatalog:
    def __init__(
        self,
        path: Path,
        pdf_dir: Path,
        approved_sha: str,
        deployment: str,
        allowed: frozenset[str],
        *,
        review_profile: str | None = None,
    ):
        raw, actual = read_object(path, 524288)
        if actual != hexhash(approved_sha):
            raise ValueError("Catalog content differs from preapproved digest")
        self.sha = actual
        if review_profile not in (None, WIDE_REVIEW_PROFILE):
            raise ValueError("Unknown explicit review profile")
        fields = "format catalog_id revision deployment reviewed_at reviewer purpose sources"
        if review_profile == WIDE_REVIEW_PROFILE:
            fields += " review_profile"
        exact_dict(raw, fields)
        if review_profile is not None and raw["review_profile"] != review_profile:
            raise ValueError("Reviewed catalog profile differs")
        self.review_profile = review_profile
        self.source_limit = WIDE_REVIEW_SOURCE_LIMIT if review_profile else 20
        if (
            type(raw["format"]) is not int
            or raw["format"] != (2 if review_profile else 1)
            or uid(raw["deployment"]) != deployment
            or raw["purpose"] != "reviewed-excerpt-external-transfer"
        ):
            raise ValueError("Unapproved catalog target/purpose")
        self.id = uid(raw["catalog_id"])
        self.revision = positive(raw["revision"])
        token(raw["reviewer"])
        # Timestamp records human review, does not authenticate a human/authority.
        if not isinstance(raw["reviewed_at"], str) or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", raw["reviewed_at"]
        ):
            raise ValueError("Invalid review timestamp")
        datetime.fromisoformat(raw["reviewed_at"])
        self.directory = Path(pdf_dir).resolve(strict=True)
        if not self.directory.is_dir():
            raise ValueError("Private source folder required")
        self.entries = {}
        self.documents = {}
        sources = raw["sources"]
        if not isinstance(sources, list) or not 1 <= len(sources) <= self.source_limit:
            raise ValueError("Catalog source capacity")
        seen_sources = set()
        seen_approvals = set()
        seen_files = set()
        for source in sources:
            exact_dict(
                source,
                "approval_id source_type source_identity doi title authors year publisher "
                "citation_base license_url rights_basis license_evidence artifact artifact_sha "
                "page_count normalization external_transfer recipients excerpts",
            )
            approval = token(source["approval_id"])
            source_type = source["source_type"]
            if approval in seen_approvals:
                raise ValueError("Duplicate review approval")
            seen_approvals.add(approval)
            if source_type == "cc-by-pdf":
                doi = source["doi"]
                if (
                    not isinstance(doi, str)
                    or not re.fullmatch(r"10\.[0-9]{4,9}/[a-z0-9._;()/:+-]+", doi)
                    or len(doi) > 256
                    or doi in LEGACY_DOIS
                    or source["source_identity"] != doi
                ):
                    raise ValueError("Invalid or legacy DOI identity")
                key = "doi-" + sha(doi.encode())
                if (
                    source["rights_basis"] != "human-reviewed-CC-BY-4.0-authorial-prose"
                    or source["license_url"] != CC_BY
                    or source["normalization"] != NORMALIZER
                ):
                    raise ValueError("Unknown or unreviewed publisher rights")
                strict_https(source["publisher"])
                citation_base = strict_https(source["citation_base"])
                strict_https(source["license_evidence"])
                extension = "pdf"
            elif source_type == "synthetic-text":
                doi = None
                identity = token(source["source_identity"], r"synthetic-[a-z0-9-]{1,80}")
                key = "reviewed-" + identity
                if (
                    source["doi"] is not None
                    or source["rights_basis"] != "operator-authored-synthetic-CC0"
                    or source["license_url"] != CC0
                    or source["normalization"] != SYNTH_NORMALIZER
                    or source["license_evidence"] != "operator-authored-fixture"
                ):
                    raise ValueError("Synthetic rights not explicitly reviewed")
                publisher = "http://127.0.0.1/synthetic/" + key
                citation_base = publisher
                if source["publisher"] != publisher or source["citation_base"] != publisher:
                    raise ValueError("Synthetic source cannot claim publisher")
                extension = "txt"
            else:
                raise ValueError("Unrecognized rights type")
            if key in seen_sources:
                raise ValueError("Duplicate canonical source identity")
            seen_sources.add(key)
            artifact = token(source["artifact"], r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,100}\." + extension)
            if artifact in seen_files:
                raise ValueError("Duplicate artifact filename")
            seen_files.add(artifact)
            artifact_sha = hexhash(source["artifact_sha"])
            if artifact_sha in seen_files:
                raise ValueError("Duplicate source artifact bytes")
            seen_files.add(artifact_sha)
            page_count = positive(source["page_count"])
            if (
                page_count > 1000
                or (source_type == "synthetic-text" and page_count != 1)
                or source["external_transfer"] is not True
            ):
                raise ValueError("Page count or source scope denied")
            title = statement(source["title"], 240)
            authors = statement(source["authors"], 200)
            year = positive(source["year"])
            if year < 1500 or year > 2100:
                raise ValueError("Invalid publication year")
            attribution = f"{authors} ({year}); {title}; " + (
                "CC BY 4.0. Extracted prose; whitespace, line-break hyphens "
                "and Unicode normalization."
                if source_type == "cc-by-pdf"
                else "Operator-authored synthetic fixture, CC0."
            )
            statement(attribution, 512)
            source_subjects = frozenset(principals(source["recipients"], allowed))
            excerpts = source["excerpts"]
            if not isinstance(excerpts, list) or not 1 <= len(excerpts) <= 300:
                raise ValueError("Excerpt review capacity")
            locations = {}
            for excerpt in excerpts:
                exact_dict(
                    excerpt, "excerpt_id page start end text_sha external_transfer recipients scope"
                )
                excerpt_id = token(excerpt["excerpt_id"])
                page, lo, hi = excerpt["page"], excerpt["start"], excerpt["end"]
                if (
                    type(page) is not int
                    or type(lo) is not int
                    or type(hi) is not int
                    or not 1 <= page <= page_count
                    or not 0 <= lo < hi <= 2_000_000
                    or hi - lo > 3600
                    or excerpt["external_transfer"] is not True
                    or excerpt["scope"]
                    != (
                        "reviewed-authorial-prose"
                        if source_type == "cc-by-pdf"
                        else "reviewed-synthetic-prose"
                    )
                ):
                    raise ValueError("Unapproved excerpt scope")
                occupied = locations.setdefault(page, [])
                if any(lo < b and a < hi for a, b in occupied):
                    raise ValueError("Overlapping reviewed spans")
                occupied.append((lo, hi))
                recipients = principals(excerpt["recipients"], source_subjects)
                index = (approval, excerpt_id)
                if index in self.entries:
                    raise ValueError("Duplicate reviewed excerpt")
                # Include only a hash of the review basis in downstream audit.
                authority_sha = sha(
                    canonical(
                        [
                            raw["catalog_id"],
                            raw["revision"],
                            raw["reviewer"],
                            raw["reviewed_at"],
                            source["rights_basis"],
                            source["license_evidence"],
                            source["recipients"],
                            excerpt,
                        ]
                        + ([review_profile, self.source_limit] if review_profile else [])
                    )
                )
                self.entries[index] = CatalogEntry(
                    approval,
                    excerpt_id,
                    key,
                    title,
                    doi,
                    citation_base,
                    attribution,
                    source["license_url"],
                    artifact,
                    artifact_sha,
                    page_count,
                    page,
                    lo,
                    hi,
                    hexhash(excerpt["text_sha"]),
                    recipients,
                    source_type,
                    authority_sha,
                )
        if len(self.entries) > 2000:
            raise ValueError("Total catalog excerpt capacity")

    def get(self, approval_id, excerpt_id):
        item = self.entries.get((token(approval_id), token(excerpt_id)))
        if item is None:
            raise ValueError("Excerpt is not operator-approved")
        return item

    def text(self, item: CatalogEntry):
        if item.artifact not in self.documents:
            path = self.directory / item.artifact
            # Local filename restricted above, final symlink rejected by local_file.
            data = local_file(path, 8_000_000)
            if sha(data) != item.artifact_sha:
                raise ValueError("Wrong exact artifact")
            if item.source_type == "cc-by-pdf":
                import pypdf

                if pypdf.__version__ != "6.21.4":
                    raise ValueError("Wrong extraction profile")
                source = pypdf.PdfReader(io.BytesIO(data))
                if len(source.pages) != item.page_count:
                    raise ValueError("Wrong artifact page count")
            else:
                source = data.decode("utf-8", errors="strict")
            self.documents[item.artifact] = source
        source = self.documents[item.artifact]
        if item.source_type == "cc-by-pdf":
            page = " ".join(
                unicodedata.normalize(
                    "NFKC",
                    re.sub(
                        r"(?<=[a-z])-\s*\n(?=[a-z])", "", source.pages[item.page - 1].extract_text()
                    ),
                ).split()
            )
        else:
            page = source
        if item.high > len(page):
            raise ValueError("Reviewed range is outside source page")
        body = page[item.low : item.high]
        if sha(body.encode()) != item.text_sha:
            raise ValueError("Exact excerpt content differs")
        return body
