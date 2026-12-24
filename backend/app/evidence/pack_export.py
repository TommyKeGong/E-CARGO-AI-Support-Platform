"""Explicit, read-only local export of exact scoped MCP evidence to a single reader's pack.

Administrative CLI only. No model, MCP tool registration, remote host or automatic discovery.
The file is a deliberately irrevocable snapshot. Giving a local user a file is not remote OAuth.
"""

from __future__ import annotations

import argparse
import hmac
import json
import os
import stat
import tempfile
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import create_engine, select, text
from sqlalchemy.pool import NullPool

from .candidate_runtime import _database_url, _reader_preflight
from .operator_input import canonical, exact_dict, hexhash, read_object, sha, token
from .operator_runtime import state, target_from_file
from .sql_repository import decoded, permitted_select
from .stdio_pack import FORMAT, parse_pack

MAX_ITEMS = 32
TTL = 300
ID = r"ev1_[0-9a-f]{64}"
PURPOSE = "single-reader-local-mcp-snapshot"
WARN = "once-copied-cannot-be-remotely-revoked"


def parse_request(raw, target):
    exact_dict(raw, "format purpose deployment recipient consumer items")
    if (
        type(raw["format"]) is not int
        or raw["format"] != 1
        or raw["purpose"] != PURPOSE
        or raw["deployment"] != target.deployment
    ):
        raise ValueError("Wrong export scope")
    recipient = token(raw["recipient"], r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}")
    token(raw["consumer"], r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}")
    items = raw["items"]
    if (
        recipient not in target.allowed
        or not isinstance(items, list)
        or not 1 <= len(items) <= MAX_ITEMS
    ):
        raise ValueError("Out of scope export")
    known = set()
    for row in items:
        exact_dict(row, "id source edition locator pdf_page text_sha256")
        key = token(row["id"], ID)
        token(row["source"], r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}")
        hexhash(row["edition"])
        hexhash(row["text_sha256"])
        loc = row["locator"]
        page = row["pdf_page"]
        if (
            key in known
            or type(page) is not int
            or not 1 <= page <= 100000
            or not isinstance(loc, str)
            or not 1 <= len(loc) <= 256
            or any(ord(c) < 32 or ord(c) == 127 for c in loc)
        ):
            raise ValueError("Ambiguous export item")
        known.add(key)
    return raw


def private_destination(path):
    # Native Windows ACL inspection is not implemented. Do not claim POSIX mode
    # bits are a substitute; the portable resulting pack is readable on Windows.
    if (
        os.name != "posix"
        or not path.is_absolute()
        or path.parent != path.parent.resolve(strict=True)
    ):
        raise ValueError("Use a real private POSIX directory and an absolute new filename")
    info = path.parent.stat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
        or path.exists()
        or path.is_symlink()
    ):
        raise ValueError("Destination not new and private")
    return sha(os.fsencode(str(path)))


@dataclass
class Publication:
    """Track this invocation's publication, not whether a destination exists."""

    mode: str
    phase: str = "not-attempted"
    expected_sha256: str | None = None
    temporary_cleanup_uncertain: bool = False

    def failure_receipt(self):
        # A destination that existed before the attempt, or won an atomic link
        # race, must never be reported as our successful publication.
        if self.phase == "linked":
            written = True
            status = "published-cleanup-uncertain"
        elif self.phase == "link-attempted":
            # An unexpected error/interruption in the link call may have
            # happened after the syscall took effect. Do not guess from file
            # existence (another process could have published there).
            written = None
            status = "publication-outcome-uncertain"
        elif self.temporary_cleanup_uncertain:
            written = False
            status = "staging-cleanup-uncertain"
        else:
            return {"status": "unavailable-or-unapproved", "snapshot_written": False}
        receipt = {
            "status": status,
            "snapshot_written": written if self.mode == "export" else False,
            "temporary_cleanup_uncertain": self.temporary_cleanup_uncertain,
        }
        if self.mode == "dry-run":
            receipt["plan_written"] = written
        else:
            receipt["warning"] = WARN
        # This is the expected staged file hash, not a claim about the
        # destination's current bytes. It allows the trusted operator to check.
        if self.expected_sha256 is not None:
            receipt["expected_file_sha256"] = self.expected_sha256
        return receipt


