"""Metadata-only local-to-SQL handoff and fixed fictional host preflight.

No database connection, release creation, real evidence transfer or model.
The SQL input must already exist as an independently reviewed candidate.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.evidence.approval_catalog import ApprovalCatalog
from app.evidence.approval_input import ReviewedLoader
from app.evidence.operator_input import canonical, hexhash, parse_request, read_object, sha, token, uid

from reviewed_host_stdio import ReviewedHostRepository
from reviewed_manifest import (
    MAX_METADATA, allowed_ids, confirmation, parse_grants, parse_manifest, read_local, span,
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def local_hold(manifest, grants, approved_confirmation):
    """Metadata only; no PDF reads, external eligibility or SQL writes."""
    raw = read_local(manifest, MAX_METADATA)
    require(confirmation(raw) == approved_confirmation, "Wrong local manifest confirmation")
    sources, items = parse_manifest(raw)
    allowed = allowed_ids(sources, items)
    current = parse_grants(read_local(grants, MAX_METADATA), sha(raw), allowed)
    return {
        "status": "HOLD_EXTERNAL_TRANSFER", "manifest_sha256": sha(raw),
        "source_count": len(sources), "item_count": len(items),
        "local_grant_count": len(current), "source_bytes_verified": False,
        "release_authority": False, "sql_grants_created": 0,
        "items": [{
            "local_evidence_id": key, "source": item["source"],
            "edition": item["edition"], "physical_page": item["page"],
            "start_char": span(item)[0], "end_char": span(item)[1],
            "text_sha256": item["text_sha256"],
            "locally_granted": key in current, "external_transfer": False,
            "status": "HOLD_SEPARATE_SOURCE_AND_RECIPIENT_REVIEW",
        } for key, item in sorted(items.items())],
    }


def crosswalk(repo, catalog, deployment, request_path, request_sha, principal, allowed, requested_ids):
    """Fixed fictional host fixture only, with two separately reviewed scopes."""
    require(principal in allowed and token(principal) == principal, "Unknown SQL recipient")
    require(isinstance(repo, ReviewedHostRepository), "Only fixed fictional host accepted")
    require(catalog.review_profile is None, "This handoff accepts only the legacy reviewed profile")
    require(all(x.source_type == "synthetic-text" and
                x.source_key in {"reviewed-synthetic-"+r.source for r in repo.rows.values()}
                for x in catalog.entries.values()), "Fixed fictional catalog only")
    selected = frozenset(requested_ids)
    require(selected and len(selected) == len(requested_ids), "Explicit distinct host IDs required")
    repo.check_manifest()
    grant_sha, current = repo.current()
    require(selected <= current, "Current fictional host grant required")
    host = {r.evidence.id: r.evidence for r in repo.releases(selected)}
    raw, actual = read_object(request_path)
    require(actual == hexhash(request_sha), "Wrong separately reviewed SQL request digest")
    require(raw["revoke"] == [] and raw["retire"] == [] and raw["replace"] == [],
            "This preflight compares additions only")
    require(len(raw["add"]) == len(selected), "Host/request scope differs")
    require(raw["policy_sha"] == sha(canonical(["operator-policy-v2", sorted(allowed), catalog.sha])),
            "Requested policy is not the independently supplied reviewed catalog scope")
    by_source = {r.source: r for r in host.values()}
    require(not catalog.documents, "Use a fresh reviewed catalog snapshot")
    for row in raw["add"]:
        item = catalog.get(row["approval_id"], row["excerpt_id"])
        local = by_source.get(item.source_key.removeprefix("reviewed-synthetic-"))
        require(local is not None and item.source_type == "synthetic-text" and
                item.artifact_sha == item.text_sha == sha(local.text.encode()) and
                item.page == 1 and item.low == 0 and item.high == len(local.text),
                "SQL artifact must be the exact selected fictional text")
    parsed = parse_request(raw, allowed, reviewed_loader=ReviewedLoader(catalog))
    require(len(by_source) == len(host), "Fixed fixture permits one span per source")
    pairs, used = [], set()
    for raw_row, excerpt in zip(raw["add"], parsed.edits, strict=True):
        sql = excerpt.evidence
        entry = catalog.get(raw_row["approval_id"], raw_row["excerpt_id"])
        name = entry.source_key.removeprefix("reviewed-synthetic-")
        local = by_source.get(name)
        require(local is not None and local.id not in used and
                entry.source_key == "reviewed-synthetic-" + local.source and
                entry.source_type == "synthetic-text" and
                sql.doi is None and sql.isbn is None and
                excerpt.callers == (principal,) and
                local.page == sql.page == entry.page == 1 and
                entry.low == 0 and entry.high == len(local.text) and
                sql.locator == local.locator and sql.text == local.text and
                entry.artifact_sha == entry.text_sha == sha(local.text.encode()) and
                sql.edition == excerpt.document_hash == entry.artifact_sha and
                local.id != sql.id and local.edition != sql.edition,
                "SQL review does not match exact fictional span and recipient")
        used.add(local.id)
        pairs.append({
            "host_evidence_id": local.id, "host_pdf_edition_sha256": local.edition,
            "host_physical_page": local.page, "sql_evidence_id": sql.id,
            "sql_text_artifact_sha256": sql.edition, "sql_physical_page": sql.page,
            "locator": sql.locator, "text_sha256": entry.text_sha,
            "identity_equivalent": False, "text_equivalent": True,
            "status": "MATCHED_FICTIONAL_TEXT_NEW_CANONICAL_ID",
        })
    require(used == selected, "Incomplete crosswalk")
    repo.check_manifest()
    require(repo.current() == (grant_sha, current), "Host grants changed during preflight")
    return {
        "status": "PREFLIGHT_ONLY", "fictional_only": True,
        "sql_catalog_sha256": catalog.sha, "sql_request_sha256": actual,
        "host_manifest_sha256": repo.digest, "host_grants_sha256": grant_sha,
        "sql_expected_generation": parsed.expected_generation,
        "sql_policy_sha256": parsed.policy_sha,
        "sql_target_deployment": uid(deployment),
        "sql_grants_created": 0, "release_authority": False,
        "requires_db_dry_run_apply": True, "pairs": sorted(pairs, key=lambda r:r["host_evidence_id"]),
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = p.add_subparsers(dest="mode", required=True)
    q = sub.add_parser("local-hold", allow_abbrev=False)
    q.add_argument("--manifest", type=Path, required=True)
    q.add_argument("--grants", type=Path, required=True)
    q.add_argument("--manifest-confirmation", required=True)
    q = sub.add_parser("fictional-preflight", allow_abbrev=False)
    q.add_argument("--kit", type=Path, required=True)
    q.add_argument("--manifest-confirmation", required=True)
    q.add_argument("--fictional-host-transfer", action="store_true", required=True)
    q.add_argument("--catalog", type=Path, required=True)
    q.add_argument("--catalog-sha", required=True)
    q.add_argument("--artifact-dir", type=Path, required=True)
    q.add_argument("--deployment", required=True)
    q.add_argument("--principal", required=True)
    q.add_argument("--allowed-principal", action="append", required=True)
    q.add_argument("--request", type=Path, required=True)
    q.add_argument("--request-sha", required=True)
    q.add_argument("--host-id", action="append", required=True)
    argv = list(sys.argv[1:] if argv is None else argv)
    seen = set()
    for value in argv:
        option = value.split("=", 1)[0]
        if option.startswith("--") and option not in ("--allowed-principal", "--host-id"):
            if option in seen:
                print(json.dumps({"status": "REFUSED", "sql_grants_created": 0,
                                  "release_authority": False}, sort_keys=True))
                return 1
            seen.add(option)
    a = p.parse_args(argv)
    try:
        if a.mode == "local-hold":
            result = local_hold(a.manifest, a.grants, a.manifest_confirmation)
        else:
            allowed = frozenset(token(x) for x in a.allowed_principal)
            require(len(allowed) == len(a.allowed_principal), "Duplicate recipient")
            repo = ReviewedHostRepository(a.kit, a.manifest_confirmation)
            catalog = ApprovalCatalog(a.catalog, a.artifact_dir, a.catalog_sha,
                                      uid(a.deployment), allowed)
            # The fixture preflight must never read another artifact or real
            # catalog entry, even when the submitted request omits that source.
            require(all(x.source_type == "synthetic-text" and
                        x.source_key in {"reviewed-synthetic-"+r.source for r in repo.rows.values()}
                        for x in catalog.entries.values()), "Fixed fictional catalog only")
            result = crosswalk(repo, catalog, a.deployment, a.request, a.request_sha, a.principal,
                               allowed, a.host_id)
        print(json.dumps(result, sort_keys=True))
        return 0
    except Exception:
        print(json.dumps({"status": "REFUSED", "sql_grants_created": 0,
                          "release_authority": False}, sort_keys=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
