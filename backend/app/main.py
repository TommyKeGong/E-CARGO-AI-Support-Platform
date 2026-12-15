"""HTTP entry point for the E-CARGO Research Copilot."""

import os
import tempfile
from pathlib import Path
from time import monotonic
from typing import Annotated

from fastapi import (
    Depends,
    FastAPI,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import get_db_session
from app.diagnostics import backend_build_id, emit_diagnostic
from app.diagnostics import request_id as make_request_id
from app.embeddings.local import (
    COSINE_DISTANCE_METRIC,
    LOCAL_MODEL_ID,
    LOCAL_MODEL_REVISION,
    generate_local_embeddings,
    get_local_encoder,
    semantic_search,
)
from app.ingestion.pdf import PDFIngestionError
from app.ingestion.sections import is_bibliographic_query
from app.ingestion.service import ingest_pdf
from app.models import AcademicDocument, ChunkEmbedding, DocumentChunk, DocumentSection
from app.rag.agent import AgentLimits, BoundedResearchAgent, get_default_agent_provider
from app.rag.definition_retrieval import parse_definition_query
from app.rag.intent import IntentDecision, route_query
from app.rag.orchestrator import GroundedRAGOrchestrator
from app.rag.providers import ProviderError, get_default_provider
from app.research_tools import ResearchToolNotFoundError, ResearchTools
from app.schemas import (
    AgentAskRequest,
    AgentAskResponse,
    AgentTraceResponse,
    AnswerCitation,
    AskRequest,
    AskResponse,
    DebugRetrievalResult,
    DocumentChunkPageResponse,
    DocumentDeleteResponse,
    DocumentDetailResponse,
    DocumentListItem,
    DocumentListResponse,
    DocumentUploadResponse,
    EvidenceResponse,
    KeywordSearchResponse,
    KeywordSearchResult,
    PaperChunkPageResponse,
    PaperChunkResponse,
    PaperDetailResponse,
    PaperListItem,
    PaperListResponse,
    ProviderUsageResponse,
    ResearchPageContext,
    RetrievalResponse,
    SemanticSearchResponse,
    SemanticSearchResult,
)

UPLOAD_CHUNK_BYTES = 64 * 1024
DEFAULT_UPLOAD_MAX_BYTES = 25 * 1024 * 1024

app = FastAPI(
    title="E-CARGO Research Copilot",
    version="0.1.0",
    description="Local-first, evidence-grounded academic RAG backend.",
)


def _frontend_origins() -> list[str]:
    """Return explicit local development origins; never reflect arbitrary origins."""
    configured = os.getenv("FRONTEND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    return [origin.strip() for origin in configured.split(",") if origin.strip()]


app.add_middleware(
    CORSMiddleware,
    allow_origins=_frontend_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
    expose_headers=["X-Request-ID", "X-Error-Category"],
)


@app.middleware("http")
async def request_correlation(request: Request, call_next):
    """Attach a bounded, non-secret request ID to every API response."""
    identifier = make_request_id(request.headers.get("X-Request-ID"))
    request.state.request_id = identifier
    response = await call_next(request)
    response.headers["X-Request-ID"] = identifier
    return response


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Return a liveness signal without contacting the database or AWS."""
    return {"status": "healthy"}


@app.post(
    "/api/v1/documents",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["documents"],
)
async def upload_document(
    file: Annotated[UploadFile, File(description="Authorised PDF document")],
    db: Annotated[Session, Depends(get_db_session)],
    response: Response,
) -> DocumentUploadResponse:
    """Validate, ingest, and embed one PDF in a single database transaction."""
    temporary_path: Path | None = None
    try:
        temporary_path, filename = await _stage_pdf_upload(file)
        with db.begin():
            ingestion = ingest_pdf(db, temporary_path, source_filename=filename)
            if ingestion.status == "imported":
                embedding_run = generate_local_embeddings(
                    db, get_local_encoder(), document_id=ingestion.document_id
                )
                if embedding_run.failed or embedding_run.processed != ingestion.chunk_count:
                    raise RuntimeError("Document embedding generation did not complete.")
        document = db.get(AcademicDocument, ingestion.document_id)
        if document is None:
            raise RuntimeError("Document was not available after ingestion.")
        upload_response = DocumentUploadResponse(
            **_document_detail(db, document).model_dump(), ingestion_status=ingestion.status
        )
        if ingestion.status == "duplicate_skipped":
            response.status_code = status.HTTP_200_OK
        return upload_response
    except HTTPException:
        raise
    except (PDFIngestionError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="PDF ingestion failed validation.",
        ) from error
    except SQLAlchemyError as error:
        raise _database_unavailable() from error
    except RuntimeError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Document ingestion could not complete.",
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


@app.get("/api/v1/documents", response_model=DocumentListResponse, tags=["documents"])
def list_documents(
    db: Annotated[Session, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DocumentListResponse:
    """Return a paginated local index without exposing source-file paths."""
    try:
        chunk_count = func.count(DocumentChunk.chunk_id).label("chunk_count")
        rows = db.execute(
            select(AcademicDocument, chunk_count)
            .outerjoin(DocumentChunk, DocumentChunk.document_id == AcademicDocument.document_id)
            .group_by(AcademicDocument.document_id)
            .order_by(AcademicDocument.created_at, AcademicDocument.document_id)
            .offset(offset)
            .limit(limit)
        ).all()
        total = db.scalar(select(func.count()).select_from(AcademicDocument)) or 0
    except SQLAlchemyError as error:
        raise _database_unavailable() from error
    return DocumentListResponse(
        items=[
            DocumentListItem(
                document_id=document.document_id,
                source_filename=document.source_filename,
                title=document.title,
                authors=document.authors,
                page_count=document.page_count,
                chunk_count=count,
                created_at=document.created_at,
            )
            for document, count in rows
        ],
        limit=limit,
        offset=offset,
        total=total,
    )


@app.get(
    "/api/v1/documents/{document_id}",
    response_model=DocumentDetailResponse,
    tags=["documents"],
)
def get_document(
    document_id: str, db: Annotated[Session, Depends(get_db_session)]
) -> DocumentDetailResponse:
    """Return document metadata and local embedding-index status."""
    try:
        document = db.get(AcademicDocument, document_id)
        if document is None:
            raise _document_not_found(document_id)
        return _document_detail(db, document)
    except SQLAlchemyError as error:
        raise _database_unavailable() from error


@app.get(
    "/api/v1/documents/{document_id}/chunks",
    response_model=DocumentChunkPageResponse,
    tags=["documents"],
)
def list_document_chunks(
    document_id: str,
    db: Annotated[Session, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    pdf_page_number: Annotated[int | None, Query(ge=1)] = None,
) -> DocumentChunkPageResponse:
    """Inspect one document's chunks, optionally restricted to a physical PDF page."""
    try:
        if db.get(AcademicDocument, document_id) is None:
            raise _document_not_found(document_id)
        statement = select(DocumentChunk).where(DocumentChunk.document_id == document_id)
        if pdf_page_number is not None:
            statement = statement.where(DocumentChunk.pdf_page_number == pdf_page_number)
        total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
        chunks = db.scalars(
            statement.order_by(DocumentChunk.chunk_index).offset(offset).limit(limit)
        ).all()
    except SQLAlchemyError as error:
        raise _database_unavailable() from error
    return DocumentChunkPageResponse(
        document_id=document_id,
        items=[
            PaperChunkResponse(
                chunk_id=chunk.chunk_id,
                chunk_index=chunk.chunk_index,
                pdf_page_number=chunk.pdf_page_number,
                chunk_text=chunk.chunk_text,
                content_type=chunk.content_type.value,
            )
            for chunk in chunks
        ],
        limit=limit,
        offset=offset,
        total=total,
    )


@app.get(
    "/api/v1/documents/{document_id}/pages/{pdf_page_number}/context",
    response_model=ResearchPageContext,
    tags=["documents"],
)
def get_document_page_context(
    document_id: str,
    pdf_page_number: int,
    db: Annotated[Session, Depends(get_db_session)],
) -> ResearchPageContext:
    """Return indexed text for one physical PDF page, never reconstructed source content."""
    try:
        return ResearchTools(db, get_local_encoder()).get_page_context(document_id, pdf_page_number)
    except ResearchToolNotFoundError as error:
        raise _document_not_found(document_id) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except (RuntimeError, SQLAlchemyError) as error:
        raise _database_unavailable() from error


@app.delete(
    "/api/v1/documents/{document_id}",
    response_model=DocumentDeleteResponse,
    tags=["documents"],
)
def delete_document(
    document_id: str, db: Annotated[Session, Depends(get_db_session)]
) -> DocumentDeleteResponse:
    """Delete exactly one document and dependent chunks/embeddings transactionally."""
    try:
        with db.begin():
            document = db.get(AcademicDocument, document_id)
            if document is None:
                raise _document_not_found(document_id)
            chunk_ids = select(DocumentChunk.chunk_id).where(
                DocumentChunk.document_id == document_id
            )
            db.execute(delete(ChunkEmbedding).where(ChunkEmbedding.chunk_id.in_(chunk_ids)))
            db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
            db.execute(delete(DocumentSection).where(DocumentSection.document_id == document_id))
            db.delete(document)
        return DocumentDeleteResponse(document_id=document_id, status="deleted")
    except SQLAlchemyError as error:
        raise _database_unavailable() from error


def _database_unavailable() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="The local document database is unavailable.",
        headers={"X-Error-Category": "DATABASE_UNAVAILABLE"},
    )


def _provider_unavailable(error: ProviderError) -> HTTPException:
    category = getattr(error, "error_category", "PROVIDER_UNAVAILABLE")
    allowed = {
        "PROVIDER_UNAVAILABLE",
        "PROVIDER_AUTHENTICATION_ERROR",
        "PROVIDER_RATE_LIMITED",
        "PROVIDER_TIMEOUT",
        "CONTEXT_LIMIT_EXCEEDED",
        "UNSUPPORTED_CAPABILITY",
        "INVALID_PROVIDER_REQUEST",
        "SAFETY_REFUSAL",
        "EXTERNAL_DATA_BLOCKED",
        "UNKNOWN_PROVIDER_ERROR",
        "OUTPUT_TRUNCATED",
        "PROVIDER_OUTPUT_ERROR",
    }
    if category not in allowed:
        category = "PROVIDER_UNAVAILABLE"
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="The configured model provider could not be initialized.",
        headers={"X-Error-Category": category},
    )


