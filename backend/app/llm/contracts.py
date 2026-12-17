"""Normalized, synchronous language-model contracts shared by RAG and Agent code."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Literal, Mapping, Protocol

MessageRole = Literal["system", "user", "assistant", "tool"]
UsageSource = Literal["provider_reported", "locally_estimated", "unavailable"]
CompletionReason = Literal[
    "stop",
    "tool_calls",
    "length",
    "content_filter",
    "refusal",
    "not_generated",
    "unknown",
]
ProviderErrorCode = Literal[
    "authentication_failure",
    "rate_limited",
    "provider_unavailable",
    "connection_timeout",
    "generation_timeout",
    "context_limit_exceeded",
    "unsupported_capability",
    "invalid_request",
    "invalid_response",
    "output_truncated",
    "safety_refusal",
    "external_data_blocked",
    "unknown_provider_error",
]


@dataclass(frozen=True)
class LLMMessage:
    role: MessageRole
    content: str
    name: str | None = None
    tool_call_id: str | None = None
    tool_calls: tuple[NormalizedToolCall, ...] = ()


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    parameters: Mapping[str, object]


@dataclass(frozen=True)
class NormalizedToolCall:
    call_id: str
    name: str
    arguments: Mapping[str, object]


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_input_tokens: int | None = None
    source: UsageSource = "unavailable"

    def __post_init__(self) -> None:
        for value in (self.input_tokens, self.output_tokens, self.cached_input_tokens):
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value < 0
            ):
                raise ValueError("token usage values must be non-negative integers or None")
        if self.source == "unavailable" and any(
            value is not None
            for value in (self.input_tokens, self.output_tokens, self.cached_input_tokens)
        ):
            raise ValueError("unavailable usage cannot contain token counts")

    @property
    def total_tokens(self) -> int | None:
        if self.input_tokens is None or self.output_tokens is None:
            return None
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True)
class PayloadGrant:
    """Calling-side approval for one exact serialized outbound component."""

    component_id: str
    digest: str
    classification: Literal["SYNTHETIC_APPROVED", "UNVERIFIED"]


@dataclass(frozen=True)
class GenerationRequest:
    messages: tuple[LLMMessage, ...]
    request_id: str | None = None
    response_schema: Mapping[str, object] | None = None
    json_output: bool = False
    tools: tuple[ToolDefinition, ...] = ()
    max_output_tokens: int | None = None
    temperature: float | None = None
    deadline_seconds: float | None = None
    task: Literal["research", "agent", "conversation"] = "research"
    # Exact persisted rights labels. Empty/unknown labels are denied for external inference.
    data_classifications: tuple[str, ...] = ()
    # Internal outbound authorization; deliberately absent from public API schemas.
    payload_grants: tuple[PayloadGrant, ...] = ()
    evidence_characters: int = 0
    evidence_count: int = 0
    max_prompt_characters: int | None = None

    def __post_init__(self) -> None:
        if not self.messages:
            raise ValueError("generation requests need at least one message")
        if self.max_output_tokens is not None and self.max_output_tokens < 1:
            raise ValueError("max_output_tokens must be positive")
        if self.deadline_seconds is not None and self.deadline_seconds <= 0:
            raise ValueError("deadline_seconds must be positive")
        if self.temperature is not None and not 0 <= self.temperature <= 2:
            raise ValueError("temperature must be between zero and two")
        if self.evidence_characters < 0:
            raise ValueError("evidence_characters cannot be negative")
        if self.evidence_count < 0:
            raise ValueError("evidence_count cannot be negative")
        if self.max_prompt_characters is not None and self.max_prompt_characters < 1:
            raise ValueError("max_prompt_characters must be positive")
        if not isinstance(self.payload_grants, tuple) or any(
            not isinstance(grant, PayloadGrant) for grant in self.payload_grants
        ):
            raise ValueError("payload grants must be an immutable tuple of PayloadGrant values")

    @property
    def prompt_characters(self) -> int:
        """Count serialized prompt text, tool schemas, tool history, and output schema.

        This is a transport-independent character budget, not a tokenizer estimate.
        Provider-specific token usage remains separately reported.
        """
        payload = {
            "messages": [
                {
                    "role": message.role,
                    "content": message.content,
                    "name": message.name,
                    "tool_call_id": message.tool_call_id,
                    "tool_calls": [
                        {
                            "id": call.call_id,
                            "name": call.name,
                            "arguments": dict(call.arguments),
                        }
                        for call in message.tool_calls
                    ],
                }
                for message in self.messages
            ],
            "tools": [
                {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": dict(tool.parameters),
                }
                for tool in self.tools
            ],
            "response_schema": dict(self.response_schema) if self.response_schema else None,
        }
        try:
            serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        except (TypeError, ValueError) as error:
            raise ValueError("generation prompt data must be JSON serializable") from error
        return len(serialized)


@dataclass(frozen=True)
class GenerationResult:
    text: str | None
    tool_calls: tuple[NormalizedToolCall, ...]
    provider: str
    model_id: str
    completion_reason: CompletionReason = "unknown"
    usage: TokenUsage = field(default_factory=TokenUsage)
    request_id: str | None = None
    provider_request_id: str | None = None
    latency_ms: int = 0
    # Only allowlisted, non-secret scalar metadata belongs here.
    metadata: Mapping[str, str | int | float | bool | None] = field(default_factory=dict)


@dataclass(frozen=True)
class ModelCapabilities:
    tool_calling: bool = False
    parallel_tool_calling: bool = False
    json_output: bool = False
    schema_constrained_output: bool = False
    streaming: bool = False
    system_instructions: bool = True
    reasoning_controls: bool = False
    context_window_tokens: int | None = None
    max_output_tokens: int | None = None
    max_prompt_characters: int | None = None
    usage_reporting: bool = False
    source: Literal["verified_spec", "operator_configured", "unknown"] = "unknown"


class LLMProvider(Protocol):
    provider_name: str
    model_id: str
    execution_location: Literal["local", "external"]
    capabilities: ModelCapabilities

    def generate(self, request: GenerationRequest) -> GenerationResult: ...


class LLMProviderError(RuntimeError):
    """Provider-neutral failure category; messages are safe and contain no raw payload."""

    code: ProviderErrorCode = "unknown_provider_error"
    retryable: bool = False

    def __init__(self, safe_message: str, *, retryable: bool | None = None) -> None:
        super().__init__(safe_message)
        if retryable is not None:
            self.retryable = retryable
