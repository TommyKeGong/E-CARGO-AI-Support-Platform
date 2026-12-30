"""Metadata-only source triage; no source file, PDF, export, model or grant access.

A candidate classified eligible-for-review is never a release or permission.
"""
import argparse
import datetime
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

SCHEMA = "ecargo-public-source-review-inventory-v1"
CC_BY = "https://creativecommons.org/licenses/by/4.0/"
TOP = {"schema", "observed_date", "metadata_only", "sources"}
FIELDS = {
    "key", "doi", "title", "authors", "venue", "year", "online_date",
    "publisher_url", "publisher_metadata_status", "publisher_access",
    "publisher_license_url", "publisher_display_pages", "version_notes_status",
    "version_notes_url", "crossref_url", "crossref_status", "crossref_license_records",
    "prior_edition", "topic", "kind",
}
PIN_FIELDS = {"sha256", "physical_pages", "historical_span_count", "version", "record_ref"}
LICENSE_FIELDS = {"url", "content_version", "start_date"}
NEXT = (
    "verify_exact_pdf_bytes_page_count_and_license_notice_locally",
    "review_authorial_text_exclude_third_party_material_and_check_span_hash",
    "review_attribution_license_version_and_intended_recipient_processor",
    "obtain_explicit_operator_approval_for_exact_scope",
    "use_existing_L3_review_draft_then_independent_L1_catalog_and_lifecycle",
)


def require(condition):
    if not condition:
        raise ValueError("Invalid metadata-only inventory")


def exact(value, fields):
    return isinstance(value, dict) and set(value) == fields


def text(value, limit=512):
    return isinstance(value, str) and 0 < len(value) <= limit and all(c.isprintable() for c in value)


def date(value):
    try:
        return isinstance(value, str) and datetime.date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def url(value, *, http=False):
    if not text(value, 1024) or not value.isascii() or any(c.isspace() for c in value):
        return False
    try:
        p = urlsplit(value)
        return p.scheme in (("https", "http") if http else ("https",)) and bool(p.hostname) and (
            p.username is None and p.password is None and not p.query and not p.fragment
            and p.port in (None, 443 if p.scheme == "https" else 80)
        )
    except ValueError:
        return False


def valid_number(value):
    return type(value) is int and 1 <= value <= 100000


def validate(row):
    require(exact(row, FIELDS))
    require(isinstance(row["key"], str) and re.fullmatch("[a-z0-9_]{1,64}", row["key"]))
    require(isinstance(row["doi"], str) and
            re.fullmatch(r"10\.\d{4,9}/[a-z0-9._()/+-]+", row["doi"]))
    require(text(row["title"]) and text(row["venue"]) and type(row["year"]) is int
            and 1900 <= row["year"] <= 2200 and date(row["online_date"]))
    require(isinstance(row["authors"], list) and 1 <= len(row["authors"]) <= 32
            and all(text(x, 150) for x in row["authors"]))
    require(url(row["publisher_url"]) and row["crossref_url"] ==
            "https://api.crossref.org/works/" + row["doi"])
    require(row["publisher_metadata_status"] in ("verified", "unavailable")
            and row["publisher_access"] in ("open_access", "unverified")
            and (row["publisher_license_url"] is None or url(row["publisher_license_url"], http=True))
            and (row["publisher_display_pages"] is None or valid_number(row["publisher_display_pages"])))
    require(row["version_notes_status"] in ("checked", "unavailable", "issue_metadata_checked", "not_applicable")
            and (row["version_notes_url"] is None or url(row["version_notes_url"])))
    require(row["crossref_status"] in ("verified", "unavailable")
            and isinstance(row["crossref_license_records"], list)
            and len(row["crossref_license_records"]) <= 12)
    for license in row["crossref_license_records"]:
        require(exact(license, LICENSE_FIELDS) and url(license["url"], http=True)
                and license["content_version"] in ("vor", "tdm", "am", "unspecified")
                and date(license["start_date"]))
    pin = row["prior_edition"]
    if pin is not None:
        require(exact(pin, PIN_FIELDS) and isinstance(pin["sha256"], str)
                and re.fullmatch("[0-9a-f]{64}", pin["sha256"])
                and valid_number(pin["physical_pages"]) and valid_number(pin["historical_span_count"])
                and text(pin["version"]) and pin["record_ref"] in (
                    "evaluation/mcp_coverage_error_audit/source-recovery.json", "synthetic_fixture"
                ))
    require(row["kind"] in ("journal_article", "book_chapter")
            and row["topic"] in ("foundation", "assignment_example", "collaboration_example", "application_example"))


