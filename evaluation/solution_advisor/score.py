"""Score local Solution Advisor outputs against synthetic review targets.

Synthetic targets are engineering fixtures, not academic or human gold labels.
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
CASES_PATH = REPO_ROOT / "evaluation" / "solution_advisor" / "cases.json"


def _norm(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip()).casefold()


def _prf(expected: set[str], actual: set[str]) -> dict[str, float | int | None]:
    true_positive = len(expected & actual)
    precision = true_positive / len(actual) if actual else (1.0 if not expected else 0.0)
    recall = true_positive / len(expected) if expected else (1.0 if not actual else 0.0)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "true_positive": true_positive,
        "false_positive": len(actual - expected),
        "false_negative": len(expected - actual),
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def _unknown_path(specification: dict[str, Any], path: str) -> bool | None:
    match = re.fullmatch(r"([a-z_]+)\[(\d+)\]\.([a-z_]+)", path)
    if not match:
        return None
    collection, index, field = match.groups()
    try:
        scalar = specification[collection][int(index)][field]
    except (KeyError, IndexError, TypeError):
        return None
    return (
        isinstance(scalar, dict)
        and scalar.get("state") == "UNKNOWN"
        and scalar.get("value") is None
    )


def score_case(case: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    spec = state.get("specification", state)
    expected_category = case.get("expected_category")
    expected_agents = {_norm(item) for item in case.get("expected_agents", [])}
    expected_roles = {_norm(item) for item in case.get("expected_roles", [])}
    expected_constraints = set(case.get("expected_constraint_categories", []))
    actual_agents = {_norm(item["name"]) for item in spec.get("agents", [])}
    actual_roles = {_norm(item["name"]) for item in spec.get("roles", [])}
    actual_constraints = {item.get("category", "") for item in spec.get("constraints", [])}
    span_count = 0
    span_valid = 0
    description = str(case["description"])
    for collection in (
        "agents",
        "roles",
        "groups",
        "resources",
        "qualifications",
        "objectives",
        "constraints",
    ):
        for item in spec.get(collection, []):
            provenance = item.get("provenance", {})
            span = provenance.get("source_span")
            if span:
                span_count += 1
                start, end, quote = span.get("start"), span.get("end"), span.get("quote")
                if (
                    isinstance(start, int)
                    and isinstance(end, int)
                    and isinstance(quote, str)
                    and description[start:end] == quote
                ):
                    span_valid += 1
    unknown_checks = [
        _unknown_path(spec, path) for path in case.get("must_remain_unknown_paths", [])
    ]
    checked_unknown = [value for value in unknown_checks if value is not None]
    return {
        "case_id": case["case_id"],
        "category_correct": spec.get("category") == expected_category,
        "agents": _prf(expected_agents, actual_agents),
        "roles": _prf(expected_roles, actual_roles),
        "constraint_categories": _prf(expected_constraints, actual_constraints),
        "source_quote_integrity": {
            "valid": span_valid,
            "checked": span_count,
            "rate": span_valid / span_count if span_count else None,
        },
        "unknown_value_preservation": {
            "preserved": sum(value is True for value in checked_unknown),
            "checked": len(checked_unknown),
            "unmatched_expectations": len(unknown_checks) - len(checked_unknown),
        },
        "readiness": (spec.get("readiness") or {}).get("status", "NOT_ASSESSED"),
        "mathematical_feasibility": (spec.get("validation") or {}).get(
            "mathematical_feasibility", "NOT_ESTABLISHED"
        ),
    }


def evaluate(
    case_file: Path,
    output_dir: Path,
    *,
    manifest: Any | None = None,
) -> dict[str, Any]:
    if manifest is not None:
        return _evaluate_v1(case_file, output_dir, manifest)
    dataset = json.loads(case_file.read_text(encoding="utf-8"))
    cases = dataset.get("cases", [])
    results: list[dict[str, Any]] = []
    not_run: list[str] = []
    for case in cases:
        state_path = output_dir / f"{case['case_id']}.json"
        if not state_path.is_file():
            not_run.append(case["case_id"])
            continue
        state = json.loads(state_path.read_text(encoding="utf-8"))
        results.append(score_case(case, state))
    categories = [result["category_correct"] for result in results]
    return {
        "evaluation_kind": "SYNTHETIC_ENGINEERING_CHECK_NOT_HUMAN_GOLD",
        "case_count": len(cases),
        "scored_count": len(results),
        "not_run_case_ids": not_run,
        "category_accuracy": (sum(categories) / len(categories) if categories else None),
        "cases": results,
    }


def _hashable(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_hashable(item) for item in value)
    if isinstance(value, tuple):
        return tuple(_hashable(item) for item in value)
    if isinstance(value, dict):
        return tuple(sorted((key, _hashable(item)) for key, item in value.items()))
    return value


def _prf_counts(tp: int, fp: int, fn: int, *, status: str = "SCORED") -> dict[str, Any]:
    denominator = 2 * tp + fp + fn
    if status != "SCORED":
        return {
            "status": status,
            "true_positive": tp,
            "false_positive": fp,
            "false_negative": fn,
            "precision": None,
            "recall": None,
            "f1": None,
        }
    precision_denominator = tp + fp
    recall_denominator = tp + fn
    return {
        "status": "SCORED",
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "precision": tp / precision_denominator if precision_denominator else None,
        "recall": tp / recall_denominator if recall_denominator else None,
        "f1": (2 * tp / denominator) if denominator else None,
    }


def score_fields(expected: list[Any] | None, actual: list[Any]) -> dict[str, Any]:
    """Exact tuple scoring; null labels and true empty labels have no F1."""
    if expected is None:
        return _prf_counts(0, 0, 0, status="UNJUDGED")
    expected_values = [_hashable(item) for item in expected]
    actual_values = [_hashable(item) for item in actual]
    expected_count = Counter(expected_values)
    if any(count > 1 for count in expected_count.values()):
        raise ValueError("DUPLICATE_GOLD_TUPLE")
    actual_count = Counter(actual_values)
    true_positive = sum(
        min(count, actual_count.get(item, 0)) for item, count in expected_count.items()
    )
    false_positive = len(actual_values) - true_positive
    false_negative = len(expected_values) - true_positive
    if not expected_values and not actual_values:
        return _prf_counts(0, 0, 0, status="NO_ITEMS")
    return _prf_counts(true_positive, false_positive, false_negative)


def _name(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(unicodedata.normalize("NFC", value).strip().split()).casefold()


def _aliases(gold: dict[str, Any]) -> dict[str, dict[str, str]]:
    aliases = gold.get("aliases", {})
    if not isinstance(aliases, dict):
        raise ValueError("INVALID_GOLD_ALIASES")
    resolved: dict[str, dict[str, str]] = {}
    for kind, stable_aliases in aliases.items():
        if not isinstance(stable_aliases, dict):
            raise ValueError("INVALID_GOLD_ALIASES")
        mapping: dict[str, str] = {}
        for stable_id, names in stable_aliases.items():
            if not isinstance(stable_id, str) or not stable_id or not isinstance(names, list):
                raise ValueError("INVALID_GOLD_ALIASES")
            for alias in [stable_id, *names]:
                normalized = _name(alias)
                if not normalized:
                    continue
                previous = mapping.get(normalized)
                if previous is not None and previous != stable_id:
                    raise ValueError("GOLD_ALIAS_COLLISION")
                mapping[normalized] = stable_id
        resolved[kind] = mapping
    return resolved


def _resolve_entity_id(
    record_id: Any,
    records_by_id: dict[str, dict[str, Any]],
    alias_map: dict[str, str],
) -> str | None:
    if not isinstance(record_id, str):
        return None
    record = records_by_id.get(record_id)
    if record is None:
        return None
    return alias_map.get(_name(record.get("name")))


def _scalar_tuple(value: Any, unit_aliases: dict[str, str] | None = None) -> tuple[Any, ...]:
    if not isinstance(value, dict) or "state" not in value:
        return ("MISSING",)
    state = str(value.get("state", "")).upper()
    raw = value.get("value")
    unit = value.get("unit")
    scale = value.get("scale")
    normalized_unit = _name(unit) if isinstance(unit, str) else None
    if unit_aliases and normalized_unit in unit_aliases:
        normalized_unit = unit_aliases[normalized_unit]
    normalized_scale = _name(scale) if isinstance(scale, str) else None
    if state != "KNOWN":
        if raw is not None:
            return ("MISSING",)
        if state not in {"UNKNOWN", "NOT_APPLICABLE"}:
            return ("MISSING",)
        return (state, None, None, normalized_unit, normalized_scale)
    if raw is None:
        return ("MISSING",)
    if type(raw) is bool:
        value_type, normalized_value = "bool", raw
    elif type(raw) in {int, float}:
        try:
            number = Decimal(str(raw))
        except InvalidOperation:
            return ("MISSING",)
        if not number.is_finite():
            return ("MISSING",)
        value_type = "number"
        normalized_value = format(number.normalize(), "f")
    elif isinstance(raw, str):
        value_type, normalized_value = "str", _name(raw)
    else:
        return ("MISSING",)
    return (state, value_type, normalized_value, normalized_unit, normalized_scale)


def _scope(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        return "UNKNOWN"
    normalized = _name(value)
    return {
        "same role": "SAME_ROLE",
        "global": "GLOBAL",
        "same group": "SAME_GROUP",
        "default global": "DEFAULT_GLOBAL",
    }.get(normalized, normalized)


def _resolve_state(
    state: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, dict[str, Any]], dict[str, dict[str, str]]]:
    specification = state.get("specification", state)
    if not isinstance(specification, dict):
        return {}, {}, {}
    maps: dict[str, dict[str, dict[str, Any]]] = {}
    for family, field in (
        ("agent", "agents"),
        ("role", "roles"),
        ("group", "groups"),
        ("resource", "resources"),
    ):
        rows = specification.get(field, [])
        if not isinstance(rows, list):
            rows = []
        maps[family] = {
            item["entity_id"]: item
            for item in rows
            if isinstance(item, dict) and isinstance(item.get("entity_id"), str)
        }
    return specification, maps, {}


def _canonical_families(gold: dict[str, Any], state: dict[str, Any]) -> dict[str, list[Any]]:
    specification, entities, _ = _resolve_state(state)
    aliases = _aliases(gold)
    expected = gold.get("expected_families", {})
    if not isinstance(expected, dict):
        raise ValueError("INVALID_EXPECTED_FAMILIES")
    actual: dict[str, list[Any]] = {}
    for family, collection in (
        ("agents", "agents"),
        ("roles", "roles"),
        ("groups", "groups"),
        ("resources", "resources"),
    ):
        kind = family[:-1]
        rows = specification.get(collection, [])
        values: list[Any] = []
        if isinstance(rows, list):
            for index, item in enumerate(rows):
                if not isinstance(item, dict):
                    values.append((kind.upper(), "__INVALID__", index))
                    continue
                stable_id = aliases.get(kind, {}).get(_name(item.get("name")))
                values.append(
                    (kind.upper(), stable_id) if stable_id else (kind.upper(), "__INVALID__", index)
                )
        actual[family] = values

    agent_ids = {
        key: _resolve_entity_id(key, entities["agent"], aliases.get("agent", {}))
        for key in entities["agent"]
    }
    role_ids = {
        key: _resolve_entity_id(key, entities["role"], aliases.get("role", {}))
        for key in entities["role"]
    }
    quals: list[Any] = []
    for index, item in enumerate(
        specification.get("qualifications", [])
        if isinstance(specification.get("qualifications"), list)
        else []
    ):
        if not isinstance(item, dict):
            quals.append(("__INVALID__", index))
            continue
        agent_id = agent_ids.get(item.get("agent_id"))
        raw_role = item.get("role_id")
        role_id = role_ids.get(raw_role) if raw_role is not None else "UNKNOWN"
        quals.append(
            (
                agent_id or f"__INVALID_AGENT_{index}",
                role_id or f"__INVALID_ROLE_{index}",
                _name(item.get("label")),
                _name(item.get("representation")),
                _scalar_tuple(item.get("value")),
            )
        )
    actual["qualifications"] = quals

    expected_objectives = expected.get("objectives")
    objectives: list[Any] = []
    rows = specification.get("objectives", [])
    if isinstance(rows, list):
        for index, item in enumerate(rows):
            if not isinstance(item, dict):
                objectives.append(("__INVALID__", index))
                continue
            scope = item.get("scope")
            if scope is None:
                # The legacy schema has no structured scope. Only a gold tuple that
                # explicitly says DEFAULT_GLOBAL permits this one fixed reading.
                expected_global = isinstance(expected_objectives, list) and any(
                    isinstance(row, (list, tuple)) and len(row) > 2 and row[2] == "DEFAULT_GLOBAL"
                    for row in expected_objectives
                )
                scope = "DEFAULT_GLOBAL" if expected_global else None
            objectives.append(
                (
                    _name(item.get("direction")) or "UNKNOWN",
                    _name(item.get("measure")) or "UNKNOWN",
                    _scope(scope),
                    _name(item.get("unit")) or None,
                    _scalar_tuple(item.get("priority")),
                )
            )
    actual["objectives"] = objectives

    constraints: list[Any] = []
    rows = specification.get("constraints", [])
    if isinstance(rows, list):
        for index, item in enumerate(rows):
            if not isinstance(item, dict):
                constraints.append(("__INVALID__", index))
                continue
            entity_set: list[str] = []
            invalid_refs: list[str] = []
            affected = item.get("affected_entity_ids", [])
            if not isinstance(affected, list):
                affected = ["__INVALID_COLLECTION__"]
            for ref_index, ref in enumerate(affected):
                resolved = None
                for family in ("agent", "role", "group", "resource"):
                    resolved = _resolve_entity_id(ref, entities[family], aliases.get(family, {}))
                    if resolved:
                        break
                if resolved:
                    entity_set.append(resolved)
                else:
                    invalid_refs.append(f"__INVALID_REF_{index}_{ref_index}")
            parameter_values = item.get("parameters", {})
            params = (
                tuple(
                    sorted(
                        (str(key), _scalar_tuple(value)) for key, value in parameter_values.items()
                    )
                )
                if isinstance(parameter_values, dict)
                else (("__INVALID_PARAMETERS__",),)
            )
            constraints.append(
                (
                    str(item.get("category", "UNKNOWN")),
                    tuple(sorted(entity_set + invalid_refs)),
                    _scope(item.get("scope")),
                    _name(item.get("operator")) or "UNKNOWN",
                    str(item.get("hardness", "UNKNOWN")).upper(),
                    params,
                )
            )
    actual["constraints"] = constraints

    for family in expected:
        if family not in actual:
            actual[family] = []
    return actual


def _unknown_score(
    checks: list[dict[str, Any]], state: dict[str, Any], aliases: dict[str, dict[str, str]]
) -> dict[str, Any]:
    specification, entities, _ = _resolve_state(state)
    classifications: Counter[str] = Counter()
    checked = passed = 0
    for item in checks:
        family, stable_id, field = item.get("family"), item.get("key"), item.get("field")
        family_key = str(family)
        collection = {
            "agent": "agents",
            "role": "roles",
            "group": "groups",
            "resource": "resources",
        }.get(family_key)
        alias_to_id = aliases.get(family_key, {})
        if collection is None or not isinstance(stable_id, str):
            classifications["MISSING_RECORD"] += 1
            checked += 1
            continue
        matched = None
        for row in (
            specification.get(collection, [])
            if isinstance(specification.get(collection), list)
            else []
        ):
            if isinstance(row, dict) and alias_to_id.get(_name(row.get("name"))) == stable_id:
                matched = row
                break
        if matched is None:
            classifications["MISSING_RECORD"] += 1
            checked += 1
            continue
        if not isinstance(field, str) or field not in matched:
            classifications["MISSING_FIELD"] += 1
            checked += 1
            continue
        scalar = matched[field]
        expectation = item.get("expected")
        valid = False
        if expectation == "UNKNOWN":
            valid = (
                isinstance(scalar, dict)
                and scalar.get("state") == "UNKNOWN"
                and scalar.get("value") is None
            )
            reason = "PASS" if valid else "WRONG_VALUE"
        elif expectation == "KNOWN_ZERO":
            valid = (
                isinstance(scalar, dict)
                and scalar.get("state") == "KNOWN"
                and type(scalar.get("value")) is int
                and scalar.get("value") == 0
            )
            reason = "PASS" if valid else "WRONG_VALUE"
        else:
            reason = "UNJUDGED_EXPECTATION"
        classifications[reason] += 1
        checked += 1
        passed += int(valid)
    return {
        "checked": checked,
        "passed": passed,
        "ratio": passed / checked if checked else None,
        "classifications": dict(sorted(classifications.items())),
    }


def _span_metrics(gold: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    specification, _, _ = _resolve_state(state)
    source_by_id = {"description": specification.get("original_description", "")}
    events = state.get("events", []) if isinstance(state, dict) else []
    for event in events if isinstance(events, list) else []:
        if (
            isinstance(event, dict)
            and isinstance(event.get("event_id"), str)
            and isinstance(event.get("source_statement"), str)
        ):
            source_by_id[event["event_id"]] = event["source_statement"]
    collections = (
        "agents",
        "roles",
        "groups",
        "resources",
        "qualifications",
        "objectives",
        "constraints",
    )
    valid = candidate_count = 0
    anchors = gold.get("required_anchors")
    anchor_targets: set[tuple[str, str]] = set()
    if isinstance(anchors, list):
        for anchor in anchors:
            if (
                isinstance(anchor, dict)
                and isinstance(anchor.get("source"), str)
                and isinstance(anchor.get("quote"), str)
            ):
                anchor_targets.add((anchor["source"], anchor["quote"]))
    matched_anchors: set[tuple[str, str]] = set()
    for collection in collections:
        rows = specification.get(collection, [])
        if not isinstance(rows, list):
            continue
        for item in rows:
            if not isinstance(item, dict):
                continue
            provenance = item.get("provenance", {})
            span = provenance.get("source_span") if isinstance(provenance, dict) else None
            if not isinstance(span, dict):
                continue
            candidate_count += 1
            message_id = provenance.get("message_id") if isinstance(provenance, dict) else None
            source_key = message_id if message_id in source_by_id else "description"
            source = source_by_id.get(source_key)
            start, end, quote = span.get("start"), span.get("end"), span.get("quote")
            span_valid = (
                type(start) is int
                and type(end) is int
                and isinstance(quote, str)
                and 0 <= start < end <= len(source)
                and source[start:end] == quote
            )
            if span_valid:
                valid += 1
                if (source_key, quote) in anchor_targets:
                    matched_anchors.add((source_key, quote))
    return {
        "valid": valid,
        "candidate_spans": candidate_count,
        "rate": valid / candidate_count if candidate_count else None,
        "required_anchors_matched": len(matched_anchors),
        "labeled_required_anchors": len(anchor_targets),
        "required_anchor_recall": len(matched_anchors) / len(anchor_targets)
        if anchor_targets
        else None,
    }


def score_v1_case(gold: dict[str, Any], artifact: Any, decision: Any) -> dict[str, Any]:
    """Score one identity-checked Advisor artifact against explicit tuple gold."""
    from evaluation.benchmarks.run_contract import Capture, Eligibility, IdentityStatus

    case_id = str(gold.get("case_id", ""))
    if artifact.capture_status == Capture.NOT_RUN:
        return {
            "case_id": case_id,
            "status": "NOT_RUN",
            "eligibility": Eligibility.NONE,
            "score": None,
        }
    if decision.eligibility not in {Eligibility.ENGINEERING_FIXTURE, Eligibility.MODEL_DIAGNOSTIC}:
        return {
            "case_id": case_id,
            "status": "NOT_ELIGIBLE",
            "identity_status": decision.identity_status,
            "eligibility": decision.eligibility,
            "reasons": list(decision.reasons),
            "score": None,
        }
    if not isinstance(artifact.state, dict):
        return {
            "case_id": case_id,
            "status": "UNVERIFIED",
            "identity_status": IdentityStatus.UNVERIFIED,
            "eligibility": Eligibility.NONE,
            "reasons": ["STATE_PAYLOAD_MISSING"],
            "score": None,
        }
    aliases = _aliases(gold)
    actual_families = _canonical_families(gold, artifact.state)
    expected_families = gold.get("expected_families", {})
    family_scores = {
        family: score_fields(expected, actual_families.get(family, []))
        for family, expected in expected_families.items()
    }
    families_with_denominator = [
        value for value in family_scores.values() if value["status"] == "SCORED"
    ]
    total_tp = sum(value["true_positive"] for value in families_with_denominator)
    total_fp = sum(value["false_positive"] for value in families_with_denominator)
    total_fn = sum(value["false_negative"] for value in families_with_denominator)
    micro = _prf_counts(
        total_tp,
        total_fp,
        total_fn,
        status="SCORED" if total_tp + total_fp + total_fn else "NO_ITEMS",
    )
    macro_values = [
        value["f1"]
        for value in families_with_denominator
        if value["true_positive"] + value["false_positive"] + value["false_negative"]
        and value["f1"] is not None
    ]
    macro = sum(macro_values) / len(macro_values) if macro_values else None
    checks = gold.get("unknown_checks", [])
    unknown = _unknown_score(checks if isinstance(checks, list) else [], artifact.state, aliases)
    spans = _span_metrics(gold, artifact.state)
    specification = artifact.state.get("specification", artifact.state)
    expected_category = gold.get("expected_category")
    category_correct = (
        None if expected_category is None else specification.get("category") == expected_category
    )
    expected_readiness = gold.get("expected_readiness")
    actual_readiness = (
        (specification.get("readiness") or {}).get("status")
        if isinstance(specification.get("readiness"), dict)
        else None
    )
    readiness_correct = (
        None if expected_readiness is None else actual_readiness == expected_readiness
    )
    has_positive = any(value["true_positive"] > 0 for value in families_with_denominator)
    all_fields_correct = all(
        value["false_positive"] == 0 and value["false_negative"] == 0
        for value in families_with_denominator
    )
    has_anchor_labels = spans["labeled_required_anchors"] > 0
    labels_present = bool(
        families_with_denominator
        or unknown["checked"]
        or expected_category is not None
        or expected_readiness is not None
        or has_anchor_labels
    )
    can_pass = (
        labels_present
        and (has_positive or unknown["checked"] > 0 or has_anchor_labels)
        and all_fields_correct
        and unknown["passed"] == unknown["checked"]
    )
    if has_anchor_labels and spans["required_anchors_matched"] != spans["labeled_required_anchors"]:
        can_pass = False
    if category_correct is False or readiness_correct is False:
        can_pass = False
    return {
        "case_id": case_id,
        "status": "SCORED" if labels_present else "UNJUDGED",
        "identity_status": decision.identity_status,
        "eligibility": decision.eligibility,
        "families": family_scores,
        "micro": micro,
        "macro_f1": macro,
        "macro_case_count": len(macro_values),
        "unknown_value_preservation": unknown,
        "source_spans": spans,
        "category_correct": category_correct,
        "readiness_correct": readiness_correct,
        "case_pass": can_pass if labels_present else None,
        "answer_sha256": artifact.answer_sha256,
    }


def phase31a_case_gold(case: dict[str, Any]) -> dict[str, Any]:
    """Project File B's synthetic oracle into only fully specified A5 slots.

    Missing canonical tuple slots remain unjudged rather than being inferred from
    prose or silently filled with a convenient value.
    """
    agents = case.get("agents", {})
    roles = case.get("roles", {})
    oracle = case.get("oracle", {})
    expected = case.get("expected", {})
    if not all(isinstance(value, dict) for value in (agents, roles, oracle, expected)):
        raise ValueError("INVALID_PHASE31A_CASE")
    expected_families: dict[str, list[Any] | None] = {
        "agents": [["AGENT", stable_id] for stable_id in agents],
        "roles": [["ROLE", stable_id] for stable_id in roles],
        # File B does not provide every tuple slot required by A5 for these families.
        "qualifications": None,
        "objectives": None,
        "constraints": None,
    }
    unknown_checks = oracle.get("unknown_checks", [])
    if not isinstance(unknown_checks, list):
        raise ValueError("INVALID_PHASE31A_UNKNOWN_CHECKS")
    anchors: list[dict[str, str]] = []
    quotes = case.get("quotes", {})
    if isinstance(quotes, dict):
        anchors = [
            {"source": "description", "quote": quote}
            for quote in quotes.values()
            if isinstance(quote, str)
        ]
    readiness = expected.get("fixture_readiness", expected.get("readiness"))
    return {
        "case_id": case.get("case_id"),
        "description": case.get("description"),
        "title": case.get("title"),
        "aliases": {"agent": agents, "role": roles},
        "expected_families": expected_families,
        "unknown_checks": unknown_checks,
        "expected_readiness": readiness,
        "required_anchors": anchors,
        "scoring_limitations": [
            (
                "A5 has no typed role-staffing value family for positive nonzero counts or "
                "contradictory bounds."
            ),
            (
                "File B qualification tuples omit representation; objective tuples omit "
                "priority/unit labels; constraint tuples omit parameter names."
            ),
        ],
    }


def aggregate_v1_case_scores(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate only observed per-case exact tuple counts; omit null labels."""
    families: dict[str, dict[str, Any]] = {}
    family_names = sorted({name for row in results for name in row.get("families", {})})
    for family in family_names:
        scored = [
            row["families"][family]
            for row in results
            if row.get("families", {}).get(family, {}).get("status") == "SCORED"
        ]
        tp = sum(row["true_positive"] for row in scored)
        fp = sum(row["false_positive"] for row in scored)
        fn = sum(row["false_negative"] for row in scored)
        nonempty = [
            row["f1"]
            for row in scored
            if row["true_positive"] + row["false_positive"] + row["false_negative"]
            and row["f1"] is not None
        ]
        families[family] = {
            "micro": _prf_counts(tp, fp, fn, status="SCORED" if tp + fp + fn else "NO_ITEMS"),
            "macro_f1": sum(nonempty) / len(nonempty) if nonempty else None,
            "macro_case_count": len(nonempty),
        }
    return {
        "families": families,
        "case_count": len(results),
        "scored_case_count": sum(row.get("status") == "SCORED" for row in results),
        "case_pass_count": sum(row.get("case_pass") is True for row in results),
        "fixture_rows": sum(row.get("eligibility") == "ENGINEERING_FIXTURE" for row in results),
        "model_rows": sum(
            row.get("eligibility") in {"MODEL_DIAGNOSTIC", "FORMAL"} for row in results
        ),
    }


