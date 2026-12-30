"""Private report-only diagnostics; no provisioning or network input."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .operator_input import canonical, parse_request, read_object
from .operator_runtime import (
    apply,
    assert_target,
    create_plan,
    engine_for,
    plan_digest,
    target_from_file,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["dry-run", "apply"])
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--plan-sha")
    parser.add_argument("--license-metadata", type=Path)
    parser.add_argument("--pdf-dir", type=Path)
    parser.add_argument("--review-catalog", type=Path)
    parser.add_argument("--review-catalog-sha")
    parser.add_argument("--candidate-reviewed-32", action="store_true")
    args = parser.parse_args()
    eng = None
    # Dependency font/parse warnings can contain arbitrary source fragments.
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    try:
        target = target_from_file(args.target, candidate_reviewed_32=args.candidate_reviewed_32)
        manifest, digest = read_object(args.manifest)
        eng = engine_for(target)
        if target.review_catalog_sha is not None:
            if (
                args.license_metadata
                or not args.review_catalog
                or not args.pdf_dir
                or args.review_catalog_sha != target.review_catalog_sha
            ):
                raise ValueError("Exact active reviewed catalog required")
            # Verify the preprovisioned marker BEFORE reading any catalog/PDF bytes.
            # Final dry-run/apply rechecks target after parsing / under transaction.
            with eng.begin() as conn:
                conn.exec_driver_sql("SET TRANSACTION READ ONLY")
                assert_target(conn, target)
            from .approval_catalog import ApprovalCatalog
            from .approval_input import ReviewedLoader

            catalog = ApprovalCatalog(
                args.review_catalog,
                args.pdf_dir,
                target.review_catalog_sha,
                target.deployment,
                target.allowed,
                review_profile=target.review_profile,
            )
            request = parse_request(
                manifest, target.allowed, reviewed_loader=ReviewedLoader(catalog)
            )
        else:
            if (
                args.review_catalog
                or args.review_catalog_sha
                or bool(args.license_metadata) != bool(args.pdf_dir)
            ):
                raise ValueError("Incompatible operator profile")
            loader = None
            if args.license_metadata:
                from .operator_licensed import LicensedLoader

                loader = LicensedLoader(args.license_metadata, args.pdf_dir)
            request = parse_request(manifest, target.allowed, loader)
        if args.mode == "dry-run":
            with eng.begin() as conn:
                conn.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                plan = create_plan(conn, target, request, digest)
            # Refuse overwrite. The report has metadata and exact principal grants.
            import os

            with os.fdopen(
                os.open(args.plan, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
            ) as out:
                out.write(canonical(plan) + b"\n")
            print(
                json.dumps(
                    {"status": "planned", "plan_sha": plan_digest(plan), "expires": plan["expires"]}
                )
            )
        else:
            plan, _ = read_object(args.plan)
            with eng.begin() as conn:
                receipt = apply(conn, target, request, digest, plan, args.plan_sha)
            print(
                json.dumps(
                    {
                        "status": receipt["status"],
                        "generation": receipt.get("generation", receipt.get("current_generation")),
                    }
                )
            )
    except Exception as ex:
        # Inputs and DB failures may contain restricted content. No exception payload.
        print(json.dumps({"status": "rejected", "error_type": type(ex).__name__}), file=sys.stderr)
        return 1
    finally:
        if eng is not None:
            eng.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