def triage(row):
    validate(row)
    hold, caution = [], []
    pin = row["prior_edition"]
    if row["publisher_metadata_status"] != "verified":
        hold.append("publisher_metadata_not_verified")
    if row["publisher_access"] != "open_access":
        hold.append("open_access_not_established")
    if row["publisher_license_url"] != CC_BY:
        hold.append("publisher_cc_by_4_not_established")
    if row["crossref_status"] != "verified":
        hold.append("crossref_metadata_not_verified")
    licenses = row["crossref_license_records"]
    vor = [x["url"] for x in licenses if x["content_version"] == "vor"]
    if vor and any(x != CC_BY for x in vor):
        hold.append("crossref_vor_license_conflict")
    elif not vor:
        if licenses and all(x["content_version"] == "tdm" for x in licenses):
            hold.append("tdm_only_not_host_redistribution")
        elif not licenses:
            caution.append("crossref_license_not_deposited")
        else:
            hold.append("crossref_version_specific_license_unresolved")
    if pin is None:
        hold.append("no_prior_exact_edition_pin")
    elif row["publisher_display_pages"] is not None and row["publisher_display_pages"] != pin["physical_pages"]:
        hold.append("publisher_display_vs_pinned_page_count_differs")
    if row["version_notes_status"] == "unavailable":
        caution.append("publisher_version_notes_not_rechecked")
    if row["publisher_display_pages"] is None:
        caution.append("publisher_physical_pdf_count_not_observed")
    return {
        "key": row["key"], "doi": row["doi"], "title": row["title"],
        "kind": row["kind"], "topic": row["topic"],
        "status": "HOLD" if hold else "ELIGIBLE_FOR_METADATA_REVIEW",
        "hold_reasons": hold, "cautions": caution,
        "historical_span_count_not_current_grants": pin["historical_span_count"] if pin else 0,
        "current_pdf_bytes_reverified": False, "current_span_review_completed": False,
        "local_display_authorized": False, "external_transfer_authorized": False,
        "operator_approval_present": False, "current_grants": 0,
        "next_steps": list(NEXT),
    }


def assess(document):
    require(exact(document, TOP) and document["schema"] == SCHEMA
            and document["metadata_only"] is True and date(document["observed_date"])
            and isinstance(document["sources"], list) and 1 <= len(document["sources"]) <= 100)
    result, keys, dois = [], set(), set()
    for row in document["sources"]:
        response = triage(row)
        require(response["key"] not in keys and response["doi"] not in dois)
        keys.add(response["key"])
        dois.add(response["doi"])
        result.append(response)
    result.sort(key=lambda x: x["key"])
    eligible = sum(x["status"] == "ELIGIBLE_FOR_METADATA_REVIEW" for x in result)
    return {"status": "metadata_review_only", "source_count": len(result),
            "eligible_for_metadata_review": eligible, "hold": len(result) - eligible,
            "current_grants_created": 0, "external_transfers": 0,
            "historical_spans_not_current_grants": sum(
                x["historical_span_count_not_current_grants"] for x in result
            ), "rows": result}


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--inventory", type=Path, default=Path(__file__).with_name("inventory.json"))
    args = parser.parse_args()
    try:
        require(args.inventory.is_file() and not args.inventory.is_symlink()
                and 0 < args.inventory.stat().st_size <= 256 * 1024)
        with args.inventory.open("rb") as stream:
            raw = stream.read(256 * 1024 + 1)
        require(len(raw) <= 256 * 1024)
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
        print(json.dumps(assess(doc), sort_keys=True, ensure_ascii=True, indent=2))
        return 0
    except (OSError, ValueError, TypeError, RecursionError):
        print(json.dumps({"status": "invalid_inventory", "current_grants_created": 0,
                          "external_transfers": 0}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
