"""Private local operator CLI. No provisioning, network provider or MCP tool."""

import argparse
import json
import os
import sys
from pathlib import Path

from .operator_input import canonical, read_object, sha
from .operator_runtime import engine_for, target_from_file
from .recipient_operator import apply, make_plan, proof, request


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=("dry-run", "apply"))
    for name in ("target", "config", "authority", "manifest", "plan"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--authority-sha", required=True)
    p.add_argument("--plan-sha")
    p.add_argument("--transport", choices=("loopback", "local_https"), default="loopback")
    args = p.parse_args()
    engine = None
    try:
        target = target_from_file(args.target)
        authority, allowed, digest = proof(
            args.authority, args.authority_sha, args.config, target, args.transport
        )
        manifest, manifest_sha, actions = request(args.manifest, digest, allowed)
        engine = engine_for(target)
        if args.mode == "dry-run":
            if args.plan_sha:
                raise ValueError("Unexpected approval")
            with engine.begin() as conn:
                conn.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                plan = make_plan(conn, target, authority, digest, manifest, manifest_sha, actions)
            with os.fdopen(
                os.open(args.plan, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
            ) as fp:
                fp.write(canonical(plan) + b"\n")
            print(
                json.dumps(
                    {
                        "status": "planned",
                        "plan_sha": sha(canonical(plan)),
                        "expires": plan["expires"],
                    }
                )
            )
        else:
            plan, _ = read_object(args.plan)
            with engine.begin() as conn:
                generation = apply(
                    conn,
                    target,
                    authority,
                    digest,
                    manifest,
                    manifest_sha,
                    actions,
                    plan,
                    args.plan_sha,
                )
            print(json.dumps({"status": "applied", "generation": generation}))
    except Exception as ex:
        print(json.dumps({"status": "rejected", "error_type": type(ex).__name__}), file=sys.stderr)
        return 1
    finally:
        if engine is not None:
            engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
