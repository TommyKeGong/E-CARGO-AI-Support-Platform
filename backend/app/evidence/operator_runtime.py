"""Local-only candidate DB operator. Never imported by normal MCP runtime."""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import (
    BigInteger,
    Column,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    delete,
    func,
    insert,
    select,
    text,
    update,
)
from sqlalchemy.engine import URL

from .excerpt_embeddings import _check_lifecycle, vectors
from .operator_input import (
    WIDE_REVIEW_PROFILE,
    WIDE_REVIEW_SOURCE_LIMIT,
    canonical,
    exact_dict,
    hexhash,
    read_object,
    sha,
    token,
    uid,
)
from .sql_repository import chunks, decoded, exports, grants, papers, permitted_select

operator_metadata = MetaData()
state = Table(
    "mcp_operator_state",
    operator_metadata,
    Column("singleton", Integer, primary_key=True),
    Column("deployment", String(36), nullable=False),
    Column("policy_sha", String(64), nullable=False),
    Column("generation", BigInteger, nullable=False),
)
events = Table(
    "mcp_operator_events",
    operator_metadata,
    Column("operation", String(36), primary_key=True),
    Column("generation", BigInteger, unique=True, nullable=False),
    Column("manifest_sha", String(64), nullable=False),
    Column("plan_sha", String(64), nullable=False),
    Column("receipt", Text, nullable=False),
)
tombs = Table(
    "mcp_operator_tombstones",
    operator_metadata,
    Column("kind", String(16), primary_key=True),
    Column("key", String(512), primary_key=True),
    Column("generation", BigInteger, nullable=False),
)
# All test database corpus tables are owned by a local preprovisioner. Unexpected
# sections/legacy embeddings are flagged rather than read; never a corpus copier.
TABLES = (
    "mcp_operator_state",
    "mcp_operator_events",
    "mcp_operator_tombstones",
    "papers",
    "paper_chunks",
    "paper_sections",
    "chunk_embeddings",
    "mcp_evidence_releases",
    "mcp_evidence_grants",
    "mcp_excerpt_vectors",
)


@dataclass(frozen=True)
class Target:
    deployment: str
    port: int
    database: str
    operator: str
    reader: str
    allowed: frozenset[str]
    policy_sha: str
    fingerprint: str
    review_catalog_sha: str | None = None
    review_profile: str | None = None


def target_from_file(path: Path, *, candidate_reviewed_32=False):
    raw, digest = read_object(path)
    fields = "format deployment host port database operator reader allowed_principals"
    profile = raw.get("format") if isinstance(raw, dict) else None
    if profile in (2, 3):
        fields += " review_catalog_sha"
    if profile == 3:
        fields += " review_profile"
    exact_dict(raw, fields)
    wide = raw.get("review_profile")
    if (
        profile == 3
        and (candidate_reviewed_32 is not True or wide != WIDE_REVIEW_PROFILE)
        or profile != 3
        and candidate_reviewed_32
    ):
        raise ValueError("Explicit matching candidate target and operator opt-in required")
    review = hexhash(raw["review_catalog_sha"]) if profile in (2, 3) else None
    deployment = uid(raw["deployment"])
    role_pattern = r"mcp_(?:op|read)_[a-f0-9]{12}"
    user = token(raw["operator"], role_pattern)
    reader = token(raw["reader"], role_pattern)
    if (
        raw["format"] not in (1, 2, 3)
        or type(raw["format"]) is not int
        or raw["host"] != "127.0.0.1"
        or type(raw["port"]) is not int
        or not 1 <= raw["port"] <= 65535
        or raw["database"] != "mcp_candidate_" + deployment.replace("-", "")
        or not user.startswith("mcp_op_")
        or not reader.startswith("mcp_read_")
    ):
        raise ValueError("Not an explicitly isolated candidate target")
    allowed = raw["allowed_principals"]
    if (
        not isinstance(allowed, list)
        or not 1 <= len(allowed) <= 100
        or len(allowed) != len(set(token(p) for p in allowed))
    ):
        raise ValueError("Invalid preapproved principal set")
    # Fingerprint includes raw target bytes as well as endpoint, roles and policy.
    return Target(
        deployment,
        raw["port"],
        raw["database"],
        user,
        reader,
        frozenset(allowed),
        sha(
            canonical(
                ["operator-policy-v1", sorted(allowed)]
                if review is None
                else (
                    ["operator-policy-v3", sorted(allowed), review, wide, WIDE_REVIEW_SOURCE_LIMIT]
                    if wide
                    else ["operator-policy-v2", sorted(allowed), review]
                )
            )
        ),
        digest,
        review,
        wide,
    )


