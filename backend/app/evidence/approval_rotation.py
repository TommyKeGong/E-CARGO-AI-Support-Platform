"""Explicit operator-only catalog transition; no management MCP surface."""

from __future__ import annotations

import time
from dataclasses import dataclass

from sqlalchemy import insert, select, text, update

from .approval_input import evidence_for_entry
from .operator_input import Request, canonical, exact_dict, hexhash, principals, sha, token, uid
from .operator_runtime import (
    TABLES,
    assert_target,
    build_change,
    events,
    mutate,
    plan_digest,
    snapshot,
    state,
    tombs,
)
from .sql_repository import chunks, exports, grants, papers


@dataclass(frozen=True)
class Rotation:
    operation: str
    generation: int
    old_sha: str
    new_sha: str
    revoke: tuple[tuple[str, str], ...]
    retire: tuple[str, ...]


def parse_rotation(raw, allowed):
    exact_dict(
        raw, "format operation expected_generation old_catalog_sha new_catalog_sha revoke retire"
    )
    if (
        type(raw["format"]) is not int
        or raw["format"] != 1
        or type(raw["expected_generation"]) is not int
        or raw["expected_generation"] < 0
    ):
        raise ValueError("Invalid rotation manifest")
    for key in ("retire", "revoke"):
        if not isinstance(raw[key], list) or len(raw[key]) > 2000:
            raise ValueError("Invalid explicit withdrawal list")

    def eid(v):
        return token(v, r"ev1_[a-f0-9]{64}")

    retire = tuple(sorted(eid(v) for v in raw["retire"]))
    revoke = []
    for row in raw["revoke"]:
        exact_dict(row, "principal item_id")
        revoke.append((principals([row["principal"]], allowed)[0], eid(row["item_id"])))
    if len(retire) != len(set(retire)) or len(revoke) != len(set(revoke)):
        raise ValueError("Duplicate explicit withdrawal")
    return Rotation(
        uid(raw["operation"]),
        raw["expected_generation"],
        hexhash(raw["old_catalog_sha"]),
        hexhash(raw["new_catalog_sha"]),
        tuple(sorted(revoke)),
        retire,
    )


def ensure_targets(old, new):
    old_values = (old.deployment, old.database, old.operator, old.reader, old.port, old.allowed)
    new_values = (new.deployment, new.database, new.operator, new.reader, new.port, new.allowed)
    if (
        old_values != new_values
        or not old.review_catalog_sha
        or not new.review_catalog_sha
        or old.review_catalog_sha == new.review_catalog_sha
    ):
        raise ValueError(
            "Rotation requires same exact deployment/roles and a different reviewed catalog"
        )


def ensure_catalogs(old_target, new_target, old_catalog, new_catalog, rotation):
    ensure_targets(old_target, new_target)
    if (
        (rotation.old_sha, rotation.new_sha)
        != (old_target.review_catalog_sha, new_target.review_catalog_sha)
        or (old_catalog.sha, new_catalog.sha) != (rotation.old_sha, rotation.new_sha)
        or old_catalog.id != new_catalog.id
        or new_catalog.revision != old_catalog.revision + 1
    ):
        raise ValueError("Catalog source lineage/digest mismatch")


def catalog_index(catalog):
    return {
        (
            item.source_key,
            item.artifact_sha,
            f"p{item.page}:{item.low}-{item.high}",
            item.text_sha,
        ): item
        for item in catalog.entries.values()
    }


def live_state(conn):
    # Verify every release belongs to the dedicated full-excerpt storage shape.
    all_chunks = {r["chunk_id"]: dict(r) for r in conn.execute(select(chunks)).mappings()}
    all_papers = {r["document_id"]: dict(r) for r in conn.execute(select(papers)).mappings()}
    releases = {r["item_id"]: dict(r) for r in conn.execute(select(exports)).mappings()}
    acl = {(r.principal, r.item_id) for r in conn.execute(select(grants))}
    if (
        set(all_chunks) != {r["chunk_id"] for r in releases.values()}
        or set(all_papers) != {r["document_id"] for r in releases.values()}
        or any(item not in releases for _, item in acl)
    ):
        raise ValueError("Unexpected orphan or nonreviewed corpus state")
    return all_chunks, all_papers, releases, acl


def catalog_match(index, row, chunk, paper):
    body = chunk["chunk_text"]
    if (
        chunk["document_id"] != row["document_id"]
        or row["document_hash"] != paper["content_hash"]
        or row["edition"] != paper["content_hash"]
        or row["start_char"] != 0
        or row["char_count"] != len(body)
        or row["external_transfer"] is not True
    ):
        raise ValueError("Corrupt or nonreviewed release")
    key = (row["source_key"], row["edition"], row["locator"], sha(body.encode()))
    approved = index.get(key)
    if approved is None:
        return None
    expected = evidence_for_entry(approved, body)
    if (
        expected.id != row["item_id"]
        or (expected.title, expected.url, expected.doi, expected.attribution, expected.license_url)
        != (row["title"], row["canonical_url"], row["doi"], row["attribution"], row["license_url"])
        or expected.page != chunk["pdf_page_number"]
        or expected.page - 1 != chunk["pdf_page_index"]
        or approved.page_count != paper["page_count"]
        or expected.title != paper["title"]
        or expected.doi != paper["doi"]
        or row["isbn"] is not None
    ):
        return None
    return approved


