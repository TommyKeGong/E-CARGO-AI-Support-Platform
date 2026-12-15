"""Safe request diagnostics shared by the API and local Agent pipeline."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Literal
from uuid import uuid4

ErrorCategory = Literal[
    "RETRIEVAL_ERROR",
    "TOOL_ARGUMENT_ERROR",
    "DOCUMENT_RESOLUTION_ERROR",
    "PROVIDER_UNAVAILABLE",
    "PROVIDER_AUTHENTICATION_ERROR",
    "PROVIDER_RATE_LIMITED",
    "PROVIDER_TIMEOUT",
    "CONTEXT_LIMIT_EXCEEDED",
    "UNSUPPORTED_CAPABILITY",
    "INVALID_PROVIDER_REQUEST",
    "SAFETY_REFUSAL",
    "EXTERNAL_DATA_BLOCKED",
    "UNKNOWN_PROVIDER_ERROR",
    "AGENT_DEADLINE_EXCEEDED",
    "AGENT_LIMIT_EXCEEDED",
    "OUTPUT_TRUNCATED",
    "PROVIDER_OUTPUT_ERROR",
    "CITATION_VALIDATION_ERROR",
    "INSUFFICIENT_EVIDENCE",
    "DATABASE_UNAVAILABLE",
    "INTERNAL_ERROR",
]

_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,80}$")


def request_id(candidate: str | None = None) -> str:
    """Accept only a bounded correlation identifier; otherwise create one locally."""
    if candidate and _REQUEST_ID_PATTERN.fullmatch(candidate):
        return candidate
    return uuid4().hex


@lru_cache(maxsize=1)
def backend_build_id() -> str:
    """Hash runtime application source paths and bytes without exposing source or secrets."""
    app_root = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    for path in sorted(app_root.rglob("*.py")):
        digest.update(path.relative_to(app_root).as_posix().encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def emit_diagnostic(event: str, **fields: object) -> None:
    """Emit explicitly allowlisted caller fields as one structured JSON log line."""
    payload = {
        "event": event,
        "timestamp_utc": datetime.now(UTC).isoformat(),
        **fields,
    }
    sys.stdout.write(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"
    )
    sys.stdout.flush()
