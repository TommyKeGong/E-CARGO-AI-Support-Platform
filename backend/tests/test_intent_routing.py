"""Regression checks for the conservative pre-retrieval intent router."""

import json
from collections.abc import Generator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

import app.main as main_module
from app.db import get_db_session
from app.main import app
from app.rag.intent import route_query
from app.rag.providers import OllamaProvider
from app.schemas import ConversationMessage

CASES_PATH = next(
    parent / "evaluation" / "intent-routing" / "cases.json"
    for parent in Path(__file__).resolve().parents
    if (parent / "evaluation" / "intent-routing" / "cases.json").is_file()
)


def _acceptance_cases() -> list[dict[str, object]]:
    return json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("case", _acceptance_cases(), ids=lambda case: case["question"])
def test_user_acceptance_cases_route_to_expected_intents(case: dict[str, object]) -> None:
    history = [ConversationMessage.model_validate(item) for item in case.get("history", [])]
    decision = route_query(str(case["question"]), history)

    assert decision.intent == case["expected_intent"]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("HI!!!", "greeting"),
        ("你好！", "greeting"),
        ("谢谢。", "greeting"),
        ("嗨，GRA 是什么？", "research"),
        ("你好，E-CARGO 有哪些应用？", "research"),
        ("Can you compare those methods?", "research"),
        ("Explain that again", "research"),
        ("What does it mean for role assignment?", "research"),
        ("Tell me a joke about E-CARGO", "general_chat"),
        ("Can you help me compare GMRA and GRA?", "research"),
    ],
)
def test_multilingual_and_adversarial_variations_remain_conservative(
    question: str, expected: str
) -> None:
    assert route_query(question).intent == expected


@pytest.mark.parametrize(
    "question",
    [
        "What is E-CARGO?",
        "What is Group Role Assignment?",
        "What is the difference between GRA and GMRA?",
    ],
)
def test_core_ecargo_questions_stay_on_the_shared_research_path(question: str) -> None:
    decision = route_query(question)

    assert decision.intent == "research"
    assert decision.response_mode == "research"
    assert decision.retrieval_question == question


def test_follow_up_uses_only_actual_prior_research_questions_and_is_bounded() -> None:
    history = [
        ConversationMessage(role="user", content="What is E-CARGO?"),
        ConversationMessage(
            role="assistant", content="Invented assistant text is not retrieval evidence."
        ),
        ConversationMessage(role="user", content="What does E-CARGO's role model mean?"),
    ]
    decision = route_query("Explain that again", history)

    assert decision.intent == "follow_up"
    assert decision.retrieval_question is not None
    assert len(decision.retrieval_question) <= 500
    assert "What is E-CARGO?" in decision.retrieval_question
    assert "Invented assistant text" not in decision.retrieval_question
    assert route_query("Can you compare those methods?", history).intent == "follow_up"


def test_uncertain_or_compound_academic_messages_fall_through_to_research() -> None:
    assert route_query("Hi, what is GMRA?").intent == "research"
    assert route_query("Thanks, explain GRA constraints").intent == "research"
    assert route_query("What is E-CARGO?").response_mode == "research"