def engine_for(target):
    password = os.environ.get("MCP_OPERATOR_PASSWORD")
    if not password:
        raise ValueError("Dedicated local operator credential required")
    return create_engine(
        URL.create(
            "postgresql+psycopg",
            username=target.operator,
            password=password,
            host="127.0.0.1",
            port=target.port,
            database=target.database,
        ),
        hide_parameters=True,
        connect_args={
            "options": "-csearch_path=public -cstatement_timeout=30000 -clock_timeout=10000"
        },
    )


def assert_target(conn, target):
    row = conn.execute(
        text("""SELECT current_database(), current_user, host(inet_server_addr()),
        inet_server_port(), current_setting('search_path'), rolsuper, rolcreaterole, rolcreatedb,
        rolreplication, rolbypassrls FROM pg_roles WHERE rolname=current_user""")
    ).one()
    if tuple(row) != (
        target.database,
        target.operator,
        "127.0.0.1",
        target.port,
        "public",
        False,
        False,
        False,
        False,
        False,
    ):
        raise ValueError("Target boundary mismatch")
    # No DDL or marker creation here. Reader must exist and not own/dml the candidate.
    reader = conn.execute(
        text("""SELECT rolsuper, rolcreaterole, rolcreatedb, rolreplication,
        rolbypassrls, EXISTS (SELECT 1 FROM pg_auth_members WHERE member=r.oid),
        has_database_privilege(r.rolname,current_database(),'CREATE,TEMP'),
        EXISTS (SELECT 1 FROM pg_database WHERE datname=current_database() AND datdba=r.oid),
        EXISTS (SELECT 1 FROM pg_namespace n
           WHERE n.nspname NOT IN ('pg_catalog','information_schema')
           AND n.nspname NOT LIKE 'pg_%'
           AND (n.nspowner=r.oid OR has_schema_privilege(r.rolname,n.oid,'CREATE'))),
        NOT COALESCE('default_transaction_read_only=on'=ANY(rolconfig),False)
        FROM pg_roles r WHERE rolname=:reader"""),
        {"reader": target.reader},
    ).one_or_none()
    if reader is None or any(reader):
        raise ValueError("Reader role is not isolated")
    if conn.scalar(
        text("""SELECT EXISTS (
        SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE 'pg_%'
        AND (c.relowner=(SELECT oid FROM pg_roles WHERE rolname=:reader)
        OR CASE WHEN c.relkind IN ('r','p','v','m','f') THEN
         has_table_privilege(:reader,c.oid,'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
         OR has_any_column_privilege(:reader,c.oid,'INSERT,UPDATE,REFERENCES')
        WHEN c.relkind='S' THEN has_sequence_privilege(:reader,c.oid,'USAGE,UPDATE')
        ELSE FALSE END))"""),
        {"reader": target.reader},
    ):
        raise ValueError("Reader can mutate candidate objects")
    required = {
        "papers",
        "paper_chunks",
        "mcp_evidence_releases",
        "mcp_evidence_grants",
        "mcp_excerpt_vectors",
    }
    for name in TABLES:
        row = conn.execute(
            text("""SELECT relkind, has_table_privilege(:reader,oid,'SELECT')
            FROM pg_class WHERE oid=to_regclass(:name)"""),
            {"reader": target.reader, "name": "public." + name},
        ).one_or_none()
        if row is None or row[0] not in ("r", "p") or (name in required and not row[1]):
            raise ValueError("Candidate reader relation missing")
    if conn.scalar(
        text("""SELECT EXISTS (SELECT 1 FROM pg_auth_members m JOIN pg_roles r ON m.member=r.oid
        WHERE r.rolname=current_user) OR current_user <> session_user""")
    ):
        raise ValueError("Operator must be a dedicated direct login")
    _check_lifecycle(conn)
    marker = conn.execute(select(state)).mappings().all()
    if (
        len(marker) != 1
        or marker[0]["singleton"] != 1
        or marker[0]["deployment"] != target.deployment
        or marker[0]["policy_sha"] != target.policy_sha
    ):
        raise ValueError("Preprovisioned marker mismatch")
    return dict(marker[0])


