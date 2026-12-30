"""Operator-only local manifest inspection and guarded grant-file updates.

No MCP write tool, service listener, model call, or external transfer.
"""

from __future__ import annotations

import argparse
import hmac
import json
import os
import stat
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from reviewed_manifest import (
    GRANTS,
    LEGACY_EXTRACTION_PROFILE,
    MAX_ITEMS,
    MAX_METADATA,
    MAX_SOURCE,
    MAX_TOTAL_SOURCE,
    allowed_ids,
    confirmation,
    evidence_id,
    load_releases,
    parse_grants,
    profiled_grants,
    parse_manifest,
    read_local,
    require,
    require_runtime,
    sha,
    trusted_source_directory,
)

PLAN_FORMAT = "ecargo-local-grant-plan-v1"


def canonical(obj):
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")


def inspect_manifest(path):
    raw = read_local(path, MAX_METADATA)
    sources, items = parse_manifest(raw)
    allowed = allowed_ids(sources, items)
    return {
        "status": "metadata_only_not_approved",
        "manifest_sha256": sha(raw),
        "manifest_confirmation": confirmation(raw),
        "source_count": len(sources),
        "candidate_count": len(items),
        "local_display_candidates": [
            {key: items[item_id][key] for key in (
                "id", "source", "edition", "locator", "page", "text_sha256"
            )}
            for item_id in sorted(allowed)
        ],
        "external_transfer": False,
    }


def trusted_grant_path(path):
    path = Path(path)
    require(path.is_absolute() and not path.anchor.startswith(("\\", "//"))
            and path.suffix.casefold() == ".json" and not path.is_symlink(),
            "Absolute local grant JSON path required")
    parent = path.parent
    require(parent.is_dir() and not parent.is_symlink(), "Trusted grant directory required")
    parent = parent.resolve()
    require(not parent.anchor.startswith(("\\", "//")), "Remote grant path refused")
    if os.name == "posix":
        info = parent.stat()
        require(info.st_uid == os.getuid() and not info.st_mode & 0o022,
                "Grant directory permissions are not trusted")
    return parent / path.name


def current_grants(path, manifest_sha, allowed):
    try:
        raw = read_local(path, MAX_METADATA)
    except FileNotFoundError:
        return None, frozenset()
    return sha(raw), parse_grants(raw, manifest_sha, allowed)


def binding(manifest, directory, grants):
    # Do not expose absolute paths in the receipt. Prevent using a receipt to
    # overwrite a different copy of the grant even if its current bytes match.
    return sha(canonical([os.path.normcase(str(p)) for p in (manifest, directory, grants)]))


def proposed_ids(action, selected, clear, current, allowed):
    require(len(selected) <= MAX_ITEMS and all(evidence_id(x) for x in selected)
            and len(set(selected)) == len(selected), "Invalid or duplicate selected ID")
    picked = frozenset(selected)
    require(picked <= allowed, "Selection contains an unapproved ID")
    if action == "set":
        require(bool(picked) != bool(clear), "Choose explicit IDs or explicit clear")
        return picked
    require(action == "withdraw" and not clear and bool(picked)
            and picked <= current, "Withdraw requires current grant IDs")
    return current - picked


def make_plan(manifest, source_directory, grants, manifest_confirmation, action, selected, clear):
    profile = require_runtime()
    # Read first through the original path to reject an untrusted final link.
    raw = read_local(manifest, MAX_METADATA)
    manifest = manifest.resolve()
    grants = trusted_grant_path(grants)
    directory = trusted_source_directory(source_directory)
    require(manifest != grants and not (
        grants.exists() and os.path.samefile(manifest, grants)
    ), "Grant path must not be the manifest")
    require(isinstance(manifest_confirmation, str)
            and hmac.compare_digest(manifest_confirmation, confirmation(raw)),
            "Explicit reviewed manifest confirmation required")
    manifest_sha = sha(raw)
    sources, items = parse_manifest(raw)
    allowed = allowed_ids(sources, items)
    previous_sha, current = current_grants(grants, manifest_sha, allowed)
    desired = proposed_ids(action, selected, clear, current, allowed)
    # Only retained/newly selected reviewed rows need to remain valid. This
    # permits withdrawing a damaged source without trying to parse it.
    releases = load_releases(directory, sources, items, desired)
    require({row.evidence.id for row in releases} == desired
            and all(row.external_transfer is False for row in releases),
            "Selected evidence did not validate")
    payload = canonical(profiled_grants({
        "schema": GRANTS, "manifest_sha256": manifest_sha,
        "ids": sorted(desired), "external_transfer": False,
    }))
    receipt = {
        "schema": PLAN_FORMAT, "manifest_sha256": manifest_sha,
        "path_binding_sha256": binding(manifest, directory, grants),
        "previous_grants_sha256": previous_sha,
        "action": action, "selected_ids": sorted(selected), "explicit_clear": clear,
        "previous_count": len(current), "desired_count": len(desired),
        "added_ids": sorted(desired - current), "withdrawn_ids": sorted(current - desired),
        "validated_source_editions": {
            row.evidence.source: row.evidence.edition for row in releases
        },
        "validated_excerpt_digests": {
            row.evidence.id: sha(row.evidence.text.encode()) for row in releases
        },
        "next_grants_sha256": sha(payload), "external_transfer": False,
    }
    if profile != LEGACY_EXTRACTION_PROFILE:
        receipt["extraction_profile"] = profile
    token = "LOCAL-GRANT-PLAN:" + sha(canonical(receipt))
    return receipt, token, payload, manifest, grants, allowed, directory


