from __future__ import annotations

import hashlib
import json
import unittest
from dataclasses import replace

import pytest
from app.llm.contracts import (
    GenerationRequest,
    GenerationResult,
    LLMMessage,
    ModelCapabilities,
    NormalizedToolCall,
    PayloadGrant,
    TokenUsage,
    ToolDefinition,
)
from app.llm.openai_compatible import HTTPResult, OpenAICompatibleProvider
from app.llm.policy import ExternalInferencePolicy
from app.rag.agent import FinalAction, StructuredResearchAgentProvider
from app.rag.evidence import Evidence
from app.rag.generation import parse_grounded_result
from app.rag.providers import (
    ExternalDataBlockedError,
    OllamaProvider,
    ProviderAuthenticationError,
    ProviderContextLimitError,
    ProviderInvalidRequestError,
    ProviderOutputError,
    ProviderOutputTruncatedError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    UnsupportedCapabilityError,
)


def synthetic_grants(
    request: GenerationRequest, classification: str = "SYNTHETIC_APPROVED"
) -> tuple[PayloadGrant, ...]:
    components = {
        f"message:{index}": {
            "role": message.role,
            "content": message.content,
            "name": message.name,
            "tool_call_id": message.tool_call_id,
            "tool_calls": [
                {"id": call.call_id, "name": call.name, "arguments": dict(call.arguments)}
                for call in message.tool_calls
            ],
        }
        for index, message in enumerate(request.messages)
    }
    if request.tools:
        components["tools"] = [
            {
                "name": tool.name,
                "description": tool.description,
                "parameters": dict(tool.parameters),
            }
            for tool in request.tools
        ]
    if request.response_schema is not None:
        components["response_schema"] = dict(request.response_schema)
    return tuple(
        PayloadGrant(
            component_id=component_id,
            digest=hashlib.sha256(
                json.dumps(
                    value,
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                    allow_nan=False,
                ).encode("utf-8")
            ).hexdigest(),
            classification=classification,
        )
        for component_id, value in components.items()
    )


def make_request(**updates) -> GenerationRequest:
    values = {
        "messages": (LLMMessage(role="user", content="question"),),
        "response_schema": {"type": "object"},
        "max_output_tokens": 64,
        "task": "research",
        "data_classifications": ("public",),
        "evidence_count": 1,
        "evidence_characters": 8,
        "max_prompt_characters": 1000,
    }
    values.update(updates)
    if "payload_grants" not in values:
        values["payload_grants"] = synthetic_grants(GenerationRequest(**values))
    return GenerationRequest(**values)


def make_openai(
    requester,
    *,
    capabilities: ModelCapabilities | None = None,
    policy: ExternalInferencePolicy | None = None,
) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        model="mock-model",
        base_url="https://api.example.test/v1",
        allowed_base_urls=("https://api.example.test/v1",),
        api_key="fixture-secret-never-logged",
        capabilities=capabilities
        or ModelCapabilities(
            schema_constrained_output=True,
            json_output=True,
            tool_calling=True,
            max_output_tokens=128,
            max_prompt_characters=1000,
            source="operator_configured",
        ),
        policy=policy
        or ExternalInferencePolicy(
            enabled=True,
            allowed_rights_statuses=frozenset({"public"}),
        ),
        requester=requester,
    )


def test_ollama_adapter_normalizes_chat_text_tools_usage_and_qwen_control() -> None:
    captured = {}

    def requester(url: str, body: bytes, timeout: float):
        captured.update(url=url, body=json.loads(body), timeout=timeout)
        return 200, json.dumps(
            {
                "model": "qwen3:4b",
                "message": {
                    "role": "assistant",
                    "content": "structured result",
                    "tool_calls": [
                        {
                            "function": {
                                "name": "search_papers",
                                "arguments": {"query": "E-CARGO"},
                            }
                        }
                    ],
                },
                "done_reason": "tool_calls",
                "prompt_eval_count": 12,
                "eval_count": 7,
            }
        ).encode()

    provider = OllamaProvider(
        model="qwen3:4b",
        requester=requester,
        capabilities=ModelCapabilities(
            schema_constrained_output=True,
            tool_calling=True,
            reasoning_controls=True,
            max_output_tokens=128,
            source="operator_configured",
        ),
    )
    request = make_request(
        tools=(ToolDefinition("search_papers", "Search papers", {"type": "object"}),),
        response_schema={"type": "object", "properties": {}},
    )
    result = provider.generate(request)
    assert captured["url"].endswith("/api/chat")
    assert captured["body"]["think"] is False
    assert result.text == "structured result"
    assert result.completion_reason == "tool_calls"
    assert result.tool_calls[0].name == "search_papers"
    assert result.usage == TokenUsage(input_tokens=12, output_tokens=7, source="provider_reported")


