"""Private two-phase operator catalog transition; no online service changes."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

from .approval_catalog import ApprovalCatalog
from .approval_rotation import apply_rotation, ensure_targets, parse_rotation, plan_rotation
from .operator_input import canonical, read_object
from .operator_runtime import assert_target, engine_for, plan_digest, target_from_file


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["dry-run", "apply"])
    for name in (
        "target",
        "new-target",
        "old-catalog",
        "new-catalog",
        "old-source-dir",
        "new-source-dir",
        "manifest",
        "plan",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--approved-catalog-sha", required=True)
    parser.add_argument("--plan-sha")
    parser.add_argument("--candidate-reviewed-32", action="store_true")
    args = parser.parse_args()
    engine = None
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    try:
        old = target_from_file(args.target, candidate_reviewed_32=args.candidate_reviewed_32)
        new = target_from_file(args.new_target, candidate_reviewed_32=args.candidate_reviewed_32)
        ensure_targets(old, new)
        if args.approved_catalog_sha != new.review_catalog_sha:
            raise ValueError("Independently approved new catalog SHA required")
        engine = engine_for(old)
        with engine.begin() as conn:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            assert_target(conn, old)
        oldcat = ApprovalCatalog(
            args.old_catalog,
            args.old_source_dir,
            old.review_catalog_sha,
            old.deployment,
            old.allowed,
            review_profile=old.review_profile,
        )
        newcat = ApprovalCatalog(
            args.new_catalog,
            args.new_source_dir,
            new.review_catalog_sha,
            new.deployment,
            new.allowed,
            review_profile=new.review_profile,
        )
        manifest, manifest_sha = read_object(args.manifest)
        rotation = parse_rotation(manifest, old.allowed)
        if args.mode == "dry-run":
            with engine.begin() as conn:
                conn.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                plan = plan_rotation(conn, old, new, oldcat, newcat, rotation, manifest_sha)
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
            with engine.begin() as conn:
                receipt = apply_rotation(
                    conn, old, new, oldcat, newcat, rotation, manifest_sha, plan, args.plan_sha
                )
            print(json.dumps({"status": receipt["status"], "generation": receipt["generation"]}))
    except Exception as ex:
        print(json.dumps({"status": "rejected", "error_type": type(ex).__name__}), file=sys.stderr)
        return 1
    finally:
        if engine is not None:
            engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