@contextmanager
def writer_lock(grants):
    # Cooperating CLI writers are serialized. Never remove somebody else's lock
    # or auto-break a stale lock; the operator must resolve crash leftovers.
    lock = grants.with_name(grants.name + ".lock")
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    info = os.fstat(fd)
    try:
        os.close(fd)
        yield
    finally:
        try:
            latest = lock.stat(follow_symlinks=False)
            if stat.S_ISREG(latest.st_mode) and not lock.is_symlink() and (
                latest.st_dev, latest.st_ino
            ) == (info.st_dev, info.st_ino):
                lock.unlink()
        except OSError:
            pass


class CommitUncertain(RuntimeError):
    """Replacement occurred, but its read-back could not be verified."""


def install(plan, token, payload, manifest, grants, allowed, directory, approved_plan):
    require(isinstance(approved_plan, str) and hmac.compare_digest(approved_plan, token),
            "Stale or unconfirmed grant plan")
    temp_path = None
    try:
        # Same-directory staging: the old grant is untouched until the final
        # atomic replace. On failure only our own temporary file is cleaned up.
        with tempfile.NamedTemporaryFile(
            dir=grants.parent, prefix=".ecargo-grant-", suffix=".tmp", delete=False
        ) as stream:
            temp_path = Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        require(sha(read_local(temp_path, MAX_METADATA)) == plan["next_grants_sha256"],
                "Staged grant changed")
        total = 0
        for source, edition in plan["validated_source_editions"].items():
            path = directory / (source + ".pdf")
            require(not path.is_symlink() and path.resolve().parent == directory,
                    "Source escapes reviewed directory")
            raw = read_local(path, min(MAX_SOURCE, MAX_TOTAL_SOURCE - total))
            total += len(raw)
            require(sha(raw) == edition, "Reviewed source changed before commit")
        require(sha(read_local(manifest, MAX_METADATA)) == plan["manifest_sha256"],
                "Reviewed manifest changed before commit")
        prior, _ = current_grants(grants, plan["manifest_sha256"], allowed)
        require(prior == plan["previous_grants_sha256"], "Current grant changed before commit")
        # Same filesystem, no backup or destructive cleanup of other data.
        os.replace(temp_path, grants)
        temp_path = None
        try:
            require(sha(read_local(grants, MAX_METADATA)) == plan["next_grants_sha256"],
                    "Grant read-back mismatch")
        except Exception as error:
            raise CommitUncertain("Grant replacement could not be verified") from error
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink()
            except OSError:
                pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid local grant command; no update applied.\n")


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    inspect = sub.add_parser("inspect", allow_abbrev=False)
    inspect.add_argument("--manifest", type=Path, required=True)
    for command in ("plan", "apply"):
        child = sub.add_parser(command, allow_abbrev=False)
        child.add_argument("--manifest", type=Path, required=True)
        child.add_argument("--source-directory", type=Path, required=True)
        child.add_argument("--grants", type=Path, required=True)
        child.add_argument("--manifest-confirmation", required=True)
        child.add_argument("--action", choices=("set", "withdraw"), required=True)
        child.add_argument("--id", action="append", default=[])
        child.add_argument("--clear", action="store_true")
        if command == "apply":
            child.add_argument("--confirm-plan", required=True)
    argv = list(sys.argv[1:] if argv is None else argv)
    seen = set()
    single = {
        "--manifest", "--source-directory", "--grants", "--manifest-confirmation",
        "--action", "--clear", "--confirm-plan",
    }
    for argument in argv:
        option = argument.split("=", 1)[0]
        if option in single:
            if option in seen:
                parser.error("Ambiguous repeated option")
            seen.add(option)
    args = parser.parse_args(argv)
    try:
        if args.command == "inspect":
            result = inspect_manifest(args.manifest)
        else:
            call_args = (
                args.manifest, args.source_directory, args.grants,
                args.manifest_confirmation, args.action, args.id, args.clear,
            )
            if args.command == "plan":
                plan, token, *_ = make_plan(*call_args)
                result = {**plan, "status": "dry_run", "plan_confirmation": token}
            else:
                target = trusted_grant_path(args.grants)
                with writer_lock(target):
                    (plan, token, payload, manifest, grants, allowed, directory) = make_plan(
                        *call_args
                    )
                    require(target == grants, "Grant target changed")
                    install(
                        plan, token, payload, manifest, grants, allowed, directory,
                        args.confirm_plan,
                    )
                result = {**plan, "status": "applied", "plan_confirmation": token}
    except CommitUncertain:
        print("Grant replacement occurred; verification failed. Inspect current state.",
              file=sys.stderr)
        return 3
    except Exception:
        # Do not expose paths, source text, or exception details in the CLI.
        print("Local evidence grant operation refused.", file=sys.stderr)
        return 1
    print(canonical(result).decode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
