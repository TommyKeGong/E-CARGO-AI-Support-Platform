"""Local sentence-transformer embeddings and model-scoped semantic retrieval."""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from time import monotonic
from typing import Protocol

from sqlalchemy import case, func, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.ingestion.sections import ContentType, bibliography_sql_labels
from app.models import AcademicDocument, ChunkEmbedding, DocumentChunk, DocumentSection

LOCAL_MODEL_ID = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
LOCAL_MODEL_REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
LOCAL_EMBEDDING_DIMENSION = 384
COSINE_DISTANCE_METRIC = "cosine"


class TextEncoder(Protocol):
    def encode(self, sentences: Sequence[str], **kwargs: object) -> object: ...


@dataclass(frozen=True)
class EmbeddingRunResult:
    processed: int
    skipped: int
    failed: int
    duration_seconds: float


@dataclass(frozen=True)
class SemanticResult:
    document_id: str
    source_filename: str
    chunk_id: str
    pdf_page_number: int
    chunk_text: str
    similarity_score: float
    content_type: ContentType = ContentType.UNKNOWN
    retrieval_weight: float = 1.0
    rights_status: str = "unknown"

    @property
    def weighted_rank_score(self) -> float:
        """Ranking score only; similarity_score remains the raw cosine similarity."""
        return self.similarity_score * self.retrieval_weight


def validate_embedding(
    values: Sequence[float], dimension: int = LOCAL_EMBEDDING_DIMENSION
) -> list[float]:
    """Reject wrong-dimensional, NaN, and infinite vectors before persistence or search."""
    vector = [float(value) for value in values]
    if len(vector) != dimension:
        raise ValueError(f"expected embedding dimension {dimension}, received {len(vector)}")
    if not all(math.isfinite(value) for value in vector):
        raise ValueError("embedding contains NaN or infinity")
    return vector


@lru_cache(maxsize=1)
def get_local_encoder() -> TextEncoder:
    """Load the approved local model lazily from the sentence-transformers cache/source."""
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(LOCAL_MODEL_ID, revision=LOCAL_MODEL_REVISION)
    dimension = model.get_embedding_dimension()
    if dimension != LOCAL_EMBEDDING_DIMENSION:
        raise RuntimeError(
            f"{LOCAL_MODEL_ID} returned dimension {dimension}, expected {LOCAL_EMBEDDING_DIMENSION}"
        )
    return model


def _vectors(encoder: TextEncoder, texts: Sequence[str]) -> list[list[float]]:
    encoded = encoder.encode(list(texts), normalize_embeddings=True, show_progress_bar=False)
    return [validate_embedding(vector) for vector in encoded]


def generate_local_embeddings(
    session: Session,
    encoder: TextEncoder,
    *,
    batch_size: int = 32,
    model_id: str = LOCAL_MODEL_ID,
    model_revision: str = LOCAL_MODEL_REVISION,
    document_id: str | None = None,
) -> EmbeddingRunResult:
    """Generate missing model-scoped vectors in batches and retain failed chunks for retry."""
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    started_at, processed, skipped, failed = monotonic(), 0, 0, 0
    last_chunk_id: str | None = None
    while True:
        statement = select(DocumentChunk).order_by(DocumentChunk.chunk_id).limit(batch_size)
        if document_id is not None:
            statement = statement.where(DocumentChunk.document_id == document_id)
        if last_chunk_id is not None:
            statement = statement.where(DocumentChunk.chunk_id > last_chunk_id)
        batch = session.scalars(statement).all()
        if not batch:
            break
        last_chunk_id = batch[-1].chunk_id
        existing_ids = set(
            session.scalars(
                select(ChunkEmbedding.chunk_id).where(
                    ChunkEmbedding.model_id == model_id,
                    ChunkEmbedding.model_revision == model_revision,
                    ChunkEmbedding.chunk_id.in_([chunk.chunk_id for chunk in batch]),
                )
            ).all()
        )
        pending = [chunk for chunk in batch if chunk.chunk_id not in existing_ids]
        skipped += len(batch) - len(pending)
        if not pending:
            continue
        try:
            vectors = _vectors(encoder, [chunk.chunk_text for chunk in pending])
        except (TypeError, ValueError, RuntimeError):
            failed += len(pending)
            continue
        for chunk, vector in zip(pending, vectors, strict=True):
            try:
                with session.begin_nested():
                    session.add(
                        ChunkEmbedding(
                            chunk_id=chunk.chunk_id,
                            model_id=model_id,
                            model_revision=model_revision,
                            dimension=LOCAL_EMBEDDING_DIMENSION,
                            embedding=vector,
                        )
                    )
                    session.flush()
                processed += 1
            except SQLAlchemyError:
                failed += 1
    return EmbeddingRunResult(processed, skipped, failed, monotonic() - started_at)


