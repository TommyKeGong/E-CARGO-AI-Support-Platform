"""Server-side model profiles; API callers cannot select a provider or endpoint."""

from __future__ import annotations

import os
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

from app.llm.contracts import ModelCapabilities
from app.rag.providers import ProviderInvalidRequestError


@dataclass(frozen=True)
class ModelProfile:
    profile_id: str
    provider: str
    model_id: str | None
    execution_location: str
    enabled: bool
    capabilities: ModelCapabilities


@dataclass(frozen=True)
class ModelRegistry:
    profiles: Mapping[str, ModelProfile]
    selected_profile: str

    def selected(self) -> ModelProfile:
        profile = self.profiles.get(self.selected_profile)
        if profile is None:
            raise ProviderInvalidRequestError("The configured model profile does not exist.")
        if not profile.enabled:
            if profile.provider == "ollama" and not profile.model_id:
                raise ProviderInvalidRequestError("OLLAMA_MODEL must be configured.")
            raise ProviderInvalidRequestError("The configured model profile is disabled.")
        return profile

    @classmethod
    def from_environment(cls) -> "ModelRegistry":
        output_limit = _positive_int("OLLAMA_MAX_OUTPUT_TOKENS", 1024)
        local_model = os.getenv("OLLAMA_MODEL", "").strip() or None
        online_enabled = _flag("ONLINE_INFERENCE_ENABLED")
        allowed_providers = {
            item.strip().casefold()
            for item in os.getenv("ONLINE_PROVIDER_ALLOWLIST", "").split(",")
            if item.strip()
        }
        profiles = {
            "local_reference": ModelProfile(
                profile_id="local_reference",
                provider="ollama",
                model_id=local_model,
                execution_location="local",
                enabled=bool(local_model),
                capabilities=ModelCapabilities(
                    tool_calling=_flag("OLLAMA_NATIVE_TOOL_CALLING"),
                    parallel_tool_calling=False,
                    json_output=True,
                    schema_constrained_output=True,
                    streaming=False,
                    system_instructions=True,
                    reasoning_controls=bool(
                        local_model and local_model.casefold().startswith("qwen3")
                    ),
                    # No context-window value is inferred from a model family name.
                    context_window_tokens=None,
                    max_output_tokens=output_limit,
                    max_prompt_characters=_positive_int("LLM_MAX_PROMPT_CHARACTERS", 32_000),
                    usage_reporting=True,
                    source="operator_configured",
                ),
            ),
            "online_candidate": ModelProfile(
                profile_id="online_candidate",
                provider="openai_compatible",
                model_id=os.getenv("OPENAI_COMPAT_MODEL", "").strip() or None,
                execution_location="external",
                enabled=online_enabled and "openai_compatible" in allowed_providers,
                capabilities=ModelCapabilities(
                    tool_calling=_flag("OPENAI_COMPAT_TOOL_CALLING"),
                    parallel_tool_calling=_flag("OPENAI_COMPAT_PARALLEL_TOOL_CALLING"),
                    json_output=_flag("OPENAI_COMPAT_JSON_OUTPUT"),
                    schema_constrained_output=_flag("OPENAI_COMPAT_SCHEMA_OUTPUT"),
                    streaming=_flag("OPENAI_COMPAT_STREAMING"),
                    system_instructions=_flag("OPENAI_COMPAT_SYSTEM_MESSAGES", True),
                    reasoning_controls=_flag("OPENAI_COMPAT_REASONING_CONTROLS"),
                    context_window_tokens=_optional_positive_int("OPENAI_COMPAT_CONTEXT_WINDOW"),
                    max_output_tokens=_positive_int("LLM_MAX_OUTPUT_TOKENS", 1024),
                    max_prompt_characters=_positive_int("EXTERNAL_MAX_REQUEST_CHARACTERS", 30_000),
                    usage_reporting=_flag("OPENAI_COMPAT_USAGE_REPORTING"),
                    source="operator_configured",
                ),
            ),
        }
        requested_profile = os.getenv("RAG_MODEL_PROFILE", "").strip()
        if requested_profile:
            selected = requested_profile
        else:
            legacy = os.getenv("RAG_PROVIDER", "mock").strip().casefold()
            selected = {
                "mock": "mock",
                "ollama": "local_reference",
                "openai_compatible": "online_candidate",
            }.get(legacy, legacy)
        profiles["mock"] = ModelProfile(
            profile_id="mock",
            provider="mock",
            model_id="deterministic-mock",
            execution_location="local",
            enabled=True,
            capabilities=ModelCapabilities(
                json_output=True,
                schema_constrained_output=True,
                system_instructions=True,
                source="operator_configured",
            ),
        )
        return cls(MappingProxyType(profiles), selected)


def _flag(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().casefold()
    if normalized not in {"true", "false", "1", "0", "yes", "no"}:
        raise ProviderInvalidRequestError(f"{name} must be a boolean value.")
    return normalized in {"true", "1", "yes"}


def _positive_int(name: str, default: int) -> int:
    value = os.getenv(name, str(default))
    try:
        parsed = int(value)
    except ValueError as error:
        raise ProviderInvalidRequestError(f"{name} must be a positive integer.") from error
    if parsed < 1:
        raise ProviderInvalidRequestError(f"{name} must be a positive integer.")
    return parsed


def _optional_positive_int(name: str) -> int | None:
    value = os.getenv(name, "").strip()
    if not value:
        return None
    try:
        parsed = int(value)
    except ValueError as error:
        raise ProviderInvalidRequestError(f"{name} must be a positive integer.") from error
    if parsed < 1:
        raise ProviderInvalidRequestError(f"{name} must be a positive integer.")
    return parsed
