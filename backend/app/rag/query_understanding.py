"""High-precision, domain-independent task and aspect parsing for research queries."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

QueryTask = Literal[
    "definition",
    "critical_analysis",
    "objective_explanation",
    "benefit_assessment",
    "application_search",
    "constraint_analysis",
    "mathematical_analysis",
    "comparison",
    "source_specific",
    "ambiguous_follow_up",
    "general_research",
]
QueryComplexity = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class QueryUnderstanding:
    """A transparent deterministic interpretation; this is not a confidence score."""

    original_question: str
    primary_task: QueryTask
    secondary_tasks: tuple[str, ...]
    target_concepts: tuple[str, ...]
    requested_aspects: tuple[str, ...]
    source_constraints: tuple[str, ...]
    language: Literal["en", "zh", "mixed", "unknown"]
    complexity: QueryComplexity
    classification_method: Literal["deterministic_rules"]
    uncertain: bool
    definition_target: str | None = None


_TRAILING = " \t\r\n?.!;:\uff0c\u3002\uff1f\uff01\uff1b\u3001\"'()[]{}"
_DIRECT_DEFINITIONS = (
    re.compile(r"^\s*definition\s+of\s+(?P<target>.+?)\s*[?.!]*\s*$", re.I),
    re.compile(r"^\s*what\s+is\s+(?:the\s+)?definition\s+of\s+(?P<target>.+?)\s*[?.!]*\s*$", re.I),
    re.compile(r"^\s*define\s+(?P<target>.+?)\s*[?.!]*\s*$", re.I),
    re.compile(
        r"^\s*how\s+is\s+(?P<target>.+?)\s+defined"
        r"(?:\s+(?:according\s+to|in)\s+(?:the\s+)?(?:indexed\s+)?"
        r"(?:literature|paper|book|source))?\s*[?.!]*\s*$",
        re.I,
    ),
    re.compile(r"^\s*what\s+does\s+(?P<target>.+?)\s+mean\s*[?.!]*\s*$", re.I),
    re.compile(r"^\s*what\s+is\s+the\s+meaning\s+of\s+(?P<target>.+?)\s*[?.!]*\s*$", re.I),
    re.compile(r"^\s*what\s+is\s+(?P<target>.+?)\s*[?.!]*\s*$", re.I),
    re.compile(r"^\s*explain\s+the\s+concept\s+of\s+(?P<target>.+?)\s*[?.!]*\s*$", re.I),
    re.compile(
        r"^\s*(?:\u4ec0\u4e48\u662f|\u4f55\u4e3a|\u4ec0\u4e48\u53eb)"
        r"\s*(?P<target>.+?)\s*[\uff1f?.\uff01!\u3002]*\s*$"
    ),
    re.compile(
        r"^\s*(?P<target>.+?)\u7684\u5b9a\u4e49\u662f\u4ec0\u4e48"
        r"\s*[\uff1f?.\uff01!\u3002]*\s*$"
    ),
)
_ASPECT_RULES: tuple[tuple[re.Pattern[str], QueryTask, str], ...] = (
    (
        re.compile(
            r"\b(?P<aspect>drawbacks?|limitations?|disadvantages?|weakness(?:es)?|shortcomings?|"
            r"challenges?|risks?)\s+(?:of|for|in|within)\s+(?P<concept>[^?!.;,]+)",
            re.I,
        ),
        "critical_analysis",
        "limitations",
    ),
    (
        re.compile(
            r"\b(?P<aspect>goals?|purposes?|objectives?|aims?|motivations?)\s+"
            r"(?:of|for|in|within)\s+(?P<concept>[^?!.;,]+)",
            re.I,
        ),
        "objective_explanation",
        "objectives",
    ),
    (
        re.compile(
            r"\b(?P<aspect>benefits?|advantages?|strengths?)\s+(?:of|for|in|within)\s+"
            r"(?P<concept>[^?!.;,]+)",
            re.I,
        ),
        "benefit_assessment",
        "benefits",
    ),
    (
        re.compile(
            r"\b(?P<aspect>applications?|uses?|examples?)\s+(?:of|for|in|within)\s+"
            r"(?P<concept>[^?!.;,]+)",
            re.I,
        ),
        "application_search",
        "applications",
    ),
    (
        re.compile(
            r"\b(?P<aspect>roles?|functions?|contributions?)\s+(?:of|for|in|within)\s+"
            r"(?P<concept>[^?!.;,]+)",
            re.I,
        ),
        "objective_explanation",
        "functions",
    ),
    (
        re.compile(
            r"\b(?P<aspect>constraints?|requirements?|assumptions?)\s+"
            r"(?:of|for|in|within)\s+(?P<concept>[^?!.;,]+)",
            re.I,
        ),
        "constraint_analysis",
        "constraints",
    ),
)
_CHINESE_ASPECT = re.compile(
    r"(?P<concept>[^\uff0c\u3002\uff1f\uff01\uff1b,;]{1,100}?)(?:\u7684)?"
    r"(?P<aspect>\u76ee\u6807|\u76ee\u7684|\u4f5c\u7528|\u529f\u80fd|"
    r"\u4f18\u52bf|\u597d\u5904|\u7f3a\u70b9|\u5c40\u9650|\u9650\u5236|"
    r"\u5e94\u7528|\u5f71\u54cd|\u7ea6\u675f)"
    r"(?:\u662f\u4ec0\u4e48|\u6709\u54ea\u4e9b|\u6709\u4ec0\u4e48|\u5982\u4f55)?"
    r"\s*[\uff1f?.\uff01!\u3002]*$"
)
_CHINESE_TASKS: dict[str, QueryTask] = {
    "\u7f3a\u70b9": "critical_analysis",
    "\u5c40\u9650": "critical_analysis",
    "\u9650\u5236": "critical_analysis",
    "\u76ee\u6807": "objective_explanation",
    "\u76ee\u7684": "objective_explanation",
    "\u4f5c\u7528": "objective_explanation",
    "\u529f\u80fd": "objective_explanation",
    "\u7ea6\u675f": "constraint_analysis",
    "\u5e94\u7528": "application_search",
}
_MATH_CUE = re.compile(
    r"\b(?:mathematical|equation|equations|formulation|formula|formulas|variables?)\b|"
    r"\u6570\u5b66|\u516c\u5f0f|\u65b9\u7a0b|\u53d8\u91cf|\u7ea6\u675f",
    re.I,
)
_COMPARISON_CUE = re.compile(
    r"\b(?:compare|comparison|contrast|difference(?:s)?|similarit(?:y|ies)|versus|vs\.?)\b|"
    r"\u6bd4\u8f83|\u5bf9\u6bd4|\u5f02\u540c",
    re.I,
)
_SOURCE_CUE = re.compile(
    r"\b(?:according\s+to|in\s+(?:the\s+)?(?:paper|book|article|study|source)|"
    r"this\s+(?:paper|book|article|study)|selected\s+paper)\b|"
    r"\u6839\u636e.{1,40}(?:\u8bba\u6587|\u4e66|\u6587\u732e)|"
    r"(?:\u8bba\u6587|\u4e66|\u6587\u732e)\u4e2d",
    re.I,
)
_SOURCE_CONSTRAINT = re.compile(
    r"\baccording\s+to\s+(?P<source>[^?!.;,]{1,140})|"
    r"\bin\s+(?P<kind>(?:the\s+)?(?:paper|book|article|study)(?:\s+[^?!.;,]{1,100})?)",
    re.I,
)
_FOLLOW_UP = re.compile(
    r"^\s*(?:can\s+you\s+)?(?:explain\s+(?:that|this|it)\s+again|"
    r"what\s+does\s+(?:that|this|it)\s+mean|give\s+(?:me\s+)?an?\s+example)\s*[?.!]*\s*$",
    re.I,
)
_WHY_IMPORTANCE_CUE = re.compile(
    r"\bwhy\s+(?:is|are)\s+(?P<concept>[^?!.;,]+?)\s+"
    r"(?:important|matters?|significant)\b",
    re.I,
)
_ACRONYM = re.compile(
    r"(?<![A-Za-z0-9])(?:[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+|[A-Z]{2,}[A-Z0-9-]*)(?![A-Za-z0-9])"
)
_MIXED_CONNECTORS = re.compile(
    r"\b(?:and|or|while|whereas|but|because|versus|vs\.?)\b|[,;]|"
    r"\u548c|\u4ee5\u53ca|\u800c|\u4f46\u662f",
    re.I,
)
_CJK = re.compile(r"[\u3400-\u9fff]")
_CHINESE_REQUEST_PREFIX = re.compile(
    r"^(?:\u8bf7\u4ece\u6587\u732e|\u54ea\u4e9b\u8bba\u6587\u8ba8\u8bba|"
    r"\u95ee\u4e00\u4e0b|\u4ece\u6587\u732e|\u6587\u732e\u4e2d|\u8bba\u6587\u8ba8\u8bba|"
    r"\u6709\u54ea\u4e9b|\u54ea\u4e9b|\u4ec0\u4e48|\u5982\u4f55|"
    r"\u4e3a\u4ec0\u4e48|\u6bd4\u8f83|\u5bf9\u6bd4|\u8bf7)+"
)


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().strip(_TRAILING)).strip()


def _direct_definition_target(question: str) -> str | None:
    if not question or len(question) > 500 or _CHINESE_ASPECT.search(question):
        return None
    for pattern in _DIRECT_DEFINITIONS:
        match = pattern.fullmatch(question)
        if match is None:
            continue
        target = _clean(match.group("target"))
        target = re.sub(r"^(?:the|a|an)\s+", "", target, flags=re.I)
        if not target or len(target) > 160:
            return None
        if re.search(r"\b(?:of|for|about|within|according\s+to|in)\b", target, re.I):
            return None
        if _MIXED_CONNECTORS.search(target):
            return None
        return target
    return None


def understand_query(question: str) -> QueryUnderstanding:
    """Separate research task from concept/aspect cues; uncertainty falls back to general search."""
    original = question.strip()[:500]
    aspect_matches: list[tuple[QueryTask, str, str | None]] = []
    for pattern, task, aspect_name in _ASPECT_RULES:
        match = pattern.search(original)
        if match:
            concept = _clean(match.groupdict().get("concept", "")) or None
            aspect_matches.append((task, aspect_name, concept))

    chinese_match = _CHINESE_ASPECT.search(original)
    if chinese_match:
        aspect = chinese_match.group("aspect")
        raw_concept = _clean(chinese_match.group("concept"))
        raw_concept = _CHINESE_REQUEST_PREFIX.sub("", raw_concept)
        raw_concept = re.sub(
            r"^(?:\u89e3\u91ca|\u8ba8\u8bba|\u8bf4\u660e|\u4ecb\u7ecd)",
            "",
            raw_concept,
        )
        raw_concept = re.sub(r"(?:\u7684)?\u4e3b\u8981$", "", raw_concept)
        raw_concept = re.sub(r"(?:\u7684)?\u6570\u5b66$", "", raw_concept)
        raw_concept = re.sub(r"\u7684$", "", raw_concept)
        if _MIXED_CONNECTORS.search(raw_concept):
            raw_concept = ""
        aspect_matches.append(
            (_CHINESE_TASKS.get(aspect, "benefit_assessment"), aspect, raw_concept or None)
        )

    definition_target = _direct_definition_target(original)
    has_comparison = bool(_COMPARISON_CUE.search(original))
    has_math = bool(_MATH_CUE.search(original))
    has_source_constraint = bool(_SOURCE_CUE.search(original))
    why_importance = _WHY_IMPORTANCE_CUE.search(original)
    observed_tasks = [task for task, _aspect, _concept in aspect_matches]

    if has_comparison:
        primary: QueryTask = "comparison"
    elif has_math:
        primary = "mathematical_analysis"
    elif definition_target is not None:
        primary = "definition"
    elif observed_tasks:
        primary = observed_tasks[0]
    elif why_importance:
        primary = "objective_explanation"
    elif has_source_constraint:
        primary = "source_specific"
    elif _FOLLOW_UP.fullmatch(original):
        primary = "ambiguous_follow_up"
    else:
        primary = "general_research"

    secondary: list[str] = []
    for task in [*observed_tasks, *(("mathematical_analysis",) if has_math else ())]:
        if task != primary and task not in secondary:
            secondary.append(task)
    if has_source_constraint and primary != "source_specific":
        secondary.append("source_specific")

    requested_aspects: list[str] = []
    concept_candidates: list[str] = []
    for _task, aspect_name, concept in aspect_matches:
        if aspect_name not in requested_aspects:
            requested_aspects.append(aspect_name)
        if concept and concept not in concept_candidates:
            concept_candidates.append(concept)
    if has_math:
        requested_aspects.append("mathematical_formulation")
    if why_importance:
        requested_aspects.append("significance")
        concept = _clean(why_importance.group("concept"))
        if concept and concept not in concept_candidates:
            concept_candidates.append(concept)
    if definition_target:
        concept_candidates.insert(0, definition_target)
    for acronym in _ACRONYM.findall(original):
        if acronym not in concept_candidates:
            concept_candidates.append(acronym)

    source_constraints = [
        _clean(match.group("source") or match.group("kind") or "")
        for match in _SOURCE_CONSTRAINT.finditer(original)
    ]
    source_constraints = list(dict.fromkeys(item for item in source_constraints if item))
    has_cjk = bool(_CJK.search(original))
    has_latin = bool(re.search(r"[A-Za-z]", original))
    language: Literal["en", "zh", "mixed", "unknown"] = (
        "mixed" if has_cjk and has_latin else "zh" if has_cjk else "en" if has_latin else "unknown"
    )
    uncertain = primary in {"general_research", "ambiguous_follow_up"} or (
        primary == "source_specific" and not source_constraints
    )
    compound = bool(_MIXED_CONNECTORS.search(original)) or len(concept_candidates) > 1
    complexity: QueryComplexity = (
        "high"
        if has_comparison or (has_math and compound) or len(aspect_matches) > 1
        else "medium"
        if compound or requested_aspects or source_constraints
        else "low"
    )

    return QueryUnderstanding(
        original_question=original,
        primary_task=primary,
        secondary_tasks=tuple(secondary),
        target_concepts=tuple(concept_candidates[:6]),
        requested_aspects=tuple(requested_aspects),
        source_constraints=tuple(source_constraints),
        language=language,
        complexity=complexity,
        classification_method="deterministic_rules",
        uncertain=uncertain,
        definition_target=definition_target,
    )
