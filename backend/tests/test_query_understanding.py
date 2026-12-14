"""General task interpretation without a domain concept vocabulary."""

import pytest

from app.rag.definition_retrieval import parse_definition_query
from app.rag.query_understanding import understand_query


@pytest.mark.parametrize(
    ("question", "task", "aspect", "concept"),
    [
        ("What are the drawbacks of RBC?", "critical_analysis", "limitations", "RBC"),
        ("What is the goal of RBC?", "objective_explanation", "objectives", "RBC"),
        ("Tell me about the goal of RBC.", "objective_explanation", "objectives", "RBC"),
        ("What are the applications of E-CARGO?", "application_search", "applications", "E-CARGO"),
        (
            "What is the role of RBC in clinical planning?",
            "objective_explanation",
            "functions",
            "RBC",
        ),
    ],
)
def test_aspect_questions_are_not_misclassified_as_direct_definitions(
    question: str, task: str, aspect: str, concept: str
) -> None:
    parsed = understand_query(question)

    assert parsed.primary_task == task
    assert aspect in parsed.requested_aspects
    assert concept in parsed.target_concepts
    assert parsed.definition_target is None
    assert parse_definition_query(question) is None


@pytest.mark.parametrize(
    ("question", "target"),
    [
        ("What is E-CARGO?", "E-CARGO"),
        ("Definition of GMRA", "GMRA"),
        ("What is Group Multi-Role Assignment?", "Group Multi-Role Assignment"),
        ("How is collaborative team structure defined?", "collaborative team structure"),
        (
            "How is collaborative team structure defined in the indexed literature?",
            "collaborative team structure",
        ),
        ("\u4ec0\u4e48\u662fGMRA\uff1f", "GMRA"),
    ],
)
def test_direct_definitions_remain_domain_independent(question: str, target: str) -> None:
    parsed = understand_query(question)
    definition = parse_definition_query(question)

    assert parsed.primary_task == "definition"
    assert parsed.definition_target == target
    assert definition is not None
    assert definition.target_concept == target


def test_why_important_extracts_the_research_concept() -> None:
    parsed = understand_query("Why is role-based assignment important?")

    assert parsed.primary_task == "objective_explanation"
    assert "significance" in parsed.requested_aspects
    assert "role-based assignment" in parsed.target_concepts
    assert parsed.definition_target is None


def test_comparison_and_mathematical_aspect_are_both_preserved() -> None:
    parsed = understand_query("Compare the mathematical formulations of GRA and GMRA.")

    assert parsed.primary_task == "comparison"
    assert "mathematical_analysis" in parsed.secondary_tasks
    assert "mathematical_formulation" in parsed.requested_aspects
    assert parsed.target_concepts == ("GRA", "GMRA")
    assert parsed.complexity == "high"


def test_chinese_aspect_and_uncertain_fallback_are_explicit() -> None:
    aspect = understand_query("RBC\u7684\u4e3b\u8981\u76ee\u6807\u662f\u4ec0\u4e48\uff1f")
    ambiguous = understand_query("Explain that again")

    assert aspect.primary_task == "objective_explanation"
    assert aspect.language == "mixed"
    assert "RBC" in aspect.target_concepts
    assert ambiguous.primary_task == "ambiguous_follow_up"
    assert ambiguous.uncertain is True
