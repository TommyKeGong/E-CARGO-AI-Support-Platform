"""Estimate costs only from provider-reported token usage and a dated rate file."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any


def estimate_cost(
    pricing: dict[str, Any],
    *,
    provider: str,
    model_id: str,
    usage: dict[str, Any],
) -> dict[str, Any]:
    if usage.get("source") != "provider_reported":
        return {"estimated_cost": None, "status": "usage_unavailable_or_estimated"}
    rate = next(
        (
            item
            for item in pricing.get("rates", [])
            if item.get("provider") == provider and item.get("model_id") == model_id
        ),
        None,
    )
    if rate is None:
        return {"estimated_cost": None, "status": "pricing_not_configured"}
    input_count, output_count = usage.get("input_tokens"), usage.get("output_tokens")
    if (
        isinstance(input_count, bool)
        or not isinstance(input_count, int)
        or input_count < 0
        or isinstance(output_count, bool)
        or not isinstance(output_count, int)
        or output_count < 0
    ):
        return {"estimated_cost": None, "status": "provider_usage_incomplete"}
    cached = usage.get("cached_input_tokens") or 0
    if isinstance(cached, bool) or not isinstance(cached, int) or not 0 <= cached <= input_count:
        return {"estimated_cost": None, "status": "provider_usage_incomplete"}
    input_rate = Decimal(str(rate["input_per_million"]))
    cached_rate = rate.get("cached_input_per_million")
    if cached and cached_rate is None:
        return {"estimated_cost": None, "status": "cached_input_rate_missing"}
    regular_input = input_count - cached
    total = (
        Decimal(regular_input) * input_rate
        + Decimal(cached) * Decimal(str(cached_rate or 0))
        + Decimal(output_count) * Decimal(str(rate["output_per_million"]))
    ) / Decimal(1_000_000)
    return {
        "estimated_cost": str(total),
        "status": "estimated_not_invoice",
        "currency": pricing.get("currency"),
        "pricing_version": pricing.get("version"),
        "effective_date": pricing.get("effective_date"),
    }


def load_pricing(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))