def publish_new(path, data, publication):
    private_destination(path)
    publication.expected_sha256 = sha(data)
    # Stage complete bytes under mode 0600; link is atomic and never overwrites.
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".pending-export-", delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            publication.phase = "link-attempted"
            try:
                os.link(tmp, path, follow_symlinks=False)
            except FileExistsError:
                # The kernel refused to overwrite a competing/existing file.
                publication.phase = "not-published"
                raise
            publication.phase = "linked"
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except (Exception, KeyboardInterrupt):
                # A wrapped filesystem may raise non-OS failures too.
                # Record uncertainty and re-raise the original error unchanged.
                publication.temporary_cleanup_uncertain = True
                raise


@contextmanager
def reader(target):
    if "MCP_OPERATOR_PASSWORD" in os.environ:
        raise ValueError("Refuse operator credentials for a read-only export")
    url = _database_url(target.reader)
    if (url.port, url.database) != (target.port, target.database):
        raise ValueError("Unrelated candidate reader")
    engine = create_engine(
        url,
        hide_parameters=True,
        poolclass=NullPool,
        connect_args={
            "connect_timeout": 4,
            "options": (
                "-c search_path=pg_catalog,public -c statement_timeout=5000 "
                "-c lock_timeout=1000 -c idle_in_transaction_session_timeout=15000"
            ),
        },
    )
    try:
        _reader_preflight(engine, target.reader)
        with engine.begin() as conn:
            # Same transaction lock as H1b/L2 mutations, shared by simultaneous readers.
            # Files are published under this lock, not held until some later consumer opens them.
            conn.execute(text("SELECT pg_advisory_xact_lock_shared(884561227)"))
            marker = conn.execute(select(state).where(state.c.singleton == 1)).mappings().one()
            if (marker["deployment"], marker["policy_sha"]) != (
                target.deployment,
                target.policy_sha,
            ):
                raise ValueError("Independent policy or candidate mismatch")
            yield conn, marker["generation"]
    finally:
        engine.dispose()


def assemble(conn, request):
    sources, result, manifest = {}, [], []
    recipient = request["recipient"]
    for row in request["items"]:
        matches = (
            conn.execute(permitted_select(recipient, item_id=row["id"]).limit(2)).mappings().all()
        )
        item = decoded(matches[0]) if len(matches) == 1 else None
        if item is None or (
            item.source,
            item.edition,
            item.locator,
            item.page,
            sha(item.text.encode()),
        ) != (row["source"], row["edition"], row["locator"], row["pdf_page"], row["text_sha256"]):
            raise ValueError("Unavailable evidence")
        suffix = f"#page={item.page}"
        if (
            not item.url.startswith("https://")
            or not item.url.endswith(suffix)
            or not item.license_url
            or not item.attribution
        ):
            raise ValueError("Evidence not representable by a portable exact page")
        source = {
            "source": item.source,
            "edition": item.edition,
            "title": item.title,
            "url_base": item.url[: -len(suffix)],
            "doi": item.doi,
            "isbn": item.isbn,
            "attribution": item.attribution,
            "license_url": item.license_url,
            "external_transfer": True,
        }
        if sources.setdefault(item.source, source) != source:
            raise ValueError("Ambiguous source version or attribution")
        result.append(
            {
                "id": item.id,
                "source": item.source,
                "edition": item.edition,
                "locator": item.locator,
                "page": item.page,
                "text": item.text,
                "text_sha256": row["text_sha256"],
                "external_transfer": True,
            }
        )
        manifest.append(
            {
                **row,
                "title": item.title,
                "attribution": item.attribution,
                "url": item.url,
                "license_url": item.license_url,
            }
        )
    data = (
        canonical(
            {
                "schema": FORMAT,
                "principal": recipient,
                "sources": list(sources.values()),
                "items": result,
            }
        )
        + b"\n"
    )
    released = parse_pack(data, recipient)
    if [x.evidence.id for x in released if x.external_transfer and recipient in x.callers] != [
        x["id"] for x in request["items"]
    ]:
        raise ValueError("Portable identity mismatch")
    return data, manifest


