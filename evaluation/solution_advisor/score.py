"""Score local Solution Advisor outputs against synthetic review targets.

Synthetic targets are engineering fixtures, not academic or human gold labels.
"""

from __future__ import annotations

import argparse
import json
import re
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


def evaluate(case_file: Path, output_dir: Path) -> dict[str, Any]:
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