def _retrieval_unavailable() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="The local retrieval service is unavailable.",
        headers={"X-Error-Category": "RETRIEVAL_ERROR"},
    )


def _log_agent_request(
    *,
    request_id: str,
    question: str,
    intent: str,
    provider: object,
    result: object,
    request_total_ms: int,
) -> None:
    """Record only allowlisted orchestration metadata, never user/evidence text."""
    trace = getattr(result, "trace", [])
    tool_events = [item for item in trace if item.event == "tool_call"]
    failed_tool_events = [item for item in trace if item.event == "invalid_action"]
    citations = getattr(result, "citations", [])
    error_category = getattr(result, "error_category", None)
    citation_status = (
        "valid"
        if citations and not getattr(result, "invalid_citation_count", 0)
        else "rejected"
        if error_category == "CITATION_VALIDATION_ERROR"
        else "not_applicable"
    )
    emit_diagnostic(
        "research_agent_request",
        request_id=request_id,
        application_mode="research_agent",
        backend_build_id=backend_build_id(),
        query_category=intent,
        retrieval_strategy=(
            "definition_prefetch" if parse_definition_query(question) is not None else "tool_driven"
        ),
        retrieved_evidence_count=len(getattr(result, "evidence", [])),
        tool_call_count=getattr(result, "tool_call_count", 0),
        tool_names=[item.tool_name for item in tool_events if item.tool_name],
        tool_success_count=len(tool_events),
        tool_failure_count=len(failed_tool_events),
        provider=getattr(provider, "provider_name", "unknown"),
        model_id=getattr(provider, "model_id", None),
        execution_location=getattr(provider, "execution_location", "unknown"),
        provider_call_count=len(getattr(provider, "completion_reasons", [])),
        provider_latency_ms=getattr(provider, "latency_ms", 0),
        usage=(
            getattr(provider, "usage", None).source
            if getattr(provider, "usage", None) is not None
            else "unavailable"
        ),
        provider_status=getattr(result, "status", "unknown"),
        provider_completion_reasons=getattr(provider, "completion_reasons", []),
        citation_validation_status=citation_status,
        valid_citation_count=len(citations),
        invalid_citation_count=getattr(result, "invalid_citation_count", 0),
        stage_timings_ms=getattr(result, "stage_timings_ms", {}),
        request_total_ms=request_total_ms,
        final_result_status=getattr(result, "status", "unknown"),
        error_category=error_category,
    )