def operation(a, clock=time.time, publication=None):
    if publication is None:
        publication = Publication(a.mode)
    now = int(clock())
    target = target_from_file(a.target)
    request, request_sha = read_object(a.request, 65536)
    parse_request(request, target)
    destination = private_destination(a.output)
    if a.output == a.plan:
        raise ValueError("Separate plan and pack files required")
    if a.mode == "export":
        if not a.acknowledge_copy or not a.approved_plan_sha:
            raise ValueError("Explicit review and local-copy approval required")
        previous, _ = read_object(a.plan, 262144)
        if (
            not isinstance(previous, dict)
            or not hmac.compare_digest(sha(canonical(previous)), hexhash(a.approved_plan_sha))
            or type(previous.get("created")) is not int
            or not 0 <= now - previous["created"] <= TTL
        ):
            raise ValueError("Unknown or expired approval")
        plan_id = str(uuid.UUID(previous.get("plan_id", "")))
        if plan_id != previous.get("plan_id") or uuid.UUID(plan_id).version != 4:
            raise ValueError("Invalid plan identity")
        created = previous["created"]
    else:
        if a.acknowledge_copy or a.approved_plan_sha:
            raise ValueError("Approval cannot be implied by a dry-run")
        private_destination(a.plan)
        created = now
        plan_id = str(uuid.uuid4())
    with reader(target) as (conn, generation):
        data, manifest = assemble(conn, request)
        plan = {
            "version": 1,
            "plan_id": plan_id,
            "created": created,
            "expires": created + TTL,
            "deployment": target.deployment,
            "generation": generation,
            "target_sha256": target.fingerprint,
            "request_sha256": request_sha,
            "output_path_sha256": destination,
            "recipient": request["recipient"],
            "consumer": request["consumer"],
            "warning": WARN,
            "entries": manifest,
            "output_size": len(data),
            "output_sha256": sha(data),
        }
        digest = sha(canonical(plan))
        if a.mode == "dry-run":
            publish_new(a.plan, canonical(plan) + b"\n", publication)
        else:
            if (
                not hmac.compare_digest(digest, a.approved_plan_sha)
                or not created <= int(clock()) < plan["expires"]
            ):
                raise ValueError("Approval no longer matches")
            publish_new(a.output, data, publication)
    return {
        "mode": a.mode,
        "approved_items": len(manifest),
        "plan_sha256": digest,
        "snapshot_written": a.mode == "export",
        "output_sha256": plan["output_sha256"],
        "warning": WARN,
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["dry-run", "export"])
    for x in ("target", "request", "plan", "output"):
        p.add_argument("--" + x, type=Path, required=True)
    p.add_argument("--approved-plan-sha")
    p.add_argument(
        "--acknowledge-copy",
        action="store_true",
        help="The explicitly approved reader can keep this snapshot",
    )
    args = p.parse_args(argv)
    publication = Publication(args.mode)
    try:
        result = operation(args, publication=publication)
    except KeyboardInterrupt:
        print(json.dumps(publication.failure_receipt(), sort_keys=True))
        return 130
    except Exception:
        # Never disclose database, environment or file error details. Preserve a
        # distinct truthful receipt if the atomic publication already occurred
        # or its outcome is uncertain.
        print(json.dumps(publication.failure_receipt(), sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
