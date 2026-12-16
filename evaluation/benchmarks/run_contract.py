"""Strict, local-only contracts for Phase 3.1A experiment evidence.

This module deliberately has no backend, environment, database, or network
dependencies. Hashes bind local records together; they are not access control.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, Collection, Mapping, Sequence


class ContractError(ValueError):
    """A sanitized contract failure with a stable reason code."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class Lane(StrEnum):
    ADVISOR = "ADVISOR"
    COPILOT = "COPILOT"


class Kind(StrEnum):
    FIXTURE = "FIXTURE"
    MODEL = "MODEL"
    REPLAY = "REPLAY"


class Intent(StrEnum):
    DIAGNOSTIC = "DIAGNOSTIC"
    FORMAL = "FORMAL"


class IdentityStatus(StrEnum):
    VERIFIED = "VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    CONFIG_MISMATCH = "CONFIG_MISMATCH"
    DUPLICATE_RESULT = "DUPLICATE_RESULT"


class Capture(StrEnum):
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    NOT_RUN = "NOT_RUN"


class Eligibility(StrEnum):
    NONE = "NONE"
    ENGINEERING_FIXTURE = "ENGINEERING_FIXTURE"
    MODEL_DIAGNOSTIC = "MODEL_DIAGNOSTIC"
    FORMAL = "FORMAL"


class VisibilityStatus(StrEnum):
    VERIFIED = "VERIFIED"
    UNAVAILABLE = "UNAVAILABLE"


class Outcome(StrEnum):
    ANSWERED = "ANSWERED"
    DRAFT_EXTRACTED = "DRAFT_EXTRACTED"
    DETERMINISTIC_ROUTE = "DETERMINISTIC_ROUTE"
    RETRIEVAL_ONLY = "RETRIEVAL_ONLY"
    RETRIEVAL_INSUFFICIENT = "RETRIEVAL_INSUFFICIENT"
    MODEL_ABSTAINED = "MODEL_ABSTAINED"
    INSUFFICIENT_EVIDENCE_UNATTRIBUTED = "INSUFFICIENT_EVIDENCE_UNATTRIBUTED"
    CITATION_VALIDATION_FAILED = "CITATION_VALIDATION_FAILED"
    PROVIDER_REFUSAL = "PROVIDER_REFUSAL"
    RUNTIME_ERROR = "RUNTIME_ERROR"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class AnnotationStatus(StrEnum):
    MATCHED = "MATCHED"
    STALE_ANNOTATION = "STALE_ANNOTATION"
    ORPHAN_ANNOTATION = "ORPHAN_ANNOTATION"
    DUPLICATE_ANNOTATION = "DUPLICATE_ANNOTATION"
    UNVERIFIED_ANNOTATION = "UNVERIFIED_ANNOTATION"


RunKey = tuple[str, str, str, int]
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,79}\Z", re.ASCII)
_REASON_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:_-]{0,79}\Z", re.ASCII)
_SHA_RE = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_GIT_RE = re.compile(r"[0-9a-f]{40}\Z", re.ASCII)
_UUID4_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\Z",
    re.ASCII,
)
_BUILD_RE = re.compile(r"[\x21-\x7e]{1,128}\Z", re.ASCII)


@dataclass(frozen=True, slots=True)
class ConditionPlan:
    condition_id: str
    kind: str
    provider: str
    model_id: str
    execution_location: str
    runtime_build_id: str | None = None
    corpus_fingerprint: str | None = None
    prompt_sha256: str | None = None
    schema_sha256: str | None = None
    controls_sha256: str | None = None


@dataclass(frozen=True, slots=True)
class CasePlan:
    case_id: str
    condition_id: str
    input_sha256: str


@dataclass(frozen=True, slots=True)
class PhaseManifestV1:
    schema_version: int
    lane: str
    run_id: str
    intent: str
    git_commit: str
    dataset_sha256: str
    conditions: tuple[ConditionPlan, ...]
    cases: tuple[CasePlan, ...]


@dataclass(frozen=True, slots=True)
class RunIdentity:
    run_id: str
    case_id: str
    condition_id: str
    attempt: int

    @property
    def key(self) -> RunKey:
        return (self.run_id, self.case_id, self.condition_id, self.attempt)


@dataclass(frozen=True, slots=True)
class ObservedRuntime:
    source: str
    kind: str | None = None
    provider: str | None = None
    model_id: str | None = None
    execution_location: str | None = None
    runtime_build_id: str | None = None
    corpus_fingerprint: str | None = None
    prompt_sha256: str | None = None
    schema_sha256: str | None = None
    controls_sha256: str | None = None


@dataclass(frozen=True, slots=True)
class PassageRecord:
    document_id: str
    chunk_id: str
    ordinal: int
    start: int
    end: int
    text_sha256: str


@dataclass(frozen=True, slots=True)
class EvidenceVisibility:
    status: str
    model_visible: tuple[PassageRecord, ...] | None
    model_visible_sha256: str | None
    ui_displayed: tuple[PassageRecord, ...] | None
    ui_displayed_sha256: str | None