@pytest.mark.parametrize(
    ("question", "expected_intent"),
    [("Hello!", "greeting"), ("你好", "greeting"), ("What can you do?", "system_help")],
)
async def test_conversation_api_skips_retrieval_embedding_and_ollama(
    monkeypatch: pytest.MonkeyPatch,
    question: str,
    expected_intent: str,
) -> None:
    def no_database_use() -> Generator[object, None, None]:
        yield object()

    def fail_if_called(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("The greeting fast path must not enter retrieval or model inference.")

    monkeypatch.setattr(main_module, "run_grounded_rag", fail_if_called)
    monkeypatch.setattr(main_module, "get_local_encoder", fail_if_called)
    monkeypatch.setattr(main_module, "get_default_provider", fail_if_called)
    app.dependency_overrides[get_db_session] = no_database_use
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/ask",
                json={"question": question, "top_k": 5, "debug_retrieval": True},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["intent"] == expected_intent
    assert body["response_mode"] in {"conversation", "help"}
    assert body["citations"] == []
    assert body["evidence"] == []
    assert body["debug_retrieval"] is None
    assert body["retrieval"]["retrieved_count"] == 0
    assert body["retrieval"]["selected_count"] == 0


async def test_general_chat_can_use_optional_qwen_without_retrieval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_database_use() -> Generator[object, None, None]:
        yield object()

    class GeneralProvider:
        provider_name = "ollama"

        def generate_conversation(self, _question: str) -> str:
            return "A short, clearly fictional joke."

    def fail_if_called(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("General conversation must not enter grounded retrieval.")

    monkeypatch.setattr(main_module, "run_grounded_rag", fail_if_called)
    monkeypatch.setattr(main_module, "get_local_encoder", fail_if_called)
    monkeypatch.setattr(main_module, "get_default_provider", lambda: GeneralProvider())
    app.dependency_overrides[get_db_session] = no_database_use
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/v1/ask", json={"question": "Tell me a joke"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["intent"] == "general_chat"
    assert body["response_mode"] == "conversation"
    assert body["provider"] == "ollama"
    assert body["answer"] == "A short, clearly fictional joke."
    assert body["citations"] == []
    assert body["evidence"] == []
    assert body["retrieval"]["retrieved_count"] == 0


async def test_contextual_follow_up_reuses_research_context_for_rag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_database_use() -> Generator[object, None, None]:
        yield object()

    seen: dict[str, object] = {}

    def research_response(
        _db: object,
        question: str,
        _top_k: int,
        _debug_retrieval: bool = False,
        *,
        retrieval_question: str | None = None,
    ) -> main_module.AskResponse:
        seen["retrieval_question"] = retrieval_question
        return main_module.AskResponse(
            question=question,
            answer="A source-grounded follow-up answer.",
            status="answered",
            provider="test",
            citations=[],
            evidence=[],
            retrieval=main_module.RetrievalResponse(
                search_type="semantic",
                model_id="test-model",
                model_revision="test-revision",
                distance_metric="cosine",
                retrieved_count=1,
                selected_count=1,
            ),
        )

    monkeypatch.setattr(main_module, "run_grounded_rag", research_response)
    app.dependency_overrides[get_db_session] = no_database_use
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/ask",
                json={
                    "question": "Explain that again",
                    "history": [{"role": "user", "content": "What is E-CARGO?"}],
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["question"] == "Explain that again"
    assert response.json()["intent"] == "follow_up"
    assert response.json()["response_mode"] == "research"
    assert "What is E-CARGO?" in str(seen["retrieval_question"])


async def test_agent_greeting_skips_the_bounded_research_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_database_use() -> Generator[object, None, None]:
        yield object()

    def fail_if_called(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("The greeting fast path must not start the research agent.")

    monkeypatch.setattr(main_module, "get_default_agent_provider", fail_if_called)
    monkeypatch.setattr(main_module, "get_local_encoder", fail_if_called)
    monkeypatch.setattr(main_module, "get_default_provider", fail_if_called)
    app.dependency_overrides[get_db_session] = no_database_use
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/agent/ask",
                json={"question": "你好", "max_tool_calls": 5, "debug_trace": True},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["intent"] == "greeting"
    assert body["citations"] == []
    assert body["evidence"] == []
    assert body["tool_call_count"] == 0
    assert body["debug_trace"] == []


def test_ollama_general_generation_is_bounded_nonthinking_and_uncited() -> None:
    observed: dict[str, object] = {}

    def requester(url: str, body: bytes, timeout_seconds: float) -> tuple[int, bytes]:
        observed.update(url=url, payload=json.loads(body), timeout_seconds=timeout_seconds)
        return 200, json.dumps(
            {"response": "Why did the role get promoted? It had a great part."}
        ).encode()

    provider = OllamaProvider(model="qwen3:4b", timeout_seconds=120, requester=requester)
    answer = provider.generate_conversation("Tell me a joke")

    assert "Why did the role" in answer
    assert observed["url"] == "http://127.0.0.1:11434/api/generate"
    assert observed["timeout_seconds"] == 15.0
    payload = observed["payload"]
    assert payload["think"] is False  # type: ignore[index]
    assert payload["stream"] is False  # type: ignore[index]
    assert payload["options"]["num_predict"] == 128  # type: ignore[index]
    assert "citations" not in payload  # type: ignore[operator]
    assert "Do not reveal private reasoning" in payload["prompt"]  # type: ignore[index,operator]


def test_no_retrieval_metadata_keeps_legacy_api_fields() -> None:
    decision = route_query("Thanks")
    response = main_module._ask_intent_response("Thanks", decision)

    assert response.model_dump().keys() >= {
        "question",
        "answer",
        "status",
        "provider",
        "citations",
        "evidence",
        "debug_retrieval",
        "retrieval",
        "invalid_citation_count",
    }


def test_name_question_uses_the_current_product_identity() -> None:
    decision = route_query("Who are you?")

    assert decision.response_mode == "conversation"
    assert decision.response_text == (
        "I am the E-CARGO Research Copilot for evidence-grounded academic research."
    )
