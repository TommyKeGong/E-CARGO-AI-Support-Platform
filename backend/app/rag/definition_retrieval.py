"""Parse direct definition queries and rank target-bearing evidence generically.

The Research Agent uses this bounded path only for direct, single-target
definition questions. It combines pgvector and PostgreSQL full-text ranks with
reciprocal-rank fusion and does not assign source authority by filename, author,
or inferred document type. Other queries keep the existing dense path.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import case, func, literal, or_, select
from sqlalchemy.dialects.postgresql import REGCONFIG
from sqlalchemy.orm import Session

from app.embeddings.local import (
    LOCAL_MODEL_ID,
    LOCAL_MODEL_REVISION,
    SemanticResult,
    TextEncoder,
    _vectors,
    semantic_search,
)
from app.ingestion.sections import ContentType, bibliography_sql_labels
from app.models import AcademicDocument, ChunkEmbedding, DocumentChunk, DocumentSection
from app.rag.query_understanding import understand_query

_DEFINITION_CUES = re.compile(
    r"\b(?:definition|defined|defines|refers?\s+to|denotes?|means?|is\s+known\s+as|"
    r"is\s+the\s+term\s+for|is\s+a\s+(?:type|form|kind|process|framework|model)\s+of)\b"
    r"|\u5b9a\u4e49\u4e3a|\u662f\u6307|\u6307\u7684\u662f|\u5b9a\u4e49|\u6240\u8c13",
    re.IGNORECASE,
)
_DEFINITION_SENTENCE_CUES = re.compile(
    r"\b(?:defined\s+as|is\s+defined|refers?\s+to|denotes?|means?|"
    r"definition\s+of|is\s+known\s+as|is\s+the\s+term\s+for|"
    r"is\s+(?:a|an|the)\s+(?:[a-z]+\s+){0,3}(?:model|framework|system|method|"
    r"approach|process|concept|structure|strategy|technique|principle|theory)\b)"
    r"|\u5b9a\u4e49\u4e3a|\u662f\u6307|\u6307\u7684\u662f|"
    r"\u610f\u5473\u7740|\u6240\u8c13",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DefinitionQuery:
    """A conservatively parsed definition intent and its target concept."""

    original_question: str
    target_concept: str


@dataclass(frozen=True)
class DefinitionSearchHit:
    """Candidate provenance and rank signals for definition retrieval."""

    result: SemanticResult
    dense_rank: int | None
    lexical_rank: int | None
    reciprocal_rank_score: float
    definition_signal: int


def normalize_concept(value: str) -> str:
    """Normalize punctuation and spacing so acronym hyphen variants compare equally."""
    normalized = unicodedata.normalize("NFKC", value).casefold().replace("_", " ")
    return " ".join(re.findall(r"[^\W_]+", normalized, flags=re.UNICODE))


def parse_definition_query(question: str) -> DefinitionQuery | None:
    """Use shared task understanding; only explicit, single-concept definitions enter this path."""
    understanding = understand_query(question)
    target = understanding.definition_target
    if target is None or not normalize_concept(target):
        return None
    return DefinitionQuery(original_question=question, target_concept=target)


def definition_evidence_signal(text: str, target_concept: str) -> int:
    """Classify target-bearing passages, favoring a nearby generic definition cue.

    0 = target absent; 1 = target present; 2 = target and a generic definition
    cue occur in the same sentence. This is a ranking feature, not proof that a
    passage entails a generated claim.
    """
    normalized_target = normalize_concept(target_concept)
    if not normalized_target:
        return 0
    padded_target = f" {normalized_target} "
    target_found = False
    for sentence in re.split(r"(?<=[.!?;。！？；])\s*", text):
        normalized_sentence = normalize_concept(sentence)
        if padded_target not in f" {normalized_sentence} ":
            continue
        target_found = True
        if _DEFINITION_SENTENCE_CUES.search(sentence) or _DEFINITION_CUES.search(sentence):
            return 2
    return 1 if target_found else 0


def definition_aware_search(
    session: Session,
    question: str,
    intent: DefinitionQuery,
    encoder: TextEncoder,
    *,
    top_k: int = 5,
    document_ids: Sequence[str] | None = None,
    include_bibliography: bool = False,
    lexical_candidate_limit: int = 120,
) -> list[DefinitionSearchHit]:
    """Rank direct definition queries from dense and target-lexical candidates.

    Candidate order uses a categorical definition signal followed by reciprocal
    rank fusion. Raw cosine and PostgreSQL text rank are never added together.
    The user-facing similarity score remains the raw pgvector cosine value.
    """
    if not 1 <= top_k <= 20:
        raise ValueError("top_k must be between 1 and 20")
    if not 1 <= lexical_candidate_limit <= 500:
        raise ValueError("lexical_candidate_limit must be between 1 and 500")

    dense_limit = min(20, max(10, top_k * 4))
    dense_results = semantic_search(
        session,
        question,
        encoder,
        top_k=dense_limit,
        document_ids=document_ids,
        include_bibliography=include_bibliography,
    )
    dense_by_id = {item.chunk_id: item for item in dense_results}
    dense_ranks = {item.chunk_id: index for index, item in enumerate(dense_results, start=1)}

    vector = _vectors(encoder, [question])[0]
    distance = ChunkEmbedding.embedding.cosine_distance(vector).label("cosine_distance")
    config = literal("simple", type_=REGCONFIG())
    text_vector = func.to_tsvector(config, DocumentChunk.chunk_text)
    text_query = func.plainto_tsquery(config, intent.target_concept)
    lexical_score = func.ts_rank_cd(text_vector, text_query).label("lexical_score")
    normalized_heading = func.lower(func.trim(DocumentSection.heading))
    bibliography_labels = bibliography_sql_labels()
    content_type = case(
        (DocumentChunk.section_id.is_(None), ContentType.UNKNOWN.value),
        (DocumentSection.heading.is_(None), ContentType.UNKNOWN.value),
        (normalized_heading.in_(bibliography_labels), ContentType.BIBLIOGRAPHY.value),
        else_=ContentType.MAIN_CONTENT.value,
    ).label("content_type")
    statement = (
        select(
            DocumentChunk,
            AcademicDocument.source_filename,
            distance,
            content_type,
            AcademicDocument.retrieval_weight,
            AcademicDocument.rights_status,
            lexical_score,
        )
        .join(ChunkEmbedding, ChunkEmbedding.chunk_id == DocumentChunk.chunk_id)
        .join(AcademicDocument, AcademicDocument.document_id == DocumentChunk.document_id)
        .outerjoin(DocumentSection, DocumentSection.section_id == DocumentChunk.section_id)
        .where(ChunkEmbedding.model_id == LOCAL_MODEL_ID)
        .where(ChunkEmbedding.model_revision == LOCAL_MODEL_REVISION)
        .where(text_vector.op("@@")(text_query))
        .order_by(lexical_score.desc(), distance)
        .limit(lexical_candidate_limit)
    )
    if document_ids is not None:
        statement = statement.where(DocumentChunk.document_id.in_(list(document_ids)))
    if not include_bibliography:
        statement = statement.where(
            or_(
                DocumentChunk.section_id.is_(None),
                DocumentSection.heading.is_(None),
                normalized_heading.not_in(bibliography_labels),
            )
        )
    lexical_rows = session.execute(statement).all()

    lexical_by_id: dict[str, SemanticResult] = {}
    for (
        chunk,
        source_filename,
        cosine_distance,
        kind,
        weight,
        rights_status,
        _score,
    ) in lexical_rows:
        if definition_evidence_signal(chunk.chunk_text, intent.target_concept) == 0:
            continue
        lexical_by_id[chunk.chunk_id] = SemanticResult(
            document_id=chunk.document_id,
            source_filename=source_filename,
            chunk_id=chunk.chunk_id,
            pdf_page_number=chunk.pdf_page_number,
            chunk_text=chunk.chunk_text,
            similarity_score=1.0 - float(cosine_distance),
            content_type=ContentType(kind),
            retrieval_weight=float(weight),
            rights_status=rights_status,
        )
    lexical_ranks = {chunk_id: rank for rank, chunk_id in enumerate(lexical_by_id, start=1)}

    candidates = dict(dense_by_id)
    candidates.update(lexical_by_id)
    hits: list[DefinitionSearchHit] = []
    for chunk_id, result in candidates.items():
        dense_rank = dense_ranks.get(chunk_id)
        lexical_rank = lexical_ranks.get(chunk_id)
        rrf = sum(1 / (60 + rank) for rank in (dense_rank, lexical_rank) if rank is not None)
        hits.append(
            DefinitionSearchHit(
                result=result,
                dense_rank=dense_rank,
                lexical_rank=lexical_rank,
                reciprocal_rank_score=rrf,
                definition_signal=definition_evidence_signal(
                    result.chunk_text, intent.target_concept
                ),
            )
        )
    target_bearing_hits = [hit for hit in hits if hit.definition_signal > 0]
    if target_bearing_hits:
        hits = target_bearing_hits
    return sorted(
        hits,
        key=lambda hit: (
            hit.definition_signal,
            hit.reciprocal_rank_score,
            hit.result.weighted_rank_score,
            hit.result.similarity_score,
        ),
        reverse=True,
    )[:top_k]