def withdrawals(conn, old_catalog, new_catalog):
    old_index, new_index = catalog_index(old_catalog), catalog_index(new_catalog)
    stored_chunks, stored_papers, releases, acl = live_state(conn)
    retiring = set()
    revoking = set()
    for item_id, row in releases.items():
        chunk = stored_chunks[row["chunk_id"]]
        paper = stored_papers[row["document_id"]]
        old = catalog_match(old_index, row, chunk, paper)
        if old is None or any(subject not in old.recipients for subject, i in acl if i == item_id):
            raise ValueError("Current release is inconsistent with active catalog")
        new = catalog_match(new_index, row, chunk, paper)
        if new is None:
            retiring.add(item_id)
        else:
            # Retained live evidence must still match exact newly reviewed bytes.
            # Withdrawn old source itself need not be available to remove it.
            if new_catalog.text(new) != chunk["chunk_text"]:
                raise ValueError("Retained excerpt artifact changed")
            revoking.update(
                (subject, i) for subject, i in acl if i == item_id and subject not in new.recipients
            )
    return tuple(sorted(retiring)), tuple(sorted(revoking))


def plan_rotation(conn, old_target, new_target, old_catalog, new_catalog, rotation, manifest_sha):
    ensure_catalogs(old_target, new_target, old_catalog, new_catalog, rotation)
    marker = assert_target(conn, old_target)
    if marker["generation"] != rotation.generation:
        raise ValueError("Stale rotation generation")
    if conn.scalar(
        select(events.c.operation).where(events.c.operation == rotation.operation)
    ) or conn.scalar(
        select(tombs.c.key).where(tombs.c.kind == "catalog", tombs.c.key == rotation.new_sha)
    ):
        raise ValueError("Previously used rotation or retired catalog")
    # Fixed trusted profile: retire/revoke must equal, not merely overlap, computed
    # withdrawals. No new grants even if catalog adds recipients or slices.
    retired, revoked = withdrawals(conn, old_catalog, new_catalog)
    if (retired, revoked) != (rotation.retire, rotation.revoke):
        raise ValueError("Explicit withdrawal set does not match reviewed scope")
    request = Request(
        rotation.operation,
        rotation.generation,
        old_target.policy_sha,
        (),
        rotation.revoke,
        rotation.retire,
        (),
    )
    diff = build_change(conn, request)
    now = int(time.time())
    return {
        "format": 1,
        "operation": rotation.operation,
        "kind": "catalog_rotation",
        "old_target_sha": old_target.fingerprint,
        "new_target_sha": new_target.fingerprint,
        "deployment": old_target.deployment,
        "generation": marker["generation"],
        "old_catalog_sha": old_catalog.sha,
        "new_catalog_sha": new_catalog.sha,
        "catalog_id": old_catalog.id,
        "old_revision": old_catalog.revision,
        "new_revision": new_catalog.revision,
        "old_policy_sha": old_target.policy_sha,
        "new_policy_sha": new_target.policy_sha,
        "manifest_sha": manifest_sha,
        "created": now,
        "expires": now + 300,
        "snapshot_sha": snapshot(conn, marker),
        "diff": diff,
    }


def apply_rotation(
    conn,
    old_target,
    new_target,
    old_catalog,
    new_catalog,
    rotation,
    manifest_sha,
    plan,
    approved_sha,
):
    if plan_digest(plan) != hexhash(approved_sha):
        raise ValueError("Unapproved rotation plan")
    assert_target(conn, old_target)
    conn.execute(text("SELECT pg_advisory_xact_lock(884561227)"))
    conn.exec_driver_sql("LOCK TABLE " + ",".join(TABLES) + " IN SHARE ROW EXCLUSIVE MODE")
    marker = assert_target(conn, old_target)
    if (
        type(plan.get("expires")) is not int
        or type(plan.get("created")) is not int
        or not plan["created"] <= int(time.time()) <= plan["expires"]
        or not 1 <= plan["expires"] - plan["created"] <= 600
    ):
        raise ValueError("Expired rotation plan")
    fresh = plan_rotation(
        conn, old_target, new_target, old_catalog, new_catalog, rotation, manifest_sha
    )
    fresh["created"], fresh["expires"] = plan["created"], plan["expires"]
    if fresh != plan:
        raise ValueError("Rotation snapshot or approval changed")
    _, _, _, before = live_state(conn)
    request = Request(
        rotation.operation,
        rotation.generation,
        old_target.policy_sha,
        (),
        rotation.revoke,
        rotation.retire,
        (),
    )
    generation = marker["generation"] + 1
    mutate(conn, request, fresh["diff"], generation)
    conn.execute(insert(tombs).values(kind="catalog", key=rotation.old_sha, generation=generation))
    # Fail the whole transaction if an unexpected grant remains or was added.
    _, _, _, after = live_state(conn)
    expected = {
        (p, i) for p, i in before if i not in rotation.retire and (p, i) not in rotation.revoke
    }
    if after != expected or withdrawals(conn, new_catalog, new_catalog) != ((), ()):
        raise ValueError("Unexpected postrotation rights")
    receipt = {
        "status": "rotated",
        "generation": generation,
        "operation": rotation.operation,
        "manifest_sha": manifest_sha,
        "plan_sha": approved_sha,
        "transition": {
            key: fresh[key]
            for key in (
                "deployment",
                "catalog_id",
                "old_catalog_sha",
                "new_catalog_sha",
                "old_revision",
                "new_revision",
                "old_policy_sha",
                "new_policy_sha",
            )
        },
        "diff": fresh["diff"],
    }
    conn.execute(
        insert(events).values(
            operation=rotation.operation,
            generation=generation,
            manifest_sha=manifest_sha,
            plan_sha=approved_sha,
            receipt=canonical(receipt).decode(),
        )
    )
    conn.execute(
        update(state)
        .where(state.c.singleton == 1)
        .values(generation=generation, policy_sha=new_target.policy_sha)
    )
    assert_target(conn, new_target)
    return receipt
