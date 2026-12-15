"""Mock-testable adapter for the OpenAI Chat Completions protocol.

This is an explicitly configured external endpoint adapter, not a claim that every
OpenAI-compatible server implements identical capabilities or semantics.
"""

from __future__ import annotations

import json
import math
import os
import socket
from dataclasses import dataclass
from time import monotonic
from typing import Callable, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.llm.contracts import (
    GenerationRequest,
    GenerationResult,
    LLMMessage,
    ModelCapabilities,
    NormalizedToolCall,
    TokenUsage,
    ToolDefinition,
)
from app.llm.policy import ExternalInferencePolicy
from app.rag.providers import (
    ProviderAuthenticationError,
    ProviderContextLimitError,
    ProviderError,
    ProviderInvalidRequestError,
    ProviderOutputError,
    ProviderRateLimitError,
    ProviderRefusalError,
    ProviderTimeoutError,
    UnsupportedCapabilityError,
)


@dataclass(frozen=True)
class HTTPResult:
    status: int
    body: bytes
    headers: Mapping[str, str]


Requester = Callable[[str, Mapping[str, str], bytes, float], HTTPResult]
MAX_PROVIDER_RESPONSE_BYTES = 4 * 1024 * 1024


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        return None


def _request_json(
    url: str,
    headers: Mapping[str, str],
    body: bytes,
    timeout_seconds: float,
) -> HTTPResult:
    request = Request(url, data=body, headers=dict(headers), method="POST")
    opener = build_opener(_NoRedirectHandler)
    try:
        with opener.open(request, timeout=timeout_seconds) as response:
            body = response.read(MAX_PROVIDER_RESPONSE_BYTES + 1)
            if len(body) > MAX_PROVIDER_RESPONSE_BYTES:
                raise ProviderOutputError("The external provider response exceeded the size limit.")
            return HTTPResult(
                response.status,
                body,
                {key.casefold(): value for key, value in response.headers.items()},
            )
    except HTTPError as error:
        body = error.read(MAX_PROVIDER_RESPONSE_BYTES + 1)
        if len(body) > MAX_PROVIDER_RESPONSE_BYTES:
            body = b""
        return HTTPResult(
            error.code,
            body,
            {key.casefold(): value for key, value in error.headers.items()},
        )
    except (TimeoutError, socket.timeout) as error:
        raise ProviderTimeoutError("The external model request timed out.") from error
    except URLError as error:
        if isinstance(error.reason, (TimeoutError, socket.timeout)):
            raise ProviderTimeoutError("The external model connection timed out.") from error
        raise ProviderError("The configured external model endpoint is unavailable.") from error