def _paper_not_found(document_id: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Paper '{document_id}' was not found.",
    )


def _document_not_found(document_id: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Document '{document_id}' was not found.",
    )


def _upload_size_limit() -> int:
    try:
        limit = int(os.getenv("DOCUMENT_UPLOAD_MAX_BYTES", str(DEFAULT_UPLOAD_MAX_BYTES)))
    except ValueError as error:
        raise RuntimeError("DOCUMENT_UPLOAD_MAX_BYTES must be an integer.") from error
    if limit < 1:
        raise RuntimeError("DOCUMENT_UPLOAD_MAX_BYTES must be positive.")
    return limit


def _safe_upload_filename(filename: str | None) -> str:
    if not filename or "/" in filename or "\\" in filename:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Upload filename must be a plain PDF filename.",
        )
    if len(filename) > 255 or Path(filename).suffix.casefold() != ".pdf":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PDF uploads are accepted.",
        )
    return filename


async def _stage_pdf_upload(upload: UploadFile) -> tuple[Path, str]:
    """Copy a bounded upload to an OS temporary file without retaining user-controlled paths."""
    filename = _safe_upload_filename(upload.filename)
    if upload.content_type != "application/pdf":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Upload content type must be application/pdf.",
        )
    limit, total = _upload_size_limit(), 0
    temporary = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    path = Path(temporary.name)
    try:
        while chunk := await upload.read(UPLOAD_CHUNK_BYTES):
            total += len(chunk)
            if total > limit:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail="PDF upload exceeds the configured size limit.",
                )
            temporary.write(chunk)
        temporary.close()
        with path.open("rb") as staged_file:
            header = staged_file.read(5)
        if total == 0 or not header.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Uploaded file is not a valid non-empty PDF.",
            )
        return path, filename
    except Exception:
        temporary.close()
        path.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()