def semantic_search(
    session: Session,
    query: str,
    encoder: TextEncoder,
    *,
    top_k: int = 5,
    document_id: str | None = None,
    document_ids: Sequence[str] | None = None,
    model_id: str = LOCAL_MODEL_ID,
    model_revision: str = LOCAL_MODEL_REVISION,
    include_bibliography: bool = False,
    document_rank_boosts: Mapping[str, float] | None = None,
) -> list[SemanticResult]:
    """Use pgvector cosine distance, then rerank a bounded pool by document priority."""
    if not query.strip():
        raise ValueError("query must not be empty")
    if not 1 <= top_k <= 20:
        raise ValueError("top_k must be between 1 and 20")
    if document_id is not None and document_ids is not None:
        raise ValueError("provide document_id or document_ids, not both")
    rank_boosts = dict(document_rank_boosts or {})
    if any(
        not document_key
        or not math.isfinite(float(multiplier))
        or not 1.0 <= float(multiplier) <= 2.0
        for document_key, multiplier in rank_boosts.items()
    ):
        raise ValueError("document rank boosts must be finite values between 1.0 and 2.0")
    query_vector = _vectors(encoder, [query])[0]
    distance = ChunkEmbedding.embedding.cosine_distance(query_vector).label("cosine_distance")
    bibliography_labels = bibliography_sql_labels()
    normalized_heading = func.lower(func.trim(DocumentSection.heading))
    content_type = case(
        (DocumentChunk.section_id.is_(None), ContentType.UNKNOWN.value),
        (DocumentSection.heading.is_(None), ContentType.UNKNOWN.value),
        (normalized_heading.in_(bibliography_labels), ContentType.BIBLIOGRAPHY.value),
        else_=ContentType.MAIN_CONTENT.value,
    ).label("content_type")
    candidate_multiplier = 8 if rank_boosts else 4
    candidate_limit = min(top_k * candidate_multiplier, 160 if rank_boosts else 80)
    statement = (
        select(
            DocumentChunk,
            AcademicDocument.source_filename,
            distance,
            content_type,
            AcademicDocument.retrieval_weight,
            AcademicDocument.rights_status,
        )
        .join(ChunkEmbedding, ChunkEmbedding.chunk_id == DocumentChunk.chunk_id)
        .join(AcademicDocument, AcademicDocument.document_id == DocumentChunk.document_id)
        .outerjoin(DocumentSection, DocumentSection.section_id == DocumentChunk.section_id)
        .where(ChunkEmbedding.model_id == model_id)
        .where(ChunkEmbedding.model_revision == model_revision)
        .order_by(distance)
        .limit(candidate_limit)
    )
    if document_id is not None:
        statement = statement.where(DocumentChunk.document_id == document_id)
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
    rows = session.execute(statement).all()
    results = [
        SemanticResult(
            document_id=chunk.document_id,
            source_filename=source_filename,
            chunk_id=chunk.chunk_id,
            pdf_page_number=chunk.pdf_page_number,
            chunk_text=chunk.chunk_text,
            similarity_score=1.0 - float(cosine_distance),
            content_type=ContentType(content_type),
            retrieval_weight=float(retrieval_weight),
            rights_status=rights_status,
        )
        for (
            chunk,
            source_filename,
            cosine_distance,
            content_type,
            retrieval_weight,
            rights_status,
        ) in rows
    ]
    return sorted(
        results,
        key=lambda result: (
            result.weighted_rank_score * rank_boosts.get(result.document_id, 1.0),
            result.similarity_score,
        ),
        reverse=True,
    )[:top_k]