def stable_rows(conn, table, *, hash_fields=()):
    rows = []
    for raw in conn.execute(select(table).limit(10001)).mappings():
        row = dict(raw)
        for key in hash_fields:
            value = row.pop(key)
            row[key + "_digest"] = sha(str(value).encode()) if value is not None else None
        # Timestamp and opaque embedding fields need only a stable local fingerprint.
        rows.append(
            {
                key: value
                if value is None or isinstance(value, (str, int, bool, list, float))
                else str(value)
                for key, value in row.items()
            }
        )
    if len(rows) > 10000:
        raise ValueError("Operator snapshot capacity exceeded")
    return sorted(rows, key=canonical)


def snapshot(conn, marker):
    # No read of unrelated full corpus tables; require they are empty.
    for table in ("paper_sections", "chunk_embeddings"):
        if conn.scalar(text(f"SELECT EXISTS (SELECT 1 FROM {table})")):
            raise ValueError("Candidate has unexpected legacy content")
    # Integrity fingerprint includes all core rows, source metadata and live bytes;
    # only hash leaves this process, not raw evidence.
    doc = {
        t.name: stable_rows(
            conn,
            t,
            hash_fields=("chunk_text", "embedding")
            if t is chunks
            else ("embedding",)
            if t is vectors
            else (),
        )
        for t in (papers, chunks, exports, grants, vectors, events, tombs)
    }
    # Equality to dry-run trigger definitions is not a proof of their correctness.
    # Snapshot trigger definitions and table constraints, so an operator cannot
    # apply a plan based on prior SQL layout. Marker validation precedes this read.
    ddl = conn.execute(
        text("""SELECT c.relname,t.tgname,pg_get_triggerdef(t.oid),
        pg_get_functiondef(t.tgfoid),t.tgenabled FROM pg_trigger t
        JOIN pg_class c ON c.oid=t.tgrelid
        JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'
        AND c.relname=ANY(:tables) AND NOT t.tgisinternal ORDER BY 1,2"""),
        {"tables": list(TABLES)},
    ).all()
    constraints = conn.execute(
        text("""SELECT c.relname, k.conname,pg_get_constraintdef(k.oid)
        FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid
        JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'
        AND c.relname=ANY(:tables) ORDER BY 1,2"""),
        {"tables": list(TABLES)},
    ).all()
    return sha(canonical([marker, doc, [list(x) for x in ddl], [list(x) for x in constraints]]))


def build_change(conn, request):
    live = {r["item_id"]: dict(r) for r in conn.execute(select(exports)).mappings()}
    acl = {(r.principal, r.item_id) for r in conn.execute(select(grants))}
    dead = {(r.kind, r.key) for r in conn.execute(select(tombs))}
    heads = {}
    for row in live.values():
        old = heads.setdefault(row["source_key"], row["edition"])
        if old != row["edition"]:
            raise ValueError("Multiple source heads")
    retired = set(request.retire)
    for source, edition in request.replace:
        if heads.get(source) != edition:
            raise ValueError("Prior version mismatch")
        replacements = [x for x in request.edits if x.evidence.source == source]
        if not replacements or any(x.evidence.edition == edition for x in replacements):
            raise ValueError("Fresh replacement edition required")
        retired.update(k for k, v in live.items() if v["source_key"] == source)
    if not retired <= live.keys():
        raise ValueError("Unknown retirement")
    revoke = set(request.revoke)
    if any(key not in acl or key[1] in retired for key in revoke):
        raise ValueError("Unknown or overlapping revocation")
    # Retiring every active excerpt for a source permanently retires its edition.
    dead_versions = sorted(
        {
            (v["source_key"], v["edition"])
            for k, v in live.items()
            if k in retired
            and all(
                other in retired
                for other, ov in live.items()
                if ov["source_key"] == v["source_key"]
            )
        }
    )
    reviewed_history = None
    if any(edit.approval is not None for edit in request.edits):
        from .approval_history import ScanBudget, audit_fingerprints

        reviewed_history = audit_fingerprints(conn, events, dead)
        history_budget = ScanBudget()
    for edit in request.edits:
        e = edit.evidence
        if ("content", e.source + "|" + e.edition + "|" + sha(e.text.encode())) in dead:
            raise ValueError("Retired exact content")
        if edit.approval is not None:
            from .approval_history import reject_duplicate_withdrawn

            reject_duplicate_withdrawn(
                edit, reviewed_history, dead, retired, revoke, history_budget
            )
        if (
            e.id in live
            or ("item", e.id) in dead
            or ("version", e.source + "|" + e.edition) in dead
        ):
            raise ValueError("Duplicate/retired excerpt or edition")
        if (
            heads.get(e.source) not in (None, e.edition)
            and (e.source, heads[e.source]) not in request.replace
        ):
            raise ValueError("Explicit version replacement required")
        if (e.source, e.edition) in dead_versions or any(
            ("grant", p + "|" + e.id) in dead for p in edit.callers
        ):
            raise ValueError("Revoked permission cannot be reintroduced")

    def overlaps(a, b):
        if a == b:
            return True
        ma, mb = re.fullmatch(r"p(\d+):(\d+)-(\d+)", a), re.fullmatch(r"p(\d+):(\d+)-(\d+)", b)
        return bool(
            ma and mb and ma[1] == mb[1] and int(ma[2]) < int(mb[3]) and int(mb[2]) < int(ma[3])
        )

    locators = {}
    for kind, key in dead:
        if kind == "location":
            source, edition, locator = key.split("|", 2)
            locators.setdefault((source, edition), []).append(locator)
    for k, v in live.items():
        locators.setdefault((v["source_key"], v["edition"]), []).append(v["locator"])
    by_source = {}
    for edit in request.edits:
        e = edit.evidence
        locs = locators.setdefault((e.source, e.edition), [])
        if any(overlaps(e.locator, other) for other in locs):
            raise ValueError("Conflicting excerpt location")
        locs.append(e.locator)
        if by_source.setdefault(e.source, e.edition) != e.edition:
            raise ValueError("Multiple source versions in one plan")
    return {
        "add": sorted((x.fingerprint() for x in request.edits), key=lambda r: r["item_id"]),
        "revoke": [list(r) for r in sorted(revoke)],
        "retire": sorted(retired),
        "retire_versions": [list(v) for v in dead_versions],
    }