def _document_detail(db: Session, document: AcademicDocument) -> DocumentDetailResponse:
    chunk_count = (
        db.scalar(
            select(func.count())
            .select_from(DocumentChunk)
            .where(DocumentChunk.document_id == document.document_id)
        )
        or 0
    )
    embedding_count = (
        db.scalar(
            select(func.count())
            .select_from(ChunkEmbedding)
            .join(DocumentChunk, DocumentChunk.chunk_id == ChunkEmbedding.chunk_id)
            .where(DocumentChunk.document_id == document.document_id)
            .where(ChunkEmbedding.model_id == LOCAL_MODEL_ID)
            .where(ChunkEmbedding.model_revision == LOCAL_MODEL_REVISION)
        )
        or 0
    )
    return DocumentDetailResponse(
        document_id=document.document_id,
        source_filename=document.source_filename,
        title=document.title,
        authors=document.authors,
        page_count=document.page_count,
        chunk_count=chunk_count,
        created_at=document.created_at,
        publication_year=document.publication_year,
        publication_venue=document.publication_venue,
        doi=document.doi,
        rights_status=document.rights_status,
        indexing_status="indexed" if embedding_count == chunk_count else "indexing_incomplete",
        embedding_count=embedding_count,
    )


def _excerpt(chunk_text: str, query: str, maximum_length: int = 400) -> str:
    """Return a bounded local excerpt centred on the case-insensitive match."""
    match_index = chunk_text.casefold().find(query.casefold())
    if match_index < 0:
        return chunk_text[:maximum_length]
    start = max(0, match_index - 120)
    end = min(len(chunk_text), start + maximum_length)
    prefix = "…" if start else ""
    suffix = "…" if end < len(chunk_text) else ""
    return f"{prefix}{chunk_text[start:end]}{suffix}"