def _normalize_base_url(value: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ProviderInvalidRequestError(
            "The external model base URL must be an allowlisted HTTPS URL."
        )
    return value.rstrip("/")


def _env_flag(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().casefold()
    if normalized not in {"true", "false", "1", "0", "yes", "no"}:
        raise ProviderInvalidRequestError(f"{name} must be a boolean value.")
    return normalized in {"true", "1", "yes"}


class OpenAICompatibleProvider:
    """Server-configured Chat Completions adapter with a fail-closed egress guard."""

    provider_name = "openai_compatible"
    execution_location = "external"

    def __init__(
        self,
        *,
        model: str,
        base_url: str,
        allowed_base_urls: tuple[str, ...],
        api_key: str,
        capabilities: ModelCapabilities,
        policy: ExternalInferencePolicy,
        timeout_seconds: float = 30.0,
        requester: Requester = _request_json,
    ) -> None:
        if not model.strip():
            raise ProviderInvalidRequestError("OPENAI_COMPAT_MODEL must be configured.")
        normalized = _normalize_base_url(base_url)
        allowlist = {_normalize_base_url(item) for item in allowed_base_urls if item.strip()}
        if normalized not in allowlist:
            raise ProviderInvalidRequestError(
                "The external model endpoint is not in the server-side URL allowlist."
            )
        if not api_key.strip():
            raise ProviderAuthenticationError("The external provider credential is unavailable.")
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ProviderInvalidRequestError("The provider timeout must be positive.")
        self.model_id = model.strip()
        self.base_url = normalized
        self._api_key = api_key
        self.capabilities = capabilities
        self.policy = policy
        self.timeout_seconds = timeout_seconds
        self.requester = requester

    @classmethod
    def from_environment(cls) -> "OpenAICompatibleProvider":
        if not _env_flag("ONLINE_INFERENCE_ENABLED"):
            raise UnsupportedCapabilityError("Online inference is disabled by default.")
        if not _env_flag("EXTERNAL_EVIDENCE_TRANSFER_ENABLED"):
            raise UnsupportedCapabilityError("External evidence transfer is disabled by policy.")
        allowed_providers = {
            item.strip().casefold()
            for item in os.getenv("ONLINE_PROVIDER_ALLOWLIST", "").split(",")
            if item.strip()
        }
        if "openai_compatible" not in allowed_providers:
            raise UnsupportedCapabilityError("The external provider is not allowlisted.")
        urls = tuple(
            item.strip()
            for item in os.getenv("ONLINE_PROVIDER_ALLOWED_BASE_URLS", "").split(",")
            if item.strip()
        )
        allowed_statuses = frozenset(
            item.strip().casefold()
            for item in os.getenv("EXTERNAL_ALLOWED_RIGHTS_STATUSES", "").split(",")
            if item.strip()
        )
        try:
            timeout = float(os.getenv("ONLINE_PROVIDER_TIMEOUT_SECONDS", "30"))
            output_limit = int(os.getenv("LLM_MAX_OUTPUT_TOKENS", "1024"))
            max_chars = int(os.getenv("EXTERNAL_MAX_EVIDENCE_CHARACTERS", "10000"))
            max_items = int(os.getenv("EXTERNAL_MAX_EVIDENCE_ITEMS", "15"))
        except ValueError as error:
            raise ProviderInvalidRequestError(
                "External provider numeric settings are invalid."
            ) from error
        if not math.isfinite(timeout) or timeout <= 0:
            raise ProviderInvalidRequestError("External provider timeout must be positive.")
        if not 32 <= output_limit <= 4096 or max_chars < 1 or max_items < 1:
            raise ProviderInvalidRequestError("External provider limits are out of range.")
        capabilities = ModelCapabilities(
            tool_calling=_env_flag("OPENAI_COMPAT_TOOL_CALLING"),
            parallel_tool_calling=_env_flag("OPENAI_COMPAT_PARALLEL_TOOL_CALLING"),
            json_output=_env_flag("OPENAI_COMPAT_JSON_OUTPUT"),
            schema_constrained_output=_env_flag("OPENAI_COMPAT_SCHEMA_OUTPUT"),
            streaming=_env_flag("OPENAI_COMPAT_STREAMING"),
            system_instructions=_env_flag("OPENAI_COMPAT_SYSTEM_MESSAGES", True),
            reasoning_controls=_env_flag("OPENAI_COMPAT_REASONING_CONTROLS"),
            context_window_tokens=_optional_positive_int("OPENAI_COMPAT_CONTEXT_WINDOW"),
            max_output_tokens=output_limit,
            max_prompt_characters=_positive_int("EXTERNAL_MAX_REQUEST_CHARACTERS", 30_000),
            usage_reporting=_env_flag("OPENAI_COMPAT_USAGE_REPORTING"),
            source="operator_configured",
        )
        policy = ExternalInferencePolicy(
            enabled=True,
            allowed_rights_statuses=allowed_statuses,
            max_evidence_characters=max_chars,
            max_evidence_items=max_items,
        )
        return cls(
            model=os.getenv("OPENAI_COMPAT_MODEL", ""),
            base_url=os.getenv("OPENAI_COMPAT_BASE_URL", ""),
            allowed_base_urls=urls,
            api_key=os.getenv("OPENAI_COMPAT_API_KEY", ""),
            capabilities=capabilities,
            policy=policy,
            timeout_seconds=timeout,
        )

    def generate(self, request: GenerationRequest) -> GenerationResult:
        self._validate_capabilities(request)
        self.policy.authorize(request)
        timeout = self.timeout_seconds
        if request.deadline_seconds is not None:
            timeout = min(timeout, request.deadline_seconds)
        if timeout <= 0:
            raise ProviderTimeoutError("The request deadline has expired.")

        payload: dict[str, object] = {
            "model": self.model_id,
            "messages": [self._message_payload(item) for item in request.messages],
            "stream": False,
            "max_completion_tokens": min(
                request.max_output_tokens or self.capabilities.max_output_tokens or 1024,
                self.capabilities.max_output_tokens or 4096,
            ),
        }
        if request.temperature is not None:
            payload["temperature"] = request.temperature
        if request.response_schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "ecargo_response",
                    "strict": True,
                    "schema": dict(request.response_schema),
                },
            }
        elif request.json_output and self.capabilities.json_output:
            payload["response_format"] = {"type": "json_object"}
        if request.tools:
            payload["tools"] = [self._tool_payload(item) for item in request.tools]
            # The current Agent is sequential; do not invite unbudgeted parallel tool execution.
            payload["parallel_tool_calls"] = False

        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        started = monotonic()
        response = self.requester(
            f"{self.base_url}/chat/completions",
            {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            body,
            timeout,
        )
        elapsed_ms = max(0, round((monotonic() - started) * 1000))
        if elapsed_ms > timeout * 1000:
            raise ProviderTimeoutError("The external model request exceeded its deadline.")
        self._raise_for_status(response.status)
        try:
            envelope = json.loads(response.body.decode("utf-8"))
            choice = envelope["choices"][0]
            message = choice["message"]
        except (
            UnicodeDecodeError,
            json.JSONDecodeError,
            KeyError,
            IndexError,
            TypeError,
        ) as error:
            raise ProviderOutputError(
                "The external provider returned an invalid response."
            ) from error
        if not isinstance(message, dict):
            raise ProviderOutputError("The external provider returned an invalid message.")
        refusal = message.get("refusal")
        if isinstance(refusal, str) and refusal.strip():
            raise ProviderRefusalError("The external provider declined the request.")
        content = message.get("content")
        if content is not None and not isinstance(content, str):
            raise ProviderOutputError("The external provider returned unsupported message content.")
        tool_calls = self._normalize_tool_calls(message.get("tool_calls", []))
        finish = choice.get("finish_reason")
        if finish is not None and not isinstance(finish, str):
            raise ProviderOutputError("The external provider returned an invalid finish reason.")
        reason = self._completion_reason(finish, tool_calls)
        usage = self._usage(envelope.get("usage"))
        provider_id = envelope.get("id")
        request_header_id = response.headers.get("x-request-id") or response.headers.get(
            "request-id"
        )
        return GenerationResult(
            text=content.strip() if isinstance(content, str) and content.strip() else None,
            tool_calls=tool_calls,
            provider=self.provider_name,
            model_id=self.model_id,
            completion_reason=reason,
            usage=usage,
            request_id=request.request_id,
            provider_request_id=(
                provider_id if isinstance(provider_id, str) else request_header_id
            ),
            latency_ms=elapsed_ms,
            metadata={"execution_location": "external"},
        )

    def _validate_capabilities(self, request: GenerationRequest) -> None:
        prompt_characters = request.prompt_characters
        limit = request.max_prompt_characters or self.capabilities.max_prompt_characters
        if limit is not None and prompt_characters > limit:
            raise ProviderContextLimitError(
                "The request exceeds the configured provider prompt character budget."
            )
        if not self.capabilities.system_instructions and any(
            item.role == "system" for item in request.messages
        ):
            raise UnsupportedCapabilityError(
                "The configured model does not support system messages."
            )
        if request.response_schema is not None and not self.capabilities.schema_constrained_output:
            raise UnsupportedCapabilityError(
                "The configured model profile does not enable schema-constrained output."
            )
        if request.tools and not self.capabilities.tool_calling:
            raise UnsupportedCapabilityError(
                "The configured model profile does not enable tool calling."
            )
        if (
            request.max_output_tokens is not None
            and self.capabilities.max_output_tokens is not None
            and request.max_output_tokens > self.capabilities.max_output_tokens
        ):
            raise UnsupportedCapabilityError(
                "The requested output budget exceeds the model profile."
            )

    @staticmethod
    def _message_payload(message: LLMMessage) -> dict[str, object]:
        payload = {"role": message.role, "content": message.content}
        if message.name:
            payload["name"] = message.name
        if message.tool_call_id:
            payload["tool_call_id"] = message.tool_call_id
        if message.tool_calls:
            payload["tool_calls"] = [
                {
                    "id": call.call_id,
                    "type": "function",
                    "function": {
                        "name": call.name,
                        "arguments": json.dumps(
                            dict(call.arguments), ensure_ascii=False, separators=(",", ":")
                        ),
                    },
                }
                for call in message.tool_calls
            ]
        return payload

    @staticmethod
    def _tool_payload(tool: ToolDefinition) -> dict[str, object]:
        return {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": dict(tool.parameters),
                "strict": True,
            },
        }

    @staticmethod
    def _normalize_tool_calls(value: object) -> tuple[NormalizedToolCall, ...]:
        if value is None:
            return ()
        if not isinstance(value, list):
            raise ProviderOutputError("The external provider returned invalid tool calls.")
        normalized: list[NormalizedToolCall] = []
        for item in value:
            if not isinstance(item, dict):
                raise ProviderOutputError("The external provider returned an invalid tool call.")
            function = item.get("function")
            if not isinstance(function, dict):
                raise ProviderOutputError("The external provider returned an invalid tool call.")
            call_id = item.get("id")
            name = function.get("name")
            arguments = function.get("arguments")
            if not isinstance(call_id, str) or not call_id or not isinstance(name, str) or not name:
                raise ProviderOutputError("The external provider returned an invalid tool call.")
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except json.JSONDecodeError as error:
                    raise ProviderOutputError(
                        "The external provider returned malformed tool arguments."
                    ) from error
            if not isinstance(arguments, dict):
                raise ProviderOutputError(
                    "The external provider returned malformed tool arguments."
                )
            normalized.append(NormalizedToolCall(call_id, name, arguments))
        return tuple(normalized)

    @staticmethod
    def _completion_reason(value: object, tool_calls: tuple[NormalizedToolCall, ...]):
        if value == "length":
            return "length"
        if tool_calls or value == "tool_calls":
            return "tool_calls"
        if value == "stop":
            return "stop"
        if value in {"content_filter", "safety"}:
            return "content_filter"
        return "unknown"

    @staticmethod
    def _usage(value: object) -> TokenUsage:
        if not isinstance(value, dict):
            return TokenUsage()
        prompt = value.get("prompt_tokens")
        completion = value.get("completion_tokens")
        details = value.get("prompt_tokens_details")
        cached = details.get("cached_tokens") if isinstance(details, dict) else None
        parsed = []
        for item in (prompt, completion, cached):
            if item is None:
                parsed.append(None)
            elif isinstance(item, int) and not isinstance(item, bool) and item >= 0:
                parsed.append(item)
            else:
                raise ProviderOutputError("The external provider returned invalid usage data.")
        if all(item is None for item in parsed):
            return TokenUsage()
        return TokenUsage(
            input_tokens=parsed[0],
            output_tokens=parsed[1],
            cached_input_tokens=parsed[2],
            source="provider_reported",
        )

    @staticmethod
    def _raise_for_status(status: int) -> None:
        if 200 <= status < 300:
            return
        if status in {401, 403}:
            raise ProviderAuthenticationError("The external provider rejected authentication.")
        if status == 429:
            raise ProviderRateLimitError("The external provider rate limit was reached.")
        if status in {408, 504}:
            raise ProviderTimeoutError("The external model request timed out.")
        if status in {413, 422}:
            raise ProviderContextLimitError("The provider rejected the request context size.")
        if status == 400:
            raise ProviderInvalidRequestError("The external provider rejected the request format.")
        raise ProviderError("The external model endpoint returned an unsuccessful response.")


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


def _positive_int(name: str, default: int) -> int:
    value = os.getenv(name, str(default))
    try:
        parsed = int(value)
    except ValueError as error:
        raise ProviderInvalidRequestError(f"{name} must be a positive integer.") from error
    if parsed < 1:
        raise ProviderInvalidRequestError(f"{name} must be a positive integer.")
    return parsed