def create_plan(conn, target, request, manifest_sha, ttl=300):
    marker = assert_target(conn, target)
    if (
        request.expected_generation != marker["generation"]
        or request.policy_sha != marker["policy_sha"]
    ):
        raise ValueError("Stale generation or policy")
    if conn.scalar(select(events.c.operation).where(events.c.operation == request.operation)):
        raise ValueError("Operation already recorded")
    now = int(time.time())
    diff = build_change(conn, request)
    return {
        "format": 1,
        "target_sha": target.fingerprint,
        "deployment": target.deployment,
        "generation": marker["generation"],
        "manifest_sha": manifest_sha,
        "policy_sha": marker["policy_sha"],
        "operation": request.operation,
        "created": now,
        "expires": now + ttl,
        "snapshot_sha": snapshot(conn, marker),
        "diff": diff,
    } | (
        {"review_profile": target.review_profile, "source_limit": WIDE_REVIEW_SOURCE_LIMIT}
        if target.review_profile
        else {}
    )


def plan_digest(plan):
    return sha(canonical(plan))


def add_excerpt(conn, edit):
    e = edit.evidence
    existing = (
        conn.execute(select(papers).where(papers.c.document_id == edit.document_id))
        .mappings()
        .one_or_none()
    )
    if existing is None:
        conn.execute(
            insert(papers).values(
                document_id=edit.document_id,
                title=e.title,
                doi=e.doi,
                source_filename=e.source + (".pdf" if edit.kind == "licensed" else ".synthetic"),
                content_hash=edit.document_hash,
                page_count=edit.page_count,
                rights_status="approved_excerpt_only",
            )
        )
    elif (existing["content_hash"], existing["page_count"], existing["doi"], existing["title"]) != (
        edit.document_hash,
        edit.page_count,
        e.doi,
        e.title,
    ):
        raise ValueError("Document identity conflict")
    ordinal = conn.scalar(
        select(func.max(chunks.c.chunk_index)).where(chunks.c.document_id == edit.document_id)
    )
    conn.execute(
        insert(chunks).values(
            chunk_id=edit.chunk_id,
            document_id=edit.document_id,
            chunk_index=0 if ordinal is None else ordinal + 1,
            chunk_text=e.text,
            pdf_page_index=e.page - 1,
            pdf_page_number=e.page,
        )
    )
    conn.execute(
        insert(exports).values(
            item_id=e.id,
            document_id=edit.document_id,
            document_hash=edit.document_hash,
            chunk_id=edit.chunk_id,
            start_char=0,
            char_count=len(e.text),
            source_key=e.source,
            edition=e.edition,
            locator=e.locator,
            title=e.title,
            canonical_url=e.url,
            doi=e.doi,
            attribution=e.attribution,
            license_url=e.license_url,
            external_transfer=True,
        )
    )
    for caller in edit.callers:
        conn.execute(insert(grants).values(principal=caller, item_id=e.id))
        row = conn.execute(permitted_select(caller, item_id=e.id)).mappings().one()
        if decoded(row) != e:
            raise ValueError("New evidence does not round-trip")