def run_grounded_rag(
    db: Session,
    question: str,
    top_k: int,
    debug_retrieval: bool = False,
    *,
    retrieval_question: str | None = None,
    request_id: str | None = None,
) -> AskResponse:
    """Run the offline mock-backed grounded RAG path; no remote provider is contacted."""
    result = GroundedRAGOrchestrator(provider=get_default_provider()).answer(
        db,
        question,
        get_local_encoder(),
        top_k=top_k,
        debug_retrieval=debug_retrieval,
        retrieval_question=retrieval_question,
        request_id=request_id,
    )
    return AskResponse(
        question=question,
        answer=result.answer,
        status=result.status,
        provider=result.provider,
        citations=[
            AnswerCitation(
                document_id=citation.document_id,
                chunk_id=citation.chunk_id,
                source_filename=citation.source_filename,
                pdf_page_number=citation.pdf_page_number,
            )
            for citation in result.citations
        ],
        evidence=[
            EvidenceResponse(
                document_id=evidence.document_id,
                chunk_id=evidence.chunk_id,
                source_filename=evidence.source_filename,
                pdf_page_number=evidence.pdf_page_number,
                text=evidence.original_chunk_text,
                similarity_score=evidence.similarity_score,
                selected=True,
                content_type=evidence.content_type.value,
            )
            for evidence in result.selected_evidence
        ],
        debug_retrieval=(
            [
                DebugRetrievalResult(
                    document_id=decision.result.document_id,
                    chunk_id=decision.result.chunk_id,
                    source_filename=decision.result.source_filename,
                    pdf_page_number=decision.result.pdf_page_number,
                    text=decision.result.chunk_text,
                    similarity_score=decision.result.similarity_score,
                    selected=decision.selected,
                    rank=rank,
                    selection_reason=decision.selection_reason,
                    content_type=decision.result.content_type.value,
                )
                for rank, decision in enumerate(result.debug_retrieval, start=1)
            ]
            if debug_retrieval
            else None
        ),
        retrieval=RetrievalResponse(
            search_type="semantic",
            model_id=result.retrieval.model_id,
            model_revision=result.retrieval.model_revision,
            distance_metric="cosine",
            retrieved_count=result.retrieval.retrieved_count,
            selected_count=result.retrieval.selected_count,
        ),
        invalid_citation_count=result.invalid_citation_count,
        error_category=result.error_category,
        model_id=result.model_id,
        execution_location=result.execution_location,
        usage=ProviderUsageResponse(
            input_tokens=result.usage.input_tokens,
            output_tokens=result.usage.output_tokens,
            cached_input_tokens=result.usage.cached_input_tokens,
            source=result.usage.source,
        ),
        provider_latency_ms=result.model_latency_ms,
        provider_request_id=result.provider_request_id,
        request_id=request_id,
    )


def _intent_response_text(question: str, decision: IntentDecision) -> tuple[str, str]:
    """Answer only explicitly non-research intents without entering the RAG pipeline."""
    if decision.allow_generation:
        provider = get_default_provider()
        generate_conversation = getattr(provider, "generate_conversation", None)
        if callable(generate_conversation):
            try:
                return generate_conversation(question), "ollama"
            except ProviderError:
                # Keep the fast path available when the optional local generator is down.
                pass
    return decision.response_text or "I can help with E-CARGO literature-grounded research.", (
        "intent-router"
    )


def _no_retrieval_metadata() -> RetrievalResponse:
    """Keep the legacy response shape while making skipped retrieval explicit with zero counts."""
    return RetrievalResponse(
        search_type="semantic",
        model_id=LOCAL_MODEL_ID,
        model_revision=LOCAL_MODEL_REVISION,
        distance_metric="cosine",
        retrieved_count=0,
        selected_count=0,
    )


def _ask_intent_response(question: str, decision: IntentDecision) -> AskResponse:
    answer, provider = _intent_response_text(question, decision)
    return AskResponse(
        question=question,
        answer=answer,
        status="answered",
        provider=provider,
        citations=[],
        evidence=[],
        debug_retrieval=None,
        retrieval=_no_retrieval_metadata(),
        intent=decision.intent,
        response_mode=decision.response_mode,
    )


