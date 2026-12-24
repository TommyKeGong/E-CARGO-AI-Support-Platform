"""Opt-in local recipient permission operator; never loaded by MCP runtime."""

from __future__ import annotations

import time
from pathlib import Path

from sqlalchemy import BigInteger, Column, Integer, MetaData, String, Table, select, text

from .candidate_runtime import read_settings
from .operator_input import canonical, exact_dict, hexhash, read_object, sha, token, uid
from .operator_runtime import TABLES, assert_target, snapshot, stable_rows
from .recipient_access import (
    BINDING_BASIS,
    TRANSFER_PERMISSION,
    bindings,
    transfers,
)
from .sql_repository import decoded, exports, permitted_select

metadata = MetaData()
state = Table(
    "mcp_recipient_operator_state",
    metadata,
    Column("singleton", Integer, primary_key=True),
    Column("deployment", String(36), nullable=False),
    Column("authority_sha", String(64), nullable=False),
    Column("generation", BigInteger, nullable=False),
)
audit = Table(
    "mcp_recipient_operator_audit",
    metadata,
    Column("operation", String(36), primary_key=True),
    Column("generation", BigInteger, unique=True, nullable=False),
    Column("authority_sha", String(64), nullable=False),
    Column("manifest_sha", String(64), nullable=False),
    Column("plan_sha", String(64), nullable=False),
    Column("actions_sha", String(64), nullable=False),
)
TABLE_NAMES = (bindings.name, transfers.name, state.name, audit.name)
BIND_KEYS = (
    "binding_id issuer audience client_id recipient_id basis "
    "attestation_sha256 active starts_at expires_at"
)
TRANSFER_KEYS = (
    "binding_id recipient_id issuer audience client_id principal item_id "
    "edition document_hash locator excerpt_sha256 permission "
    "authority_sha256 active starts_at expires_at"
)


def provision(engine, deployment, authority_sha):
    """Explicit, separately approved owner bootstrap; never CLI or runtime auto-DDL."""
    if engine.dialect.name != "postgresql" or hexhash(authority_sha) == "0" * 64:
        raise ValueError("Invalid isolated provisioning")
    with engine.begin() as conn:
        metadata.create_all(conn)
        conn.execute(
            state.insert().values(
                singleton=1, deployment=uid(deployment), authority_sha=authority_sha, generation=0
            )
        )


def require(condition):
    if not condition:
        raise ValueError("Recipient operator policy rejected")


def proof(path, digest, config, target, transport):
    doc, actual = read_object(path)
    require(actual == hexhash(digest) and actual != "0" * 64)
    exact_dict(doc, "format deployment config_sha expires authority_reference_sha actions")
    require(type(doc["format"]) is int and doc["format"] == 1)
    require(doc["deployment"] == target.deployment)
    require(hexhash(doc["authority_reference_sha"]) != "0" * 64)
    require(type(doc["expires"]) is int and doc["expires"] > int(time.time()))
    _, cfg_sha = read_object(config)
    require(cfg_sha == hexhash(doc["config_sha"]))
    settings = read_settings(Path(config), transport_profile=transport)
    require(read_object(config)[1] == cfg_sha)
    require(
        settings.recipient_profile == "recipient-bound-v1" and settings.db_role == target.reader
    )
    require(isinstance(doc["actions"], list) and 1 <= len(doc["actions"]) <= 100)
    actions = {}
    for action in doc["actions"]:
        exact_dict(
            action,
            "kind row"
            if action.get("kind") in ("bind", "withdraw-binding")
            else "kind row start_char char_count",
        )
        kind = action["kind"]
        require(kind in ("bind", "withdraw-binding", "transfer", "withdraw-transfer"))
        row = action["row"]
        exact_dict(row, BIND_KEYS if kind in ("bind", "withdraw-binding") else TRANSFER_KEYS)
        require(row["issuer"] == settings.issuer and row["audience"] == settings.resource)
        require(row["client_id"] in settings.clients)
        token(row["recipient_id"], r"[a-zA-Z0-9][a-zA-Z0-9._:@-]{0,255}")
        require(hexhash(row["binding_id"]) != "0" * 64)
        require(row["active"] is True)
        require(type(row["starts_at"]) is int and type(row["expires_at"]) is int)
        require(0 < row["starts_at"] < row["expires_at"])
        # A previously approved row may still be explicitly withdrawn after
        # its expiry; unused historical grant actions do not block withdrawal.
        if not kind.startswith("withdraw-"):
            require(row["expires_at"] <= doc["expires"])
        if kind in ("bind", "withdraw-binding"):
            require(
                row["basis"] == BINDING_BASIS and hexhash(row["attestation_sha256"]) != "0" * 64
            )
        else:
            require(row["principal"] in target.allowed)
            require(
                row["permission"] == TRANSFER_PERMISSION
                and hexhash(row["authority_sha256"]) != "0" * 64
            )
            require(hexhash(row["document_hash"]) and hexhash(row["excerpt_sha256"]))
            token(row["item_id"], r"ev1_[a-f0-9]{64}")
            require(isinstance(row["edition"], str) and 1 <= len(row["edition"]) <= 256)
            require(isinstance(row["locator"], str) and 1 <= len(row["locator"]) <= 256)
            require(type(action["start_char"]) is int and action["start_char"] >= 0)
            require(type(action["char_count"]) is int and 1 <= action["char_count"] <= 3600)
        key = sha(canonical(action))
        require(key not in actions)
        actions[key] = action
    return doc, actions, actual