def test_ollama_qwen_parameter_is_not_sent_for_other_models() -> None:
    captured = []

    def requester(_url: str, body: bytes, _timeout: float):
        captured.append(json.loads(body))
        return 200, b'{"model":"other","message":{"content":"ok"},"done_reason":"stop"}'

    provider = OllamaProvider(model="other-model", requester=requester)
    result = provider.generate(make_request(response_schema=None))
    assert result.text == "ok"
    assert "think" not in captured[0]


def test_openai_compatible_adapter_normalizes_multiple_messages_tools_and_usage() -> None:
    seen = {}

    def requester(url: str, headers, body: bytes, timeout: float) -> HTTPResult:
        seen.update(url=url, headers=dict(headers), body=json.loads(body), timeout=timeout)
        return HTTPResult(
            200,
            json.dumps(
                {
                    "id": "req-provider-1",
                    "choices": [
                        {
                            "finish_reason": "tool_calls",
                            "message": {
                                "role": "assistant",
                                "content": None,
                                "tool_calls": [
                                    {
                                        "id": "call-a",
                                        "function": {
                                            "name": "search_papers",
                                            "arguments": '{"query":"E-CARGO"}',
                                        },
                                    },
                                    {
                                        "id": "call-b",
                                        "function": {
                                            "name": "list_papers",
                                            "arguments": "{}",
                                        },
                                    },
                                ],
                            },
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 21,
                        "completion_tokens": 6,
                        "prompt_tokens_details": {"cached_tokens": 3},
                    },
                }
            ).encode(),
            {"x-request-id": "header-request-1"},
        )

    provider = make_openai(requester)
    request = make_request(
        request_id="correlation-1",
        messages=(
            LLMMessage(role="system", content="Instructions"),
            LLMMessage(role="user", content="Question"),
        ),
        tools=(ToolDefinition("search_papers", "Search", {"type": "object"}),),
    )
    result = provider.generate(request)
    assert seen["url"] == "https://api.example.test/v1/chat/completions"
    assert seen["headers"]["Authorization"] == "Bearer fixture-secret-never-logged"
    assert len(seen["body"]["messages"]) == 2
    assert seen["body"]["parallel_tool_calls"] is False
    assert result.text is None
    assert [item.name for item in result.tool_calls] == ["search_papers", "list_papers"]
    assert result.usage == TokenUsage(
        input_tokens=21,
        output_tokens=6,
        cached_input_tokens=3,
        source="provider_reported",
    )
    assert result.provider_request_id == "req-provider-1"
    assert result.request_id == "correlation-1"


def test_openai_missing_usage_is_not_invented() -> None:
    provider = make_openai(
        lambda *_args: HTTPResult(
            200,
            b'{"choices":[{"finish_reason":"stop","message":{"content":"answer"}}]}',
            {},
        )
    )
    result = provider.generate(make_request(response_schema=None))
    assert result.usage == TokenUsage()


def test_prompt_character_budget_includes_tool_and_response_schemas() -> None:
    request = make_request(
        messages=(LLMMessage(role="user", content="question"),),
        tools=(
            ToolDefinition(
                "search_papers",
                "x" * 400,
                {"type": "object", "properties": {"query": {"type": "string"}}},
            ),
        ),
        response_schema={"type": "object", "description": "y" * 400},
        max_prompt_characters=500,
    )
    assert request.prompt_characters > 500
    provider = make_openai(
        lambda *_args: pytest.fail("over-budget request must not be dispatched"),
        capabilities=ModelCapabilities(
            tool_calling=True,
            schema_constrained_output=True,
            max_output_tokens=128,
            max_prompt_characters=500,
        ),
    )
    with pytest.raises(ProviderContextLimitError):
        provider.generate(request)

    local_provider = OllamaProvider(
        model="qwen3:4b",
        requester=lambda *_args: pytest.fail("over-budget request must not be dispatched"),
        capabilities=ModelCapabilities(
            schema_constrained_output=True,
            reasoning_controls=True,
            max_prompt_characters=500,
        ),
    )
    with pytest.raises(ProviderContextLimitError):
        local_provider.generate(request)


def test_openai_invalid_usage_and_truncation_are_explicit() -> None:
    invalid_usage = make_openai(
        lambda *_args: HTTPResult(
            200,
            b'{"choices":[{"finish_reason":"stop","message":{"content":"ok"}}],'
            b'"usage":{"prompt_tokens":-1}}',
            {},
        )
    )
    with pytest.raises(ProviderOutputError, match="invalid usage"):
        invalid_usage.generate(make_request(response_schema=None))

    truncated = make_openai(
        lambda *_args: HTTPResult(
            200,
            b'{"choices":[{"finish_reason":"length","message":{"content":"partial"}}]}',
            {},
        )
    )
    result = truncated.generate(make_request(response_schema=None))
    assert result.completion_reason == "length"
    with pytest.raises(ProviderOutputTruncatedError):
        parse_grounded_result(
            result,
            [Evidence("DOC-1", "paper.pdf", "CHUNK-1", 1, "Evidence.", 0.9)],
        )


@pytest.mark.parametrize(
    ("status", "error_type"),
    [
        (401, ProviderAuthenticationError),
        (429, ProviderRateLimitError),
        (413, ProviderContextLimitError),
    ],
)
def test_openai_status_errors_are_normalized(status, error_type) -> None:
    provider = make_openai(lambda *_args: HTTPResult(status, b"", {}))
    with pytest.raises(error_type):
        provider.generate(make_request(response_schema=None))


def test_openai_timeout_and_malformed_output_are_normalized() -> None:
    def timeout(*_args):
        raise ProviderTimeoutError("fixture timeout")

    with pytest.raises(ProviderTimeoutError):
        make_openai(timeout).generate(make_request(response_schema=None))
    malformed = make_openai(lambda *_args: HTTPResult(200, b"not-json", {}))
    with pytest.raises(ProviderOutputError):
        malformed.generate(make_request(response_schema=None))


def test_openai_external_egress_fails_closed_and_enforces_rights_and_budget() -> None:
    calls = []
    provider = make_openai(lambda *args: calls.append(args))
    with pytest.raises(ExternalDataBlockedError):
        provider.generate(make_request(data_classifications=("unknown",)))
    with pytest.raises(ExternalDataBlockedError):
        provider.generate(make_request(evidence_characters=10_001))
    assert calls == []


def test_disabled_external_policy_denies_before_dispatch() -> None:
    calls = []
    policy = ExternalInferencePolicy(
        enabled=False,
        allowed_rights_statuses=frozenset({"public"}),
    )
    provider = make_openai(calls.append, policy=policy)
    with pytest.raises(ExternalDataBlockedError):
        provider.generate(make_request())
    assert calls == []


def test_each_payload_component_requires_approved_grant() -> None:
    request = make_request(
        messages=(
            LLMMessage(role="system", content="Synthetic system fixture."),
            LLMMessage(role="user", content="Synthetic question."),
            LLMMessage(
                role="assistant",
                content="",
                tool_calls=(NormalizedToolCall("call-1", "search_papers", {"query": "synthetic"}),),
            ),
            LLMMessage(
                role="tool",
                content="Synthetic tool result.",
                name="search_papers",
                tool_call_id="call-1",
            ),
        ),
        tools=(ToolDefinition("search_papers", "Synthetic search", {"type": "object"}),),
        response_schema={"type": "object", "properties": {"answer": {"type": "string"}}},
    )
    capabilities = ModelCapabilities(
        schema_constrained_output=True,
        tool_calling=True,
        max_output_tokens=128,
        max_prompt_characters=1000,
    )
    sends = []
    provider = make_openai(
        lambda *_args: (
            sends.append("sent"),
            HTTPResult(
                200, b'{"choices":[{"finish_reason":"stop","message":{"content":"ok"}}]}', {}
            ),
        )[1],
        capabilities=capabilities,
    )
    provider.generate(request)
    assert sends == ["sent"]

    blocked_sends = []
    blocked_provider = make_openai(
        lambda *_args: blocked_sends.append("sent"), capabilities=capabilities
    )
    grants = request.payload_grants
    for invalid_grants in (
        grants[:-1],
        (*grants, grants[0]),
        tuple(
            PayloadGrant(grant.component_id, grant.digest, "UNVERIFIED")
            if grant.component_id == "message:1"
            else grant
            for grant in grants
        ),
    ):
        with pytest.raises(ExternalDataBlockedError):
            blocked_provider.generate(replace(request, payload_grants=invalid_grants))
    changed_messages = (
        *request.messages[:-1],
        LLMMessage(role="tool", content="Changed synthetic tool result."),
    )
    with pytest.raises(ExternalDataBlockedError):
        blocked_provider.generate(replace(request, messages=changed_messages))
    assert blocked_sends == []


def test_allowed_conversation_still_requires_component_grants() -> None:
    request = make_request(task="conversation", data_classifications=(), evidence_count=0)
    denied_sends = []
    denied = make_openai(
        lambda *_args: denied_sends.append("sent"),
        policy=ExternalInferencePolicy(enabled=True, allow_conversation=False),
    )
    with pytest.raises(ExternalDataBlockedError):
        denied.generate(request)
    allowed = make_openai(
        lambda *_args: HTTPResult(
            200, b'{"choices":[{"finish_reason":"stop","message":{"content":"ok"}}]}', {}
        ),
        policy=ExternalInferencePolicy(enabled=True, allow_conversation=True),
    )
    with pytest.raises(ExternalDataBlockedError):
        allowed.generate(replace(request, payload_grants=()))
    assert denied_sends == []


class PayloadGrantRegressionTests(unittest.TestCase):
    def test_t19_disabled_external_policy_denies_before_dispatch(self) -> None:
        calls = []
        provider = make_openai(
            lambda *_args: calls.append("sent"),
            policy=ExternalInferencePolicy(
                enabled=False,
                allowed_rights_statuses=frozenset({"public"}),
            ),
        )
        with self.assertRaises(ExternalDataBlockedError):
            provider.generate(make_request())
        self.assertEqual(calls, [])

    def test_conversation_gate_does_not_skip_payload_gate(self) -> None:
        request = make_request(task="conversation", data_classifications=(), evidence_count=0)
        sends = []
        provider = make_openai(
            lambda *_args: sends.append("sent"),
            policy=ExternalInferencePolicy(enabled=True, allow_conversation=True),
        )
        with self.assertRaises(ExternalDataBlockedError):
            provider.generate(replace(request, payload_grants=()))
        self.assertEqual(sends, [])
        provider = make_openai(
            lambda *_args: (
                sends.append("sent"),
                HTTPResult(
                    200, b'{"choices":[{"finish_reason":"stop","message":{"content":"ok"}}]}', {}
                ),
            )[1],
            policy=ExternalInferencePolicy(enabled=True, allow_conversation=True),
        )
        provider.generate(request)
        self.assertEqual(sends, ["sent"])

    def test_t20_each_component_requires_exact_approved_grant(self) -> None:
        request = make_request(
            messages=(
                LLMMessage(role="system", content="Synthetic system fixture."),
                LLMMessage(role="user", content="Synthetic question."),
                LLMMessage(
                    role="assistant",
                    content="",
                    tool_calls=(
                        NormalizedToolCall("call-1", "search_papers", {"query": "synthetic"}),
                    ),
                ),
                LLMMessage(
                    role="tool",
                    content="Synthetic tool result.",
                    name="search_papers",
                    tool_call_id="call-1",
                ),
            ),
            tools=(ToolDefinition("search_papers", "Synthetic search", {"type": "object"}),),
            response_schema={"type": "object", "properties": {"answer": {"type": "string"}}},
        )
        capabilities = ModelCapabilities(
            schema_constrained_output=True,
            tool_calling=True,
            max_output_tokens=128,
            max_prompt_characters=1000,
        )
        sent = []
        provider = make_openai(
            lambda *_args: (
                sent.append("sent"),
                HTTPResult(
                    200, b'{"choices":[{"finish_reason":"stop","message":{"content":"ok"}}]}', {}
                ),
            )[1],
            capabilities=capabilities,
        )
        provider.generate(request)
        self.assertEqual(sent, ["sent"])

        blocked = []
        blocked_provider = make_openai(
            lambda *_args: blocked.append("sent"), capabilities=capabilities
        )
        grants = request.payload_grants
        for grant in grants:
            with self.subTest(component=grant.component_id):
                missing_one = tuple(
                    item for item in grants if item.component_id != grant.component_id
                )
                with self.assertRaises(ExternalDataBlockedError):
                    blocked_provider.generate(replace(request, payload_grants=missing_one))
        unverified = tuple(
            PayloadGrant(item.component_id, item.digest, "UNVERIFIED")
            if item.component_id == "message:1"
            else item
            for item in grants
        )
        with self.assertRaises(ExternalDataBlockedError):
            blocked_provider.generate(replace(request, payload_grants=unverified))
        malformed = tuple(
            PayloadGrant(item.component_id, 17, "SYNTHETIC_APPROVED")
            if item.component_id == "message:1"
            else item
            for item in grants
        )
        with self.assertRaises(ExternalDataBlockedError):
            blocked_provider.generate(replace(request, payload_grants=malformed))
        changed_messages = (
            *request.messages[:-1],
            LLMMessage(role="tool", content="Changed synthetic tool result."),
        )
        with self.assertRaises(ExternalDataBlockedError):
            blocked_provider.generate(replace(request, messages=changed_messages))
        self.assertEqual(blocked, [])


def test_openai_capability_and_allowlist_checks_happen_before_dispatch() -> None:
    provider = make_openai(
        lambda *_args: pytest.fail("request should not be sent"),
        capabilities=ModelCapabilities(
            schema_constrained_output=False,
            max_output_tokens=128,
            max_prompt_characters=1000,
        ),
    )
    with pytest.raises(UnsupportedCapabilityError):
        provider.generate(make_request())
    with pytest.raises(ProviderInvalidRequestError):
        OpenAICompatibleProvider(
            model="mock-model",
            base_url="https://other.example.test/v1",
            allowed_base_urls=("https://api.example.test/v1",),
            api_key="fixture",
            capabilities=provider.capabilities,
            policy=provider.policy,
        )


class AgentGenerationStub:
    provider_name = "fixture"
    model_id = "fixture-model"
    execution_location = "local"
    timeout_seconds = 10
    capabilities = ModelCapabilities(schema_constrained_output=True, max_output_tokens=128)

    def __init__(self, text: str) -> None:
        self.text = text
        self.requests: list[GenerationRequest] = []

    def generate(self, request: GenerationRequest) -> GenerationResult:
        self.requests.append(request)
        return GenerationResult(
            text=self.text,
            tool_calls=(),
            provider=self.provider_name,
            model_id=self.model_id,
            completion_reason="stop",
            usage=TokenUsage(input_tokens=10, output_tokens=4, source="provider_reported"),
        )


def test_agent_provider_uses_normalized_protocol_and_request_scoped_evidence_alias() -> None:
    stub = AgentGenerationStub(
        '{"action":"final","answer":"Grounded claim.","citation_refs":["E1"]}'
    )
    agent = StructuredResearchAgentProvider(stub)
    tool_results = [
        {
            "tool_name": "search_papers",
            "tool_arguments": {"query": "E-CARGO"},
            "result": {
                "results": [
                    {
                        "document_id": "DOC-1",
                        "chunk_id": "CHUNK-1",
                        "pdf_page_number": 4,
                        "chunk_text": "Source evidence.",
                        "content_type": "MAIN_CONTENT",
                        "rights_status": "public",
                    }
                ]
            },
            "citation_candidates": [
                {"document_id": "DOC-1", "chunk_id": "CHUNK-1", "pdf_page_number": 4}
            ],
        }
    ]
    action = agent.next_step("What is E-CARGO?", tool_results, timeout_seconds=5)
    assert isinstance(action, FinalAction)
    assert action.citations[0].chunk_id == "CHUNK-1"
    request = stub.requests[0]
    assert request.task == "agent"
    assert request.data_classifications == ("public",)
    assert request.evidence_count == 1
    assert [message.role for message in request.messages] == ["system", "user", "assistant", "tool"]
    assert request.messages[2].tool_calls == (
        NormalizedToolCall("agent-call-1", "search_papers", {"query": "E-CARGO"}),
    )
    assert request.messages[3].tool_call_id == "agent-call-1"
    assert agent.usage.source == "provider_reported"
    assert agent.latency_ms == 0


def test_agent_provider_rejects_malformed_action_without_fallback() -> None:
    agent = StructuredResearchAgentProvider(AgentGenerationStub('{"action":"run_code"}'))
    with pytest.raises(ProviderOutputError):
        agent.next_step("Question", [])