@app.get("/api/v1/papers", response_model=PaperListResponse, tags=["papers"])
def list_papers(db: Annotated[Session, Depends(get_db_session)]) -> PaperListResponse:
    """List persisted local papers without returning source-file contents."""
    try:
        chunk_count = func.count(DocumentChunk.chunk_id).label("chunk_count")
        rows = db.execute(
            select(AcademicDocument, chunk_count)
            .outerjoin(DocumentChunk, DocumentChunk.document_id == AcademicDocument.document_id)
            .group_by(AcademicDocument.document_id)
            .order_by(AcademicDocument.source_filename)
        ).all()
    except SQLAlchemyError as error:
        raise _database_unavailable() from error

    items = [
        PaperListItem(
            document_id=document.document_id,
            source_filename=document.source_filename,
            title=document.title,
            authors=document.authors,
            publication_year=document.publication_year,
            page_count=document.page_count,
            chunk_count=count,
        )
        for document, count in rows
    ]
    return PaperListResponse(items=items, total=len(items))


@app.get("/api/v1/papers/search", response_model=KeywordSearchResponse, tags=["papers"])
def search_papers_keyword(
    q: Annotated[str, Query(min_length=1, max_length=200, description="Keyword or phrase")],
    db: Annotated[Session, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> KeywordSearchResponse:
    """Perform bounded PostgreSQL ILIKE keyword search, not semantic retrieval."""
    try:
        rows = db.execute(
            select(DocumentChunk, AcademicDocument.source_filename)
            .join(AcademicDocument, AcademicDocument.document_id == DocumentChunk.document_id)
            .where(DocumentChunk.chunk_text.ilike(f"%{q}%"))
            .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
            .limit(limit)
        ).all()
    except SQLAlchemyError as error:
        raise _database_unavailable() from error

    items = [
        KeywordSearchResult(
            document_id=chunk.document_id,
            source_filename=source_filename,
            pdf_page_number=chunk.pdf_page_number,
            chunk_id=chunk.chunk_id,
            excerpt=_excerpt(chunk.chunk_text, q),
        )
        for chunk, source_filename in rows
    ]
    return KeywordSearchResponse(query=q, items=items, total=len(items))


@app.get(
    "/api/v1/papers/semantic-search",
    response_model=SemanticSearchResponse,
    tags=["papers"],
)
def search_papers_semantic(
    q: Annotated[str, Query(min_length=1, max_length=500, description="Natural-language query")],
    db: Annotated[Session, Depends(get_db_session)],
    top_k: Annotated[int, Query(ge=1, le=20)] = 5,
    document_id: str | None = None,
) -> SemanticSearchResponse:
    """Search local 384-d embeddings with pgvector cosine distance, not answer probability."""
    try:
        if document_id is not None and db.get(AcademicDocument, document_id) is None:
            raise _paper_not_found(document_id)
        results = semantic_search(
            db,
            q,
            get_local_encoder(),
            top_k=top_k,
            document_id=document_id,
            include_bibliography=is_bibliographic_query(q),
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except (RuntimeError, SQLAlchemyError) as error:
        raise _database_unavailable() from error
    return SemanticSearchResponse(
        model_id=LOCAL_MODEL_ID,
        model_revision=LOCAL_MODEL_REVISION,
        distance_metric=COSINE_DISTANCE_METRIC,
        query=q,
        results=[
            SemanticSearchResult(
                document_id=result.document_id,
                source_filename=result.source_filename,
                chunk_id=result.chunk_id,
                pdf_page_number=result.pdf_page_number,
                similarity_score=result.similarity_score,
                excerpt=_excerpt(result.chunk_text, q),
                content_type=result.content_type.value,
            )
            for result in results
        ],
    )


@app.post("/api/v1/ask", response_model=AskResponse, tags=["rag"])
def ask_question(
    request: AskRequest,
    db: Annotated[Session, Depends(get_db_session)],
    http_request: Request,
) -> AskResponse:
    """Route deterministic conversation before preserving the existing grounded RAG path."""
    decision = route_query(request.question, request.history)
    if decision.response_mode != "research":
        return _ask_intent_response(request.question, decision).model_copy(
            update={"request_id": http_request.state.request_id}
        )
    try:
        if decision.intent == "follow_up":
            response = run_grounded_rag(
                db,
                request.question,
                request.top_k,
                request.debug_retrieval,
                retrieval_question=decision.retrieval_question,
            )
        else:
            response = run_grounded_rag(
                db,
                request.question,
                request.top_k,
                request.debug_retrieval,
            )
    except ProviderError as error:
        raise _provider_unavailable(error) from error
    except SQLAlchemyError as error:
        raise _database_unavailable() from error
    except RuntimeError as error:
        raise _retrieval_unavailable() from error
    response = response.model_copy(
        update={
            "intent": decision.intent,
            "response_mode": decision.response_mode,
            "request_id": http_request.state.request_id,
        }
    )
    emit_diagnostic(
        "research_qa_request",
        request_id=response.request_id,
        application_mode="literature",
        backend_build_id=backend_build_id(),
        provider=response.provider,
        model_id=response.model_id,
        execution_location=response.execution_location,
        retrieval_strategy="dense_pgvector",
        retrieved_evidence_count=response.retrieval.retrieved_count,
        selected_evidence_count=response.retrieval.selected_count,
        usage=response.usage.model_dump(mode="json"),
        provider_latency_ms=response.provider_latency_ms,
        final_result_status=response.status,
        error_category=response.error_category,
    )
    return response


@app.post("/api/v1/agent/ask", response_model=AgentAskResponse, tags=["agent"])
def ask_research_agent(
    request: AgentAskRequest,
    db: Annotated[Session, Depends(get_db_session)],
    http_request: Request,
) -> AgentAskResponse:
    """Share intent routing while keeping research inside the fixed-tool agent."""
    request_started = monotonic()
    correlation_id = http_request.state.request_id
    decision = route_query(request.question, request.history)
    if decision.response_mode != "research":
        answer, provider = _intent_response_text(request.question, decision)
        response = AgentAskResponse(
            question=request.question,
            answer=answer,
            status="answered",
            provider=provider,
            citations=[],
            evidence=[],
            tool_call_count=0,
            execution_time_ms=0,
            invalid_citation_count=0,
            debug_trace=[] if request.debug_trace else None,
            intent=decision.intent,
            response_mode=decision.response_mode,
            request_id=correlation_id,
        )
        elapsed_ms = round((monotonic() - request_started) * 1000)
        emit_diagnostic(
            "research_agent_request",
            request_id=correlation_id,
            application_mode="research_agent",
            backend_build_id=backend_build_id(),
            query_category=decision.intent,
            retrieval_strategy="none",
            retrieved_evidence_count=0,
            tool_call_count=0,
            tool_names=[],
            tool_success_count=0,
            tool_failure_count=0,
            provider=provider,
            provider_status="not_called",
            provider_completion_reasons=[],
            citation_validation_status="not_applicable",
            valid_citation_count=0,
            invalid_citation_count=0,
            stage_timings_ms={"request_total_ms": elapsed_ms},
            request_total_ms=elapsed_ms,
            final_result_status="answered",
            error_category=None,
        )
        return response
    try:
        limits = AgentLimits.from_environment(request.max_tool_calls)
        agent_provider = get_default_agent_provider()
        result = BoundedResearchAgent(provider=agent_provider).answer(
            db,
            request.question,
            get_local_encoder(),
            limits,
            retrieval_context=(
                decision.retrieval_question
                if decision.intent == "follow_up"
                and decision.retrieval_question != request.question
                else None
            ),
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    except ProviderError as error:
        category = getattr(error, "error_category", "PROVIDER_UNAVAILABLE")
        emit_diagnostic(
            "research_agent_request",
            request_id=correlation_id,
            application_mode="research_agent",
            backend_build_id=backend_build_id(),
            query_category=decision.intent,
            retrieval_strategy="provider_initialization",
            provider_status="provider_error",
            provider_completion_reasons=[],
            request_total_ms=round((monotonic() - request_started) * 1000),
            final_result_status="provider_error",
            error_category=category,
            error_type=type(error).__name__,
        )
        raise _provider_unavailable(error) from error
    except SQLAlchemyError as error:
        raise _database_unavailable() from error
    except RuntimeError as error:
        emit_diagnostic(
            "research_agent_request",
            request_id=correlation_id,
            application_mode="research_agent",
            backend_build_id=backend_build_id(),
            query_category=decision.intent,
            retrieval_strategy="initialization_or_retrieval",
            provider_status="not_completed",
            request_total_ms=round((monotonic() - request_started) * 1000),
            final_result_status="provider_error",
            error_category="RETRIEVAL_ERROR",
            error_type=type(error).__name__,
        )
        raise _retrieval_unavailable() from error
    response = AgentAskResponse(
        question=request.question,
        answer=result.answer,
        status=result.status,
        provider=result.provider,
        citations=[
            AnswerCitation(
                document_id=citation.document_id,
                chunk_id=citation.chunk_id,
                source_filename=citation.source_filename,
                pdf_page_number=citation.pdf_page_number,
            )
            for citation in result.citations
        ],
        evidence=[
            EvidenceResponse(
                document_id=item.document_id,
                chunk_id=item.chunk_id,
                source_filename=item.source_filename,
                pdf_page_number=item.pdf_page_number,
                text=item.chunk_text,
                similarity_score=item.similarity_score,
                content_type=item.content_type.value,
            )
            for item in result.evidence
        ],
        tool_call_count=result.tool_call_count,
        execution_time_ms=result.execution_time_ms,
        invalid_citation_count=result.invalid_citation_count,
        error_category=result.error_category,
        stage_timings_ms=result.stage_timings_ms,
        provider_completion_reasons=getattr(agent_provider, "completion_reasons", []),
        request_id=correlation_id,
        debug_trace=(
            [
                AgentTraceResponse(
                    step=item.step,
                    event=item.event,
                    tool_name=item.tool_name,
                    result_item_count=item.result_item_count,
                    message=item.message,
                )
                for item in result.trace
            ]
            if request.debug_trace
            else None
        ),
        intent=decision.intent,
        response_mode=decision.response_mode,
        model_id=getattr(agent_provider, "model_id", None),
        execution_location=getattr(agent_provider, "execution_location", "unknown"),
        usage=ProviderUsageResponse(
            input_tokens=getattr(getattr(agent_provider, "usage", None), "input_tokens", None),
            output_tokens=getattr(getattr(agent_provider, "usage", None), "output_tokens", None),
            cached_input_tokens=getattr(
                getattr(agent_provider, "usage", None), "cached_input_tokens", None
            ),
            source=getattr(getattr(agent_provider, "usage", None), "source", "unavailable"),
        ),
        provider_latency_ms=getattr(agent_provider, "latency_ms", 0),
        provider_call_count=len(getattr(agent_provider, "completion_reasons", [])),
    )
    _log_agent_request(
        request_id=correlation_id,
        question=request.question,
        intent=decision.intent,
        provider=agent_provider,
        result=result,
        request_total_ms=round((monotonic() - request_started) * 1000),
    )
    return response


@app.get(
    "/api/v1/papers/{document_id}/chunks",
    response_model=PaperChunkPageResponse,
    tags=["papers"],
)
def list_paper_chunks(
    document_id: str,
    db: Annotated[Session, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaperChunkPageResponse:
    """Return a page of chunks for one imported paper in stable chunk order."""
    try:
        document = db.get(AcademicDocument, document_id)
        if document is None:
            raise _paper_not_found(document_id)
        total = db.scalar(
            select(func.count())
            .select_from(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
        )
        chunks = db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
            .offset(offset)
            .limit(limit)
        ).all()
    except SQLAlchemyError as error:
        raise _database_unavailable() from error

    return PaperChunkPageResponse(
        document_id=document_id,
        items=[
            PaperChunkResponse(
                chunk_id=chunk.chunk_id,
                chunk_index=chunk.chunk_index,
                pdf_page_number=chunk.pdf_page_number,
                chunk_text=chunk.chunk_text,
            )
            for chunk in chunks
        ],
        limit=limit,
        offset=offset,
        total=total or 0,
    )


@app.get("/api/v1/papers/{document_id}", response_model=PaperDetailResponse, tags=["papers"])
def get_paper(
    document_id: str, db: Annotated[Session, Depends(get_db_session)]
) -> PaperDetailResponse:
    """Return persisted metadata for one imported paper."""
    try:
        document = db.get(AcademicDocument, document_id)
        if document is None:
            raise _paper_not_found(document_id)
        chunk_count = db.scalar(
            select(func.count())
            .select_from(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
        )
    except SQLAlchemyError as error:
        raise _database_unavailable() from error

    return PaperDetailResponse(
        document_id=document.document_id,
        source_filename=document.source_filename,
        title=document.title,
        authors=document.authors,
        publication_year=document.publication_year,
        page_count=document.page_count,
        chunk_count=chunk_count or 0,
        publication_venue=document.publication_venue,
        doi=document.doi,
        rights_status=document.rights_status,
    )