def request(path, authority_sha, allowed):
    doc, digest = read_object(path)
    exact_dict(doc, "format operation expected_generation authority_sha actions")
    require(type(doc["format"]) is int and doc["format"] == 1)
    uid(doc["operation"])
    require(type(doc["expected_generation"]) is int and doc["expected_generation"] >= 0)
    require(doc["authority_sha"] == authority_sha)
    ids = doc["actions"]
    require(isinstance(ids, list) and 1 <= len(ids) <= 100)
    require(len(ids) == len(set(hexhash(key) for key in ids)) and set(ids) <= allowed.keys())
    return doc, digest, [allowed[key] for key in ids]


def current(conn, target, authority_sha):
    base = assert_target(conn, target)
    # Reader must see the U1 permission relation, never the private U2
    # authority/generation/audit state (including column-level grants).
    for name in TABLE_NAMES:
        relation = conn.execute(
            text("""
            SELECT c.relkind, c.relowner=(SELECT oid FROM pg_roles WHERE rolname=:reader),
              has_table_privilege(:reader,c.oid,'SELECT'),
              has_any_column_privilege(:reader,c.oid,'SELECT')
            FROM pg_class c WHERE c.oid=to_regclass(:name)
        """),
            {"reader": target.reader, "name": "public." + name},
        ).one_or_none()
        require(relation is not None and relation[0] in ("r", "p") and not relation[1])
        if name in (bindings.name, transfers.name):
            require(relation[2])
        else:
            require(not relation[2] and not relation[3])
    rows = conn.execute(select(state)).mappings().all()
    require(len(rows) == 1)
    marker = dict(rows[0])
    require(marker["singleton"] == 1 and marker["deployment"] == target.deployment)
    require(marker["authority_sha"] == authority_sha)
    # Reuse the isolated H1b full candidate check. Only digests leave this process.
    ddl = conn.execute(
        text("""SELECT c.relname,t.tgname,pg_get_triggerdef(t.oid),
      pg_get_functiondef(t.tgfoid),t.tgenabled FROM pg_trigger t JOIN pg_class c
      ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='public' AND c.relname=ANY(:tables) AND NOT t.tgisinternal
      ORDER BY 1,2"""),
        {"tables": list(TABLE_NAMES)},
    ).all()
    constraints = conn.execute(
        text("""SELECT c.relname,k.conname,pg_get_constraintdef(k.oid)
      FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n
      ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relname=ANY(:tables)
      ORDER BY 1,2"""),
        {"tables": list(TABLE_NAMES)},
    ).all()
    return marker, sha(
        canonical(
            [
                snapshot(conn, base),
                marker,
                [stable_rows(conn, table) for table in (bindings, transfers, audit)],
                [list(row) for row in ddl],
                [list(row) for row in constraints],
            ]
        )
    )


def key_columns(table, row):
    return tuple(row[col.name] for col in table.primary_key)


def predicate(table, row):
    from sqlalchemy import and_

    return and_(*(col == row[col.name] for col in table.primary_key))


