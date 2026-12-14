"""Tests for generic definition intent and the isolated retrieval experiment."""

import os
from collections.abc import Generator

import pytest
from sqlalchemy.orm import Session

from app.db import create_database_engine
from app.embeddings.local import LOCAL_EMBEDDING_DIMENSION, generate_local_embeddings
from app.models import AcademicDocument, DocumentChunk
from app.rag.definition_retrieval import (
    definition_aware_search,
    definition_evidence_signal,
    normalize_concept,
    parse_definition_query,
)
from app.research_tools import ResearchTools


class FakeEncoder:
    def encode(self, sentences: list[str], **_kwargs: object) -> list[list[float]]:
        vectors: list[list[float]] = []
        for _sentence in sentences:
            vector = [0.0] * LOCAL_EMBEDDING_DIMENSION
            vector[0] = 1.0
            vectors.append(vector)
        return vectors


@pytest.fixture()
def database_session() -> Generator[Session, None, None]:
    database_url = os.environ.get("DATABASE_URL")
    if database_url is None:
        pytest.skip("DATABASE_URL required for PostgreSQL integration tests")
    engine = create_database_engine(database_url)
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    try:
        yield session
    finally:
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()
        engine.dispose()


@pytest.mark.parametrize(
    ("question", "target"),
    [
        ("What is E-CARGO?", "E-CARGO"),
        ("Define GMRA.", "GMRA"),
        ("Definition of GRA", "GRA"),
        ("What does Qualification mean?", "Qualification"),
        ("Explain the concept of Cooperation", "Cooperation"),
        ("How is an unseen synthetic term defined?", "unseen synthetic term"),
        ("什么是冲突？", "冲突"),
        ("角色分配的定义是什么？", "角色分配"),
        ("How is GMRA defined in the paper?", "GMRA"),
    ],
)
def test_definition_intent_extracts_arbitrary_targets(question: str, target: str) -> None:
    intent = parse_definition_query(question)

    assert intent is not None
    assert intent.target_concept == target
    assert intent.original_question == question


@pytest.mark.parametrize(
    "question",
    [
        "Why is role-based assignment important?",
        "What is GMRA and why is it useful?",
        "Definition of GMRA versus GRA",
        "Which applications use E-CARGO?",
        "How does the literature address conflict in collaboration?",
    ],
)
def test_definition_intent_does_not_force_compound_or_nondefinition_queries(
    question: str,
) -> None:
    assert parse_definition_query(question) is None


def test_concept_normalization_handles_hyphen_variants() -> None:
    assert normalize_concept("E‐CARGO") == normalize_concept("e-cargo")


def test_definition_signal_requires_target_and_rewards_nearby_generic_cue() -> None:
    assert definition_evidence_signal("GMRA refers to a role assignment model.", "GMRA") == 2
    assert definition_evidence_signal("GMRA appears in one example.", "GMRA") == 1
    assert definition_evidence_signal("This passage defines another concept.", "GMRA") == 0


def _add_definition_document(
    session: Session, document_id: str, definition_text: str, mention_text: str
) -> tuple[str, str]:
    session.add(
        AcademicDocument(
            document_id=document_id,
            title=None,
            authors=None,
            publication_year=None,
            publication_venue=None,
            doi=None,
            source_filename=f"{document_id}.pdf",
            content_hash=(document_id.lower() * 64)[:64],
            rights_status="unknown",
            page_count=1,
        )
    )
    definition_id = f"{document_id}-DEF"
    mention_id = f"{document_id}-MENTION"
    session.add_all(
        [
            DocumentChunk(
                chunk_id=definition_id,
                document_id=document_id,
                section_id=None,
                chunk_index=0,
                chunk_text=definition_text,
                pdf_page_index=0,
                pdf_page_number=1,
                printed_page_label=None,
            ),
            DocumentChunk(
                chunk_id=mention_id,
                document_id=document_id,
                section_id=None,
                chunk_index=1,
                chunk_text=mention_text,
                pdf_page_index=0,
                pdf_page_number=1,
                printed_page_label=None,
            ),
        ]
    )
    session.flush()
    generate_local_embeddings(session, FakeEncoder(), document_id=document_id)
    return definition_id, mention_id


def test_experimental_search_ranks_definition_for_unseen_concept_and_honors_source_filter(
    database_session: Session,
) -> None:
    target = "Flurblex"
    definition_id, _mention_id = _add_definition_document(
        database_session,
        "TEST-DEF-EXPERIMENT-A",
        "Flurblex is defined as a synthetic coordination concept in this test fixture.",
        "The Flurblex concept appears in a sample application.",
    )
    other_definition_id, _ = _add_definition_document(
        database_session,
        "TEST-DEF-EXPERIMENT-B",
        "Flurblex refers to another synthetic coordination concept in a second source.",
        "The second source mentions Flurblex in a sample application.",
    )
    intent = parse_definition_query(f"Definition of {target}")
    assert intent is not None

    hits = definition_aware_search(
        database_session,
        intent.original_question,
        intent,
        FakeEncoder(),
        top_k=5,
    )
    filtered = definition_aware_search(
        database_session,
        intent.original_question,
        intent,
        FakeEncoder(),
        top_k=5,
        document_ids=["TEST-DEF-EXPERIMENT-B"],
    )

    assert hits[0].result.chunk_id == definition_id
    assert hits[0].definition_signal == 2
    assert other_definition_id in {hit.result.chunk_id for hit in hits}
    assert filtered
    assert {hit.result.document_id for hit in filtered} == {"TEST-DEF-EXPERIMENT-B"}


def test_research_tool_uses_definition_intent_from_original_question(
    database_session: Session,
) -> None:
    definition_id, _mention_id = _add_definition_document(
        database_session,
        "TEST-DEF-TOOL-INTEGRATION",
        "Qorvex is defined as a synthetic concept used only in this test fixture.",
        "A later example mentions Qorvex in a synthetic application.",
    )
    original_question = "What does Qorvex mean?"
    intent = parse_definition_query(original_question)
    assert intent is not None
    tools = ResearchTools(
        database_session,
        FakeEncoder(),
        definition_intent=intent,
    )

    response = tools.search_papers("Qorvex", top_k=5)

    assert response.query == "Qorvex"
    assert response.results[0].chunk_id == definition_id