@dataclass(frozen=True, slots=True)
class ResultArtifactV1:
    identity: RunIdentity
    capture_status: str
    input_sha256: str | None
    dataset_sha256: str | None
    observed: ObservedRuntime
    outcome: str
    artifact_sha256: str
    answer_sha256: str | None
    evidence: EvidenceVisibility
    identity_status: str
    eligibility: str
    reasons: tuple[str, ...] = ()
    actual_generated_answer: str | None = None
    state: Mapping[str, Any] | None = None
    metrics: Mapping[str, Any] | None = None
    persisted_fields: Mapping[str, Any] = field(default_factory=dict, repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class ValidationDecision:
    identity_status: str
    eligibility: str
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AnnotationIdentity:
    run_id: str
    case_id: str
    condition_id: str
    attempt: int
    artifact_sha256: str
    answer_sha256: str | None
    model_visible_sha256: str | None
    review_kind: str
    item_key: str
    reviewer_id: str

    @property
    def key(self) -> RunKey:
        return (self.run_id, self.case_id, self.condition_id, self.attempt)


@dataclass(frozen=True, slots=True)
class AnnotationRow:
    identity: AnnotationIdentity
    values: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class AnnotationMatch:
    row: AnnotationRow
    status: str
    reason: str | None
    final_for_scoring: bool


@dataclass(frozen=True, slots=True)
class AnnotationMatchReport:
    rows: tuple[AnnotationMatch, ...]

    @property
    def matched_final_rows(self) -> tuple[AnnotationMatch, ...]:
        return tuple(
            row
            for row in self.rows
            if row.status == AnnotationStatus.MATCHED and row.final_for_scoring
        )


def _fail(code: str) -> None:
    raise ContractError(code)


def _is_int(value: Any, *, minimum: int | None = None) -> bool:
    return type(value) is int and (minimum is None or value >= minimum)


def _expect_object(value: Any, code: str = "OBJECT_REQUIRED") -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        _fail(code)
    return value


def _validate_id(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        _fail(f"INVALID_{field_name.upper()}")
    return value


def _validate_hash(value: Any, field_name: str, *, nullable: bool = False) -> str | None:
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not _SHA_RE.fullmatch(value):
        _fail(f"INVALID_{field_name.upper()}")
    return value


def _enum(value: Any, enum_type: type[StrEnum], field_name: str) -> str:
    if not isinstance(value, str) or value not in {member.value for member in enum_type}:
        _fail(f"INVALID_{field_name.upper()}")
    return value


def _reject_constant(_: str) -> None:
    _fail("NONFINITE_JSON_NUMBER")


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _fail("DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def strict_json_loads(text: str) -> Any:
    """Parse exactly one UTF-8 JSON value with no duplicate keys or NaN."""
    if not isinstance(text, str) or text.startswith("\ufeff"):
        _fail("INVALID_JSON_ENCODING")
    try:
        return json.loads(text, object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)
    except ContractError:
        raise
    except (json.JSONDecodeError, TypeError, ValueError):
        _fail("INVALID_JSON")


def canonical_json(value: Any) -> str:
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        )
    except (TypeError, ValueError):
        _fail("NON_CANONICAL_VALUE")


def sha(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def dataset_digest(normalized_dataset: Mapping[str, Any]) -> str:
    """Hash a loaded dataset excluding only human-review import annotations."""
    dataset = json.loads(canonical_json(normalized_dataset))
    dataset.pop("human_annotation_import", None)
    cases = dataset.get("cases")
    if isinstance(cases, list):
        for case in cases:
            if isinstance(case, dict):
                case.pop("human_annotations", None)
    return sha(dataset)


def advisor_input_digest(description: str, effective_title: str) -> str:
    return sha({"description": description.strip(), "title": effective_title})


def copilot_input_digest(endpoint: str, request_payload: Mapping[str, Any]) -> str:
    return sha({"endpoint": endpoint, "payload": request_payload})


def _optional_ascii(value: Any, field_name: str, *, max_len: int = 128) -> str | None:
    if value is None:
        return None
    if (
        not isinstance(value, str)
        or not value.isascii()
        or not value.strip()
        or len(value) > max_len
    ):
        _fail(f"INVALID_{field_name.upper()}")
    return value


def _parse_condition(raw: Any) -> ConditionPlan:
    item = _expect_object(raw, "INVALID_CONDITION")
    required = ("condition_id", "kind", "provider", "model_id", "execution_location")
    if any(key not in item for key in required):
        _fail("CONDITION_FIELD_MISSING")
    condition_id = _validate_id(item["condition_id"], "condition_id")
    kind = _enum(item["kind"], Kind, "kind")
    provider = _optional_ascii(item["provider"], "provider")
    model_id = _optional_ascii(item["model_id"], "model_id")
    location = _optional_ascii(item["execution_location"], "execution_location")
    if not provider or not model_id or location != "local":
        _fail("INVALID_CONDITION_RUNTIME")
    values: dict[str, Any] = {}
    for name in ("runtime_build_id",):
        values[name] = _optional_ascii(item.get(name), name)
    for name in ("corpus_fingerprint", "prompt_sha256", "schema_sha256", "controls_sha256"):
        values[name] = _validate_hash(item.get(name), name, nullable=True)
    if set(item) - set(required) - set(values):
        _fail("UNKNOWN_CONDITION_FIELD")
    return ConditionPlan(condition_id, kind, provider, model_id, location, **values)


def _parse_case(raw: Any) -> CasePlan:
    item = _expect_object(raw, "INVALID_CASE_PLAN")
    if set(item) != {"case_id", "condition_id", "input_sha256"}:
        _fail("INVALID_CASE_PLAN_FIELDS")
    return CasePlan(
        _validate_id(item["case_id"], "case_id"),
        _validate_id(item["condition_id"], "condition_id"),
        _validate_hash(item["input_sha256"], "input_sha256"),  # type: ignore[arg-type]
    )


def validate_manifest_v1(raw: Mapping[str, Any]) -> PhaseManifestV1:
    """Validate a complete strict manifest without file, environment, or network IO."""
    value = _expect_object(raw, "INVALID_MANIFEST")
    required = {
        "schema_version",
        "lane",
        "run_id",
        "intent",
        "git_commit",
        "dataset_sha256",
        "conditions",
        "cases",
    }
    if set(value) != required:
        _fail("MANIFEST_FIELDS_INVALID")
    if value["schema_version"] != 1 or type(value["schema_version"]) is not int:
        _fail("UNSUPPORTED_SCHEMA_VERSION")
    lane = _enum(value["lane"], Lane, "lane")
    intent = _enum(value["intent"], Intent, "intent")
    run_id = value["run_id"]
    if (
        not isinstance(run_id, str)
        or not _UUID4_RE.fullmatch(run_id)
        or str(uuid.UUID(run_id)) != run_id
    ):
        _fail("INVALID_RUN_ID")
    git_commit = value["git_commit"]
    if not isinstance(git_commit, str) or not _GIT_RE.fullmatch(git_commit):
        _fail("INVALID_GIT_COMMIT")
    dataset_sha = _validate_hash(value["dataset_sha256"], "dataset_sha256")
    raw_conditions = value["conditions"]
    raw_cases = value["cases"]
    if (
        not isinstance(raw_conditions, list)
        or not raw_conditions
        or not isinstance(raw_cases, list)
    ):
        _fail("INVALID_MANIFEST_LIST")
    conditions = tuple(_parse_condition(item) for item in raw_conditions)
    cases = tuple(_parse_case(item) for item in raw_cases)
    condition_ids = [item.condition_id for item in conditions]
    if len(set(condition_ids)) != len(condition_ids):
        _fail("DUPLICATE_CONDITION_ID")
    case_pairs = [(item.case_id, item.condition_id) for item in cases]
    if len(set(case_pairs)) != len(case_pairs):
        _fail("DUPLICATE_CASE_CONDITION")
    known = set(condition_ids)
    if any(item.condition_id not in known for item in cases):
        _fail("UNKNOWN_CONDITION_REFERENCE")
    if lane == Lane.ADVISOR:
        if intent != Intent.DIAGNOSTIC:
            _fail("ADVISOR_FORMAL_NOT_ALLOWED")
        if any(item.kind == Kind.FIXTURE and intent != Intent.DIAGNOSTIC for item in conditions):
            _fail("ADVISOR_FIXTURE_FORMAL_NOT_ALLOWED")
    if lane == Lane.COPILOT and intent == Intent.FORMAL:
        for condition in conditions:
            if condition.kind != Kind.MODEL:
                _fail("FORMAL_REQUIRES_MODEL")
            if not all(
                (
                    condition.runtime_build_id,
                    condition.corpus_fingerprint,
                    condition.prompt_sha256,
                    condition.schema_sha256,
                    condition.controls_sha256,
                )
            ):
                _fail("FORMAL_PLAN_METADATA_MISSING")
    return PhaseManifestV1(1, lane, run_id, intent, git_commit, dataset_sha, conditions, cases)


def _parse_identity(raw: Any) -> RunIdentity:
    item = _expect_object(raw, "INVALID_RUN_IDENTITY")
    if set(item) != {"run_id", "case_id", "condition_id", "attempt"}:
        _fail("INVALID_RUN_IDENTITY_FIELDS")
    run_id = item["run_id"]
    if not isinstance(run_id, str) or not _UUID4_RE.fullmatch(run_id):
        _fail("INVALID_RUN_ID")
    attempt = item["attempt"]
    if not _is_int(attempt, minimum=1):
        _fail("INVALID_ATTEMPT")
    return RunIdentity(
        run_id,
        _validate_id(item["case_id"], "case_id"),
        _validate_id(item["condition_id"], "condition_id"),
        attempt,
    )


def _parse_observed(raw: Any) -> ObservedRuntime:
    item = _expect_object(raw, "INVALID_OBSERVED_RUNTIME")
    allowed = {
        "source",
        "kind",
        "provider",
        "model_id",
        "execution_location",
        "runtime_build_id",
        "corpus_fingerprint",
        "prompt_sha256",
        "schema_sha256",
        "controls_sha256",
    }
    if set(item) - allowed or "source" not in item:
        _fail("INVALID_OBSERVED_RUNTIME_FIELDS")
    source = item["source"]
    if source not in {"CLI_RESULT", "LOCAL_RUN_WITNESS", "NONE"}:
        _fail("INVALID_OBSERVATION_SOURCE")
    kind = item.get("kind")
    if kind is not None:
        kind = _enum(kind, Kind, "observed_kind")
    values: dict[str, Any] = {"kind": kind}
    for name in ("provider", "model_id", "execution_location", "runtime_build_id"):
        values[name] = _optional_ascii(item.get(name), name)
    for name in ("corpus_fingerprint", "prompt_sha256", "schema_sha256", "controls_sha256"):
        values[name] = _validate_hash(item.get(name), name, nullable=True)
    if source == "NONE" and any(value is not None for value in values.values()):
        _fail("NONE_OBSERVATION_HAS_VALUES")
    return ObservedRuntime(source, **values)


def parse_observed_runtime(raw: Mapping[str, Any]) -> ObservedRuntime:
    """Public strict parser for a runtime witness mapping."""
    return _parse_observed(raw)


def _parse_passages(raw: Any, field_name: str) -> tuple[PassageRecord, ...] | None:
    if raw is None:
        return None
    if not isinstance(raw, list):
        _fail(f"INVALID_{field_name.upper()}")
    records: list[PassageRecord] = []
    for item in raw:
        value = _expect_object(item, "INVALID_PASSAGE_RECORD")
        if set(value) != {"document_id", "chunk_id", "ordinal", "start", "end", "text_sha256"}:
            _fail("INVALID_PASSAGE_FIELDS")
        document_id = _validate_id(value["document_id"], "document_id")
        chunk_id = _validate_id(value["chunk_id"], "chunk_id")
        ordinal, start, end = value["ordinal"], value["start"], value["end"]
        if (
            not _is_int(ordinal, minimum=1)
            or not _is_int(start, minimum=0)
            or not _is_int(end, minimum=start)
        ):
            _fail("INVALID_PASSAGE_OFFSETS")
        digest = _validate_hash(value["text_sha256"], "text_sha256")
        records.append(PassageRecord(document_id, chunk_id, ordinal, start, end, digest))
    return tuple(records)


def _passages_as_json(records: tuple[PassageRecord, ...] | None) -> list[dict[str, Any]] | None:
    if records is None:
        return None
    return [
        {
            "document_id": item.document_id,
            "chunk_id": item.chunk_id,
            "ordinal": item.ordinal,
            "start": item.start,
            "end": item.end,
            "text_sha256": item.text_sha256,
        }
        for item in records
    ]


def _parse_evidence(raw: Any) -> EvidenceVisibility:
    item = _expect_object(raw, "INVALID_EVIDENCE_VISIBILITY")
    allowed = {
        "status",
        "model_visible",
        "model_visible_sha256",
        "ui_displayed",
        "ui_displayed_sha256",
    }
    if set(item) - allowed or "status" not in item:
        _fail("INVALID_EVIDENCE_FIELDS")
    status = _enum(item["status"], VisibilityStatus, "visibility_status")
    model = _parse_passages(item.get("model_visible"), "model_visible")
    ui = _parse_passages(item.get("ui_displayed"), "ui_displayed")
    model_sha = _validate_hash(
        item.get("model_visible_sha256"), "model_visible_sha256", nullable=True
    )
    ui_sha = _validate_hash(item.get("ui_displayed_sha256"), "ui_displayed_sha256", nullable=True)
    if status == VisibilityStatus.VERIFIED and model is None:
        _fail("VERIFIED_MODEL_EVIDENCE_MISSING")
    if status == VisibilityStatus.UNAVAILABLE and model is not None:
        _fail("UNAVAILABLE_MODEL_EVIDENCE_PRESENT")
    if model is not None and sha(_passages_as_json(model)) != model_sha:
        _fail("MODEL_EVIDENCE_DIGEST_MISMATCH")
    if ui is not None and sha(_passages_as_json(ui)) != ui_sha:
        _fail("UI_EVIDENCE_DIGEST_MISMATCH")
    return EvidenceVisibility(status, model, model_sha, ui, ui_sha)


def artifact_digest(record: Mapping[str, Any]) -> str:
    payload = {
        key: value
        for key, value in record.items()
        if key not in {"artifact_sha256", "identity_status", "eligibility", "reasons"}
    }
    return sha(payload)


def _validate_json_value(value: Any) -> None:
    canonical_json(value)


def parse_result_artifact(raw: Mapping[str, Any]) -> ResultArtifactV1:
    item = _expect_object(raw, "INVALID_RESULT_ARTIFACT")
    allowed = {
        "schema_version",
        "identity",
        "capture_status",
        "input_sha256",
        "dataset_sha256",
        "observed",
        "outcome",
        "artifact_sha256",
        "answer_sha256",
        "evidence",
        "identity_status",
        "eligibility",
        "reasons",
        "actual_generated_answer",
        "state",
        "metrics",
    }
    required = {
        "schema_version",
        "identity",
        "capture_status",
        "observed",
        "outcome",
        "artifact_sha256",
        "evidence",
        "identity_status",
        "eligibility",
    }
    if (
        set(item) - allowed
        or not required.issubset(item)
        or item["schema_version"] != 1
        or type(item["schema_version"]) is not int
    ):
        _fail("INVALID_RESULT_ARTIFACT_FIELDS")
    identity = _parse_identity(item["identity"])
    capture = _enum(item["capture_status"], Capture, "capture_status")
    outcome = _enum(item["outcome"], Outcome, "outcome")
    status = _enum(item["identity_status"], IdentityStatus, "identity_status")
    eligibility = _enum(item["eligibility"], Eligibility, "eligibility")
    reasons_raw = item.get("reasons", [])
    if not isinstance(reasons_raw, list) or any(
        not isinstance(reason, str) for reason in reasons_raw
    ):
        _fail("INVALID_REASONS")
    for reason in reasons_raw:
        if not _REASON_RE.fullmatch(reason):
            _fail("INVALID_REASON_CODE")
    input_sha = _validate_hash(item.get("input_sha256"), "input_sha256", nullable=True)
    dataset_sha = _validate_hash(item.get("dataset_sha256"), "dataset_sha256", nullable=True)
    answer_sha = _validate_hash(item.get("answer_sha256"), "answer_sha256", nullable=True)
    digest = _validate_hash(item["artifact_sha256"], "artifact_sha256")
    answer = item.get("actual_generated_answer")
    if answer is not None and not isinstance(answer, str):
        _fail("INVALID_ANSWER")
    if answer is not None and answer_sha is not None and answer_sha != sha(answer):
        _fail("ANSWER_DIGEST_MISMATCH")
    state = item.get("state")
    metrics = item.get("metrics")
    if state is not None and not isinstance(state, Mapping):
        _fail("INVALID_STATE_PAYLOAD")
    if metrics is not None and not isinstance(metrics, Mapping):
        _fail("INVALID_METRICS_PAYLOAD")
    _validate_json_value(item)
    return ResultArtifactV1(
        identity,
        capture,
        input_sha,
        dataset_sha,
        _parse_observed(item["observed"]),
        outcome,
        digest,
        answer_sha,
        _parse_evidence(item["evidence"]),
        status,
        eligibility,
        tuple(reasons_raw),
        answer,
        state,
        metrics,
        dict(item),
    )


def load_result_artifacts(paths: Sequence[Path], root: Path) -> list[ResultArtifactV1]:
    """Load strict JSON/JSONL artifacts only from ordinary files below root."""
    safe_root = root.resolve(strict=True)
    rows: list[ResultArtifactV1] = []
    for path in paths:
        try:
            resolved = path.resolve(strict=True)
            resolved.relative_to(safe_root)
        except (OSError, ValueError):
            _fail("ARTIFACT_PATH_OUTSIDE_ROOT")
        if path.is_symlink() or not resolved.is_file():
            _fail("ARTIFACT_NOT_ORDINARY_FILE")
        try:
            raw_bytes = resolved.read_bytes()
            text = raw_bytes.decode("utf-8", errors="strict")
        except (OSError, UnicodeDecodeError):
            _fail("ARTIFACT_READ_FAILED")
        if text.startswith("\ufeff"):
            _fail("INVALID_JSON_ENCODING")
        if resolved.suffix.lower() == ".jsonl":
            for line_number, line in enumerate(text.splitlines(), 1):
                if not line.strip():
                    _fail(f"LINE_{line_number}_EMPTY_JSONL_LINE")
                try:
                    value = strict_json_loads(line)
                    rows.append(parse_result_artifact(_expect_object(value)))
                except ContractError as exc:
                    raise ContractError(f"LINE_{line_number}_{exc.code}") from None
        elif resolved.suffix.lower() == ".json":
            value = strict_json_loads(text)
            rows.append(parse_result_artifact(_expect_object(value)))
        else:
            _fail("UNSUPPORTED_ARTIFACT_FORMAT")
    return rows


def find_duplicate_keys(rows: Sequence[ResultArtifactV1]) -> set[RunKey]:
    counts = Counter(row.identity.key for row in rows)
    return {key for key, count in counts.items() if count > 1}


def compare_runtime(
    plan: ConditionPlan, observed: ObservedRuntime, *, formal: bool
) -> tuple[str, tuple[str, ...]]:
    mismatches: list[str] = []
    comparisons = (
        ("kind", plan.kind, observed.kind, "RUN_KIND_MISMATCH"),
        ("provider", plan.provider, observed.provider, "PROVIDER_MISMATCH"),
        ("model_id", plan.model_id, observed.model_id, "MODEL_MISMATCH"),
        (
            "execution_location",
            plan.execution_location,
            observed.execution_location,
            "EXECUTION_LOCATION_MISMATCH",
        ),
    )
    for _, expected, actual, reason in comparisons:
        if actual is not None and expected != actual:
            mismatches.append(reason)
    metadata = (
        ("runtime_build_id", "RUNTIME_BUILD_MISMATCH"),
        ("corpus_fingerprint", "CORPUS_FINGERPRINT_MISMATCH"),
        ("prompt_sha256", "PROMPT_HASH_MISMATCH"),
        ("schema_sha256", "SCHEMA_HASH_MISMATCH"),
        ("controls_sha256", "CONTROLS_HASH_MISMATCH"),
    )
    for name, reason in metadata:
        expected = getattr(plan, name)
        actual = getattr(observed, name)
        if expected is not None and actual is not None and expected != actual:
            mismatches.append(reason)
    if mismatches:
        return IdentityStatus.CONFIG_MISMATCH, tuple(dict.fromkeys(mismatches))
    missing: list[str] = []
    for name, _, actual, _ in comparisons:
        if actual is None:
            missing.append(name)
    if formal:
        if observed.source != "LOCAL_RUN_WITNESS":
            missing.append("trusted_local_witness")
        for name, _ in metadata:
            if getattr(plan, name) is None or getattr(observed, name) is None:
                missing.append(name)
    if missing:
        return IdentityStatus.UNVERIFIED, (
            "RUNTIME_METADATA_MISSING",
            *tuple(dict.fromkeys(missing)),
        )
    return IdentityStatus.VERIFIED, ()


def validate_result_identity(
    manifest: PhaseManifestV1, artifact: ResultArtifactV1, duplicate_keys: Collection[RunKey] = ()
) -> ValidationDecision:
    identity = artifact.identity
    if identity.key in duplicate_keys:
        return ValidationDecision(
            IdentityStatus.DUPLICATE_RESULT, Eligibility.NONE, ("DUPLICATE_RUN_KEY",)
        )
    if identity.run_id != manifest.run_id:
        return ValidationDecision(
            IdentityStatus.CONFIG_MISMATCH, Eligibility.NONE, ("RUN_ID_MISMATCH",)
        )
    condition = next(
        (value for value in manifest.conditions if value.condition_id == identity.condition_id),
        None,
    )
    case = next(
        (
            value
            for value in manifest.cases
            if value.case_id == identity.case_id and value.condition_id == identity.condition_id
        ),
        None,
    )
    if condition is None or case is None:
        return ValidationDecision(
            IdentityStatus.CONFIG_MISMATCH, Eligibility.NONE, ("UNPLANNED_RESULT_KEY",)
        )
    fields = artifact.persisted_fields
    if artifact_digest(fields) != artifact.artifact_sha256:
        return ValidationDecision(
            IdentityStatus.CONFIG_MISMATCH, Eligibility.NONE, ("ARTIFACT_HASH_MISMATCH",)
        )
    mismatches: list[str] = []
    if artifact.dataset_sha256 is not None and artifact.dataset_sha256 != manifest.dataset_sha256:
        mismatches.append("DATASET_HASH_MISMATCH")
    if artifact.input_sha256 is not None and artifact.input_sha256 != case.input_sha256:
        mismatches.append("INPUT_HASH_MISMATCH")
    if mismatches:
        return ValidationDecision(
            IdentityStatus.CONFIG_MISMATCH, Eligibility.NONE, tuple(mismatches)
        )
    if artifact.dataset_sha256 is None or artifact.input_sha256 is None:
        return ValidationDecision(
            IdentityStatus.UNVERIFIED, Eligibility.NONE, ("DATASET_OR_INPUT_HASH_MISSING",)
        )
    runtime_status, runtime_reasons = compare_runtime(
        condition,
        artifact.observed,
        formal=manifest.intent == Intent.FORMAL and manifest.lane == Lane.COPILOT,
    )
    if runtime_status != IdentityStatus.VERIFIED:
        return ValidationDecision(runtime_status, Eligibility.NONE, runtime_reasons)
    if identity.attempt != 1:
        return ValidationDecision(
            IdentityStatus.VERIFIED, Eligibility.NONE, ("NON_PRIMARY_ATTEMPT",)
        )
    if artifact.capture_status != Capture.COMPLETED:
        return ValidationDecision(
            IdentityStatus.VERIFIED, Eligibility.NONE, (f"CAPTURE_{artifact.capture_status}",)
        )
    if manifest.lane == Lane.ADVISOR:
        if artifact.state is None:
            return ValidationDecision(
                IdentityStatus.UNVERIFIED, Eligibility.NONE, ("ADVISOR_STATE_MISSING",)
            )
        if (
            condition.kind == Kind.FIXTURE
            and artifact.observed.kind == Kind.FIXTURE
            and artifact.outcome == Outcome.DRAFT_EXTRACTED
        ):
            return ValidationDecision(IdentityStatus.VERIFIED, Eligibility.ENGINEERING_FIXTURE, ())
        if (
            condition.kind == Kind.MODEL
            and artifact.observed.kind == Kind.MODEL
            and manifest.intent == Intent.DIAGNOSTIC
        ):
            return ValidationDecision(IdentityStatus.VERIFIED, Eligibility.MODEL_DIAGNOSTIC, ())
        return ValidationDecision(
            IdentityStatus.CONFIG_MISMATCH, Eligibility.NONE, ("RUN_KIND_MISMATCH",)
        )
    if manifest.lane == Lane.COPILOT and manifest.intent == Intent.FORMAL:
        if condition.kind != Kind.MODEL or artifact.observed.kind != Kind.MODEL:
            return ValidationDecision(
                IdentityStatus.VERIFIED, Eligibility.NONE, ("FORMAL_REQUIRES_MODEL",)
            )
        if artifact.outcome in {
            Outcome.DETERMINISTIC_ROUTE,
            Outcome.RETRIEVAL_ONLY,
            Outcome.RUNTIME_ERROR,
            Outcome.NOT_APPLICABLE,
            Outcome.DRAFT_EXTRACTED,
        }:
            return ValidationDecision(
                IdentityStatus.VERIFIED, Eligibility.NONE, ("NOT_QUALITY_ELIGIBLE_OUTCOME",)
            )
        if (
            artifact.evidence.status != VisibilityStatus.VERIFIED
            or artifact.evidence.model_visible is None
        ):
            return ValidationDecision(
                IdentityStatus.VERIFIED, Eligibility.NONE, ("MODEL_EVIDENCE_UNAVAILABLE",)
            )
        return ValidationDecision(IdentityStatus.VERIFIED, Eligibility.FORMAL, ())
    if manifest.lane == Lane.COPILOT and condition.kind == Kind.MODEL:
        return ValidationDecision(IdentityStatus.VERIFIED, Eligibility.MODEL_DIAGNOSTIC, ())
    return ValidationDecision(IdentityStatus.VERIFIED, Eligibility.NONE, ("NOT_QUALITY_ELIGIBLE",))


def make_visibility_record(
    model_capture: Sequence[PassageRecord | Mapping[str, Any]] | None,
    ui_capture: Sequence[PassageRecord | Mapping[str, Any]] | None,
) -> EvidenceVisibility:
    def normalize(
        values: Sequence[PassageRecord | Mapping[str, Any]] | None, name: str
    ) -> tuple[PassageRecord, ...] | None:
        if values is None:
            return None
        result: list[PassageRecord] = []
        for value in values:
            if isinstance(value, PassageRecord):
                result.append(value)
            else:
                result.extend(_parse_passages([dict(value)], name) or ())
        return tuple(result)

    model = normalize(model_capture, "model_visible")
    ui = normalize(ui_capture, "ui_displayed")
    status = VisibilityStatus.VERIFIED if model is not None else VisibilityStatus.UNAVAILABLE
    model_json = _passages_as_json(model)
    ui_json = _passages_as_json(ui)
    return EvidenceVisibility(
        status,
        model,
        sha(model_json) if model is not None else None,
        ui,
        sha(ui_json) if ui is not None else None,
    )


def classify_outcome(
    response: Mapping[str, Any], *, capture: str, observed_stage: str | None = None
) -> str:
    capture = _enum(capture, Capture, "capture_status")
    if capture == Capture.FAILED:
        return Outcome.RUNTIME_ERROR
    if capture in {Capture.BLOCKED, Capture.NOT_RUN}:
        return Outcome.NOT_APPLICABLE
    response_mode = response.get("response_mode")
    if response_mode in {"conversation", "help"}:
        return Outcome.DETERMINISTIC_ROUTE
    if response.get("error_category") == "CITATION_VALIDATION_ERROR":
        return Outcome.CITATION_VALIDATION_FAILED
    completion_reason = response.get("completion_reason")
    if completion_reason == "refusal" or response.get("provider_refusal") is True:
        return Outcome.PROVIDER_REFUSAL
    if response.get("error_category") or response.get("status") == "provider_error":
        return Outcome.RUNTIME_ERROR
    if response.get("status") == "evidence_retrieved":
        return Outcome.RETRIEVAL_ONLY
    if response.get("status") == "insufficient_evidence":
        if observed_stage == "MODEL_ABSTAINED":
            return Outcome.MODEL_ABSTAINED
        if observed_stage == "RETRIEVAL_INSUFFICIENT":
            return Outcome.RETRIEVAL_INSUFFICIENT
        return Outcome.INSUFFICIENT_EVIDENCE_UNATTRIBUTED
    if response.get("status") == "answered":
        return Outcome.ANSWERED
    return Outcome.RUNTIME_ERROR


def parse_annotation(raw: Mapping[str, Any]) -> AnnotationRow | None:
    value = _expect_object(raw, "INVALID_ANNOTATION")
    required = {
        "run_id",
        "case_id",
        "condition_id",
        "attempt",
        "artifact_sha256",
        "review_kind",
        "item_key",
        "reviewer_id",
    }
    if not required.issubset(value):
        return None
    try:
        run_id = value["run_id"]
        if not isinstance(run_id, str) or not _UUID4_RE.fullmatch(run_id):
            return None
        case_id = _validate_id(value["case_id"], "case_id")
        condition_id = _validate_id(value["condition_id"], "condition_id")
        attempt = value["attempt"]
        if not _is_int(attempt, minimum=1):
            return None
        artifact_sha = _validate_hash(value["artifact_sha256"], "artifact_sha256")
        answer_sha = _validate_hash(value.get("answer_sha256"), "answer_sha256", nullable=True)
        model_sha = _validate_hash(
            value.get("model_visible_sha256"), "model_visible_sha256", nullable=True
        )
        review_kind = value["review_kind"]
        if review_kind not in {"ANSWER", "CITATION", "RETRIEVAL"}:
            return None
        item_key = _validate_id(value["item_key"], "item_key")
        reviewer_id = _validate_id(value["reviewer_id"], "reviewer_id")
    except ContractError:
        return None
    identity = AnnotationIdentity(
        run_id,
        case_id,
        condition_id,
        attempt,
        artifact_sha,
        answer_sha,
        model_sha,
        review_kind,
        item_key,
        reviewer_id,
    )
    identity_fields = required | {
        "answer_sha256",
        "model_visible_sha256",
        "question_id",
        "anonymous_system_id",
    }
    return AnnotationRow(
        identity, {key: item for key, item in value.items() if key not in identity_fields}
    )


def match_annotations(
    rows: Sequence[Mapping[str, Any] | AnnotationRow], actual: Mapping[RunKey, ResultArtifactV1]
) -> AnnotationMatchReport:
    parsed: list[AnnotationRow | None] = [
        row if isinstance(row, AnnotationRow) else parse_annotation(row) for row in rows
    ]
    counts: Counter[tuple[RunKey, str, str, str]] = Counter()
    for row in parsed:
        if row is not None:
            identity = row.identity
            counts[
                (identity.key, identity.review_kind, identity.item_key, identity.reviewer_id)
            ] += 1
    results: list[AnnotationMatch] = []
    for row in parsed:
        if row is None:
            results.append(
                AnnotationMatch(
                    AnnotationRow(
                        AnnotationIdentity("", "", "", 0, "", None, None, "", "", ""), {}
                    ),
                    AnnotationStatus.UNVERIFIED_ANNOTATION,
                    "ANNOTATION_IDENTITY_MISSING_OR_INVALID",
                    False,
                )
            )
            continue
        identity = row.identity
        group = (identity.key, identity.review_kind, identity.item_key, identity.reviewer_id)
        if counts[group] > 1:
            results.append(
                AnnotationMatch(
                    row,
                    AnnotationStatus.DUPLICATE_ANNOTATION,
                    "DUPLICATE_ANNOTATION_IDENTITY",
                    False,
                )
            )
            continue
        artifact = actual.get(identity.key)
        if artifact is None or identity.attempt != 1:
            results.append(
                AnnotationMatch(
                    row, AnnotationStatus.ORPHAN_ANNOTATION, "NO_PRIMARY_ARTIFACT", False
                )
            )
            continue
        comparisons = [(identity.artifact_sha256, artifact.artifact_sha256)]
        if identity.review_kind in {"ANSWER", "CITATION"}:
            comparisons.append((identity.answer_sha256, artifact.answer_sha256))
        if identity.review_kind in {"CITATION", "RETRIEVAL"}:
            comparisons.append(
                (identity.model_visible_sha256, artifact.evidence.model_visible_sha256)
            )
        if any(
            left is not None and right is not None and left != right for left, right in comparisons
        ):
            results.append(
                AnnotationMatch(
                    row, AnnotationStatus.STALE_ANNOTATION, "ANNOTATION_DIGEST_MISMATCH", False
                )
            )
            continue
        if any(left is None or right is None for left, right in comparisons):
            results.append(
                AnnotationMatch(
                    row,
                    AnnotationStatus.UNVERIFIED_ANNOTATION,
                    "ANNOTATION_DIGEST_UNAVAILABLE",
                    False,
                )
            )
            continue
        results.append(
            AnnotationMatch(
                row, AnnotationStatus.MATCHED, None, identity.reviewer_id == "adjudicated"
            )
        )
    return AnnotationMatchReport(tuple(results))


def strict_count(value: Any, field_name: str) -> int:
    if not _is_int(value, minimum=0):
        _fail(f"INVALID_{field_name.upper()}")
    return value