def mutate(conn, request, diff, next_generation):
    def bury(kind, key):
        conn.execute(insert(tombs).values(kind=kind, key=key, generation=next_generation))

    for caller, item in diff["revoke"]:
        conn.execute(delete(grants).where(grants.c.principal == caller, grants.c.item_id == item))
        bury("grant", caller + "|" + item)
    for item in diff["retire"]:
        row = conn.execute(select(exports).where(exports.c.item_id == item)).mappings().one()
        conn.execute(delete(grants).where(grants.c.item_id == item))
        conn.execute(delete(exports).where(exports.c.item_id == item))
        bury("item", item)
        bury("location", row["source_key"] + "|" + row["edition"] + "|" + row["locator"])
        conn.execute(delete(chunks).where(chunks.c.chunk_id == row["chunk_id"]))
        if not conn.scalar(
            select(func.count())
            .select_from(chunks)
            .where(chunks.c.document_id == row["document_id"])
        ):
            conn.execute(delete(papers).where(papers.c.document_id == row["document_id"]))
    for source, edition in diff["retire_versions"]:
        bury("version", source + "|" + edition)
    for edit in request.edits:
        add_excerpt(conn, edit)
    for caller, item in diff["revoke"]:
        if (
            conn.execute(permitted_select(caller, item_id=item)).first()
            or conn.execute(
                select(vectors).where(vectors.c.principal == caller, vectors.c.item_id == item)
            ).first()
        ):
            raise ValueError("Revoked item remains present")
    for item in diff["retire"]:
        if (
            conn.execute(select(grants).where(grants.c.item_id == item)).first()
            or conn.execute(select(vectors).where(vectors.c.item_id == item)).first()
        ):
            raise ValueError("Retired item remains present")


def apply(conn, target, request, manifest_sha, plan, approved_sha):
    # Caller controls single transaction. All locks held until commit or rollback.
    if plan_digest(plan) != hexhash(approved_sha):
        raise ValueError("Plan hash mismatch")
    assert_target(conn, target)
    conn.execute(text("SELECT pg_advisory_xact_lock(884561227)"))
    conn.exec_driver_sql("LOCK TABLE " + ",".join(TABLES) + " IN SHARE ROW EXCLUSIVE MODE")
    marker = assert_target(conn, target)
    existing = (
        conn.execute(select(events).where(events.c.operation == request.operation))
        .mappings()
        .one_or_none()
    )
    if existing:
        if existing["manifest_sha"] != manifest_sha or existing["plan_sha"] != approved_sha:
            raise ValueError("Conflicting historical operation")
        return {
            "status": "historical_noop",
            "receipt": json.loads(existing["receipt"]),
            "current_generation": marker["generation"],
        }
    if (
        type(plan.get("expires")) is not int
        or type(plan.get("created")) is not int
        or not plan["created"] <= int(time.time()) <= plan["expires"]
        or not 1 <= plan["expires"] - plan["created"] <= 600
    ):
        raise ValueError("Expired or malformed plan")
    fresh = create_plan(conn, target, request, manifest_sha)
    fresh["created"], fresh["expires"] = plan["created"], plan["expires"]
    if fresh != plan:
        raise ValueError("Stale plan or changed inputs")
    generation = marker["generation"] + 1
    mutate(conn, request, fresh["diff"], generation)
    receipt = {
        "status": "applied",
        "generation": generation,
        "operation": request.operation,
        "manifest_sha": manifest_sha,
        "plan_sha": approved_sha,
        "diff": fresh["diff"],
    } | (
        {"review_profile": target.review_profile, "source_limit": WIDE_REVIEW_SOURCE_LIMIT}
        if target.review_profile
        else {}
    )
    conn.execute(
        insert(events).values(
            operation=request.operation,
            generation=generation,
            manifest_sha=manifest_sha,
            plan_sha=approved_sha,
            receipt=canonical(receipt).decode(),
        )
    )
    conn.execute(update(state).where(state.c.singleton == 1).values(generation=generation))
    return receipt