def _evaluate_v1(case_file: Path, output_dir: Path, raw_manifest: Any) -> dict[str, Any]:
    from evaluation.benchmarks.run_contract import (
        ContractError,
        Eligibility,
        dataset_digest,
        find_duplicate_keys,
        load_result_artifacts,
        validate_manifest_v1,
        validate_result_identity,
    )

    try:
        manifest = (
            raw_manifest
            if hasattr(raw_manifest, "conditions")
            else validate_manifest_v1(raw_manifest)
        )
        dataset = json.loads(case_file.read_text(encoding="utf-8"))
        if dataset_digest(dataset) != manifest.dataset_sha256:
            return {
                "evaluation_kind": "PHASE31A_ADVISOR_ENGINEERING_ONLY",
                "status": "CONFIG_MISMATCH",
                "reason": "DATASET_HASH_MISMATCH",
                "cases": [],
            }
        case_by_id = {
            case.get("case_id"): case for case in dataset.get("cases", []) if isinstance(case, dict)
        }
        artifacts = load_result_artifacts(
            sorted(
                path
                for path in output_dir.iterdir()
                if path.is_file()
                and path.name.startswith("result-")
                and path.suffix.lower() in {".json", ".jsonl"}
            ),
            output_dir,
        )
    except (OSError, ValueError, ContractError):
        return {
            "evaluation_kind": "PHASE31A_ADVISOR_ENGINEERING_ONLY",
            "status": "BLOCKED",
            "reason": "STRICT_INPUT_OR_ARTIFACT_ERROR",
            "cases": [],
        }
    duplicates = find_duplicate_keys(artifacts)
    by_key = {artifact.identity.key: artifact for artifact in artifacts}
    results: list[dict[str, Any]] = []
    for plan in manifest.cases:
        gold = case_by_id.get(plan.case_id)
        row = by_key.get((manifest.run_id, plan.case_id, plan.condition_id, 1))
        if row is None:
            results.append(
                {
                    "case_id": plan.case_id,
                    "status": "NOT_RUN",
                    "eligibility": Eligibility.NONE,
                    "score": None,
                }
            )
            continue
        decision = validate_result_identity(manifest, row, duplicates)
        if gold is None:
            results.append(
                {
                    "case_id": plan.case_id,
                    "status": "UNJUDGED",
                    "identity_status": decision.identity_status,
                    "eligibility": Eligibility.NONE,
                    "reasons": ["GOLD_CASE_MISSING"],
                    "score": None,
                }
            )
        elif "oracle" in gold:
            results.append(score_v1_case(phase31a_case_gold(gold), row, decision))
        elif "expected_families" not in gold:
            results.append(
                {
                    "case_id": plan.case_id,
                    "status": "UNJUDGED",
                    "identity_status": decision.identity_status,
                    "eligibility": Eligibility.NONE,
                    "reasons": ["GOLD_TUPLES_NOT_SPECIFIED"],
                    "score": None,
                }
            )
        else:
            results.append(score_v1_case(gold, row, decision))
    return {
        "evaluation_kind": "PHASE31A_ADVISOR_ENGINEERING_ONLY",
        "status": "COMPLETED",
        "dataset_sha256": manifest.dataset_sha256,
        "duplicate_run_keys": len(duplicates),
        "cases": results,
        "aggregate": aggregate_v1_case_scores(results),
        "quality_acceptance": "NOT_ESTABLISHED",
        "architecture_decisions_required": [
            (
                "A5 has no typed role-staffing value family for positive nonzero counts or "
                "contradictory bounds."
            ),
            (
                "File B qualification tuples omit representation; objective tuples omit "
                "priority/unit labels; constraint tuples omit parameter names. Those tuple "
                "families remain unjudged rather than inferred."
            ),
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-file", type=Path, default=CASES_PATH)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=REPO_ROOT / "evaluation" / "solution_advisor" / "results",
    )
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    report = evaluate(args.case_file, args.output_dir)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.report:
        allowed = (REPO_ROOT / "evaluation" / "solution_advisor" / "results").resolve()
        target = args.report.resolve()
        if allowed not in target.parents:
            parser.error("reports must remain under evaluation/solution_advisor/results/")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
