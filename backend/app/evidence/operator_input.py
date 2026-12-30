"""Strict private operator inputs. No I/O on import, no model or network."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path

from .service import Evidence

# Explicit isolated operator candidate; never a caller-provided numeric limit.
WIDE_REVIEW_PROFILE = "reviewed-catalog-32-v1"
WIDE_REVIEW_SOURCE_LIMIT = 32


def canonical(value) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def exact_dict(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys.split()):
        raise ValueError("Unexpected input fields")
    return value


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate input key")
        result[key] = value
    return result


def local_file(path: Path, limit: int) -> bytes:
    # The caller selects a private path. Never follow the final-component symlink.
    flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
        | getattr(os, "O_BINARY", 0)
    )
    with os.fdopen(os.open(path, flags), "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError("Invalid operator file")
        if os.name == "posix" and (info.st_uid != os.getuid() or info.st_mode & 0o022):
            raise ValueError("Unsafe operator file")
        data = handle.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Oversize operator file")
        return data


def read_object(path, limit=1_048_576):
    data = local_file(Path(path), limit)
    return json.loads(
        data,
        object_pairs_hook=unique_pairs,
        parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Nonfinite value")),
    ), sha(data)


def hexhash(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("Invalid SHA256")
    return value


def uid(value):
    if not isinstance(value, str) or str(uuid.UUID(value)) != value:
        raise ValueError("Invalid UUID")
    return value


def token(value, pattern=r"[a-zA-Z0-9][a-zA-Z0-9_.:@-]{0,127}"):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError("Invalid identifier")
    return value


def positive(value):
    if type(value) is not int or value < 1:
        raise ValueError("Expected positive integer")
    return value


def principals(values, allowed):
    if not isinstance(values, list) or not 1 <= len(values) <= 100:
        raise ValueError("Explicit allowed principals required")
    result = [token(p) for p in values]
    if len(set(result)) != len(result) or not set(result) <= allowed:
        raise ValueError("Unapproved principal")
    return tuple(sorted(result))


@dataclass(frozen=True)
class Excerpt:
    evidence: Evidence
    document_hash: str
    page_count: int
    callers: tuple[str, ...]
    kind: str
    approval: dict | None = None

    @property
    def document_id(self):
        return sha(canonical([self.kind, self.evidence.source, self.document_hash]))[:32]

    @property
    def chunk_id(self):
        return sha(
            canonical([self.document_id, self.evidence.locator, sha(self.evidence.text.encode())])
        )

    def fingerprint(self):
        result = {
            "item_id": self.evidence.id,
            "source": self.evidence.source,
            "edition": self.evidence.edition,
            "location": self.evidence.locator,
            "text_sha256": sha(self.evidence.text.encode()),
            "document_hash": self.document_hash,
            "callers": list(self.callers),
            "kind": self.kind,
        }
        if self.approval is not None:
            result["approval"] = self.approval
        return result


@dataclass(frozen=True)
class Request:
    operation: str
    expected_generation: int
    policy_sha: str
    edits: tuple[Excerpt, ...]
    revoke: tuple[tuple[str, str], ...]
    retire: tuple[str, ...]
    replace: tuple[tuple[str, str], ...]


def synthetic(row, allowed):
    exact_dict(row, "kind source version location text text_sha256 principals rights")
    if row["rights"] != "operator-authored-synthetic-CC0-explicit-transfer":
        raise ValueError("Synthetic authorization required")
    source = token(row["source"], r"synthetic-[a-z0-9-]{1,80}")
    version = token(row["version"])
    location = token(row["location"])
    body = row["text"]
    if (
        not isinstance(body, str)
        or not body.strip()
        or len(body) > 3600
        or sha(body.encode()) != hexhash(row["text_sha256"])
    ):
        raise ValueError("Synthetic excerpt digest mismatch")
    # Fictional document identity, not a claim about actual source-file SHA.
    digest = sha(canonical([source, version]))
    item = Evidence(
        source,
        digest,
        "synthetic:" + location,
        "Operator synthetic fixture " + source,
        body,
        "http://127.0.0.1/synthetic/" + source,
        1,
        attribution="Operator-authored synthetic fixture. CC0 declaration.",
        license_url="https://creativecommons.org/publicdomain/zero/1.0/",
    )
    return Excerpt(item, digest, 1, principals(row["principals"], allowed), "synthetic")


def parse_request(raw, allowed, licensed_loader=None, *, reviewed_loader=None):
    exact_dict(raw, "format operation expected_generation policy_sha add revoke retire replace")
    if (
        raw["format"] != 1
        or type(raw["format"]) is not int
        or type(raw["expected_generation"]) is not int
        or raw["expected_generation"] < 0
    ):
        raise ValueError("Invalid manifest version/state")
    for key in ("add", "revoke", "retire", "replace"):
        if not isinstance(raw[key], list) or len(raw[key]) > 300:
            raise ValueError("Invalid manifest action count")
    if not any(raw[k] for k in ("add", "revoke", "retire", "replace")):
        raise ValueError("Empty change")
    edits = []
    for row in raw["add"]:
        if not isinstance(row, dict):
            raise ValueError("Invalid addition")
        if reviewed_loader is not None:
            edits.append(reviewed_loader(row, allowed))
        elif row.get("kind") == "synthetic":
            edits.append(synthetic(row, allowed))
        elif row.get("kind") == "licensed" and licensed_loader is not None:
            edits.append(licensed_loader(row, allowed))
        else:
            raise ValueError("Unrecognized rights provenance")

    def evidence_id(v):
        return token(v, r"ev1_[a-f0-9]{64}")

    revoke = []
    for row in raw["revoke"]:
        exact_dict(row, "principal item_id")
        revoke.append((principals([row["principal"]], allowed)[0], evidence_id(row["item_id"])))
    replace = []
    for row in raw["replace"]:
        exact_dict(row, "source old_edition")
        replace.append((token(row["source"]), hexhash(row["old_edition"])))
    retire = tuple(evidence_id(v) for v in raw["retire"])
    for seq in ([x.evidence.id for x in edits], revoke, retire, [x[0] for x in replace]):
        if len(seq) != len(set(seq)):
            raise ValueError("Duplicate action")
    return Request(
        uid(raw["operation"]),
        raw["expected_generation"],
        hexhash(raw["policy_sha"]),
        tuple(edits),
        tuple(sorted(revoke)),
        tuple(sorted(retire)),
        tuple(sorted(replace)),
    )