def check_actions(conn, actions):
    # Simulate the exact ordered change before writing. No implicit retry/upsert,
    # wildcard, binding replacement or revival of withdrawn permission.
    live = {
        table.name: {key_columns(table, row): row for row in stable_rows(conn, table)}
        for table in (bindings, transfers)
    }
    seen = set()
    for action in actions:
        kind, row = action["kind"], action["row"]
        table = bindings if kind in ("bind", "withdraw-binding") else transfers
        rows = live[table.name]
        key = key_columns(table, row)
        require((table.name, key) not in seen)
        seen.add((table.name, key))
        existing = rows.get(key)
        if kind.startswith("withdraw-"):
            require(existing == row)
            rows[key] = {**row, "active": False}
            continue
        require(existing is None)
        require(row["starts_at"] <= int(time.time()) < row["expires_at"])
        if kind == "bind":
            require(
                not any(
                    (x["issuer"], x["audience"], x["client_id"])
                    == (row["issuer"], row["audience"], row["client_id"])
                    for x in rows.values()
                )
            )
        else:
            binding = live[bindings.name].get((row["binding_id"],))
            require(binding is not None and binding["active"])
            require(
                all(
                    binding[field] == row[field]
                    for field in ("recipient_id", "issuer", "audience", "client_id")
                )
            )
            require(
                binding["starts_at"]
                <= row["starts_at"]
                < row["expires_at"]
                <= binding["expires_at"]
            )
            record = (
                conn.execute(permitted_select(row["principal"], item_id=row["item_id"]))
                .mappings()
                .one_or_none()
            )
            require(record is not None and decoded(record) is not None)
            release = (
                conn.execute(select(exports).where(exports.c.item_id == row["item_id"]))
                .mappings()
                .one()
            )
            require(
                all(
                    release[field] == row[field]
                    for field in ("edition", "document_hash", "locator")
                )
            )
            require(sha(record["passage"].encode()) == row["excerpt_sha256"])
            require(
                release["start_char"] == action["start_char"]
                and release["char_count"] == action["char_count"]
            )
        rows[key] = row


def make_plan(conn, target, authority, authority_sha, manifest, manifest_sha, actions):
    marker, fingerprint = current(conn, target, authority_sha)
    require(marker["generation"] == manifest["expected_generation"])
    require(
        not conn.scalar(select(audit.c.operation).where(audit.c.operation == manifest["operation"]))
    )
    check_actions(conn, actions)
    now = int(time.time())
    ends = [authority["expires"], now + 300]
    ends.extend(
        action["row"]["expires_at"]
        for action in actions
        if not action["kind"].startswith("withdraw-")
    )
    expires = min(ends)
    require(now < expires)
    return dict(
        format=1,
        operation=manifest["operation"],
        generation=marker["generation"],
        target=target.fingerprint,
        authority_sha=authority_sha,
        manifest_sha=manifest_sha,
        state_sha=fingerprint,
        actions=manifest["actions"],
        created=now,
        expires=expires,
    )


def apply(conn, target, authority, authority_sha, manifest, manifest_sha, actions, plan, approved):
    require(sha(canonical(plan)) == hexhash(approved))
    assert_target(conn, target)
    # Same shared H1b advisory lock and base relation locks; reader SELECT remains possible.
    conn.execute(text("SELECT pg_advisory_xact_lock(884561227)"))
    conn.exec_driver_sql(
        "LOCK TABLE " + ",".join((*TABLES, *TABLE_NAMES)) + " IN SHARE ROW EXCLUSIVE MODE"
    )
    now = int(time.time())
    require(type(plan.get("created")) is int and type(plan.get("expires")) is int)
    require(
        plan["created"] <= now < plan["expires"] <= min(plan["created"] + 300, authority["expires"])
    )
    fresh = make_plan(conn, target, authority, authority_sha, manifest, manifest_sha, actions)
    require(plan["expires"] <= fresh["expires"])
    fresh.update(created=plan["created"], expires=plan["expires"])
    require(fresh == plan)
    for action in actions:
        kind, row = action["kind"], action["row"]
        table = bindings if kind in ("bind", "withdraw-binding") else transfers
        if kind.startswith("withdraw-"):
            require(
                conn.execute(
                    table.update().where(predicate(table, row)).values(active=False)
                ).rowcount
                == 1
            )
        else:
            conn.execute(table.insert().values(**row))
    generation = plan["generation"] + 1
    conn.execute(
        audit.insert().values(
            operation=manifest["operation"],
            generation=generation,
            authority_sha=authority_sha,
            manifest_sha=manifest_sha,
            plan_sha=approved,
            actions_sha=sha(canonical(manifest["actions"])),
        )
    )
    require(
        conn.execute(
            state.update().where(state.c.singleton == 1).values(generation=generation)
        ).rowcount
        == 1
    )
    # Do not commit an authorization whose approved plan expired while operating.
    require(int(time.time()) < plan["expires"])
    return generation
