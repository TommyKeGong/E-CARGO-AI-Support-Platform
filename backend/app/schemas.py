"""Pydantic request/response contracts for local inspection and grounded RAG endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.diagnostics import ErrorCategory

ContentTypeLiteral = Literal["MAIN_CONTENT", "BIBLIOGRAPHY", "UNKNOWN"]


class PaperListItem(BaseModel):
    document_id: str
    source_filename: str
    title: str | None
    authors: list[str] | None
    publication_year: int | None
    page_count: int
    chunk_count: int


class PaperListResponse(BaseModel):
    """A bounded list of imported papers and their persisted counts."""

    items: list[PaperListItem]
    total: int


class PaperDetailResponse(PaperListItem):
    publication_venue: str | None
    doi: str | None
    rights_status: str


class PaperChunkResponse(BaseModel):
    chunk_id: str
    chunk_index: int
    pdf_page_number: int
    chunk_text: str
    content_type: ContentTypeLiteral = "UNKNOWN"


class PaperChunkPageResponse(BaseModel):
    document_id: str
    items: list[PaperChunkResponse]
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    total: int


class DocumentListItem(BaseModel):
    document_id: str
    source_filename: str
    title: str | None
    authors: list[str] | None
    page_count: int
    chunk_count: int
    created_at: datetime | None


class DocumentListResponse(BaseModel):
    items: list[DocumentListItem]
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    total: int


class DocumentDetailResponse(DocumentListItem):
    publication_year: int | None
    publication_venue: str | None
    doi: str | None
    rights_status: str
    indexing_status: Literal["indexed", "indexing_incomplete"]
    embedding_count: int = Field(ge=0)


class DocumentUploadResponse(DocumentDetailResponse):
    ingestion_status: Literal["imported", "duplicate_skipped"]


class DocumentDeleteResponse(BaseModel):
    document_id: str
    status: Literal["deleted"]


class DocumentChunkPageResponse(BaseModel):
    document_id: str
    items: list[PaperChunkResponse]
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    total: int


class ResearchChunkReference(BaseModel):
    """Persisted source text and identifiers usable in a citation-compatible workflow."""

    document_id: str
    source_filename: str
    chunk_id: str
    chunk_index: int = Field(ge=0)
    pdf_page_number: int = Field(ge=1)
    chunk_text: str
    content_type: ContentTypeLiteral = "UNKNOWN"
    rights_status: str = "unknown"


class ResearchChunkPage(BaseModel):
    document_id: str
    items: list[ResearchChunkReference]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total: int = Field(ge=0)


class ResearchDocument(BaseModel):
    document_id: str
    source_filename: str
    title: str | None
    authors: list[str] | None
    publication_year: int | None
    publication_venue: str | None
    doi: str | None
    rights_status: str
    page_count: int = Field(ge=1)
    chunk_count: int = Field(ge=0)
    embedding_count: int = Field(ge=0)
    indexing_status: Literal["indexed", "indexing_incomplete"]
    created_at: datetime | None


class ResearchDocumentPage(BaseModel):
    items: list[ResearchDocument]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total: int = Field(ge=0)


class ResearchSearchResult(BaseModel):
    document_id: str
    source_filename: str
    chunk_id: str
    pdf_page_number: int = Field(ge=1)
    chunk_text: str
    similarity_score: float
    content_type: ContentTypeLiteral = "UNKNOWN"
    rights_status: str = "unknown"


class ResearchSearchResponse(BaseModel):
    query: str
    model_id: str
    model_revision: str
    distance_metric: Literal["cosine"]
    results: list[ResearchSearchResult]


class ResearchPageContext(BaseModel):
    document_id: str
    pdf_page_number: int = Field(ge=1)
    chunks: list[ResearchChunkReference]
    available_indexed_text: str
    indexed_text_available: bool
    is_complete_original_pdf_page: Literal[False] = False
    context_note: str


class KeywordSearchResult(BaseModel):
    document_id: str
    source_filename: str
    pdf_page_number: int
    chunk_id: str
    excerpt: str


class KeywordSearchResponse(BaseModel):
    """Result of PostgreSQL ILIKE matching; this is not semantic retrieval."""

    search_type: str = "keyword"
    query: str
    items: list[KeywordSearchResult]
    total: int


class SemanticSearchResult(BaseModel):
    document_id: str
    source_filename: str
    chunk_id: str
    pdf_page_number: int
    similarity_score: float
    excerpt: str
    content_type: ContentTypeLiteral = "UNKNOWN"


class SemanticSearchResponse(BaseModel):
    """Cosine-distance pgvector results for one local model family, not answer confidence."""

    search_type: str = "semantic"
    model_id: str
    model_revision: str
    distance_metric: str = "cosine"
    query: str
    results: list[SemanticSearchResult]


class ConversationMessage(BaseModel):
    """Small, user-provided conversation turn used only to resolve follow-up references."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1600)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=5, ge=1, le=20)
    debug_retrieval: bool = False
    history: list[ConversationMessage] = Field(default_factory=list, max_length=12)


class AnswerCitation(BaseModel):
    document_id: str
    chunk_id: str
    source_filename: str
    pdf_page_number: int


class EvidenceResponse(BaseModel):
    """Full persisted source chunk selected for local evidence review."""

    document_id: str
    chunk_id: str
    source_filename: str
    pdf_page_number: int
    text: str
    similarity_score: float | None
    selected: bool = True
    content_type: ContentTypeLiteral = "UNKNOWN"


class DebugRetrievalResult(EvidenceResponse):
    """One ranked retrieval candidate and its evidence-selection result."""

    rank: int = Field(ge=1)
    selection_reason: str


class RetrievalResponse(BaseModel):
    search_type: Literal["semantic"]
    model_id: str
    model_revision: str
    distance_metric: Literal["cosine"]
    retrieved_count: int
    selected_count: int


class ProviderUsageResponse(BaseModel):
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    cached_input_tokens: int | None = Field(default=None, ge=0)
    source: Literal["provider_reported", "locally_estimated", "unavailable"] = "unavailable"


class AskResponse(BaseModel):
    question: str
    answer: str | None
    status: Literal["answered", "evidence_retrieved", "insufficient_evidence", "provider_error"]
    provider: str
    citations: list[AnswerCitation]
    evidence: list[EvidenceResponse] = Field(default_factory=list)
    debug_retrieval: list[DebugRetrievalResult] | None = None
    retrieval: RetrievalResponse
    invalid_citation_count: int = Field(default=0, ge=0)
    error_category: ErrorCategory | None = None
    stage_timings_ms: dict[str, int] = Field(default_factory=dict)
    intent: Literal["greeting", "system_help", "general_chat", "research", "follow_up"] = "research"
    response_mode: Literal["research", "conversation", "help"] = "research"
    model_id: str | None = None
    execution_location: Literal["local", "external", "unknown"] = "unknown"
    usage: ProviderUsageResponse = Field(default_factory=ProviderUsageResponse)
    provider_latency_ms: int = Field(default=0, ge=0)
    provider_request_id: str | None = None
    request_id: str | None = None


class AgentAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    max_tool_calls: int = Field(default=5, ge=1, le=5)
    debug_trace: bool = False
    history: list[ConversationMessage] = Field(default_factory=list, max_length=12)


class AgentTraceResponse(BaseModel):
    step: int = Field(ge=1)
    event: Literal["tool_call", "final", "limit_reached", "invalid_action", "provider_error"]
    tool_name: str | None = None
    result_item_count: int | None = Field(default=None, ge=0)
    message: str | None = None


class AgentAskResponse(BaseModel):
    question: str
    answer: str | None
    status: Literal["answered", "evidence_retrieved", "insufficient_evidence", "provider_error"]
    provider: str
    citations: list[AnswerCitation]
    evidence: list[EvidenceResponse]
    tool_call_count: int = Field(ge=0, le=5)
    execution_time_ms: int = Field(ge=0)
    invalid_citation_count: int = Field(default=0, ge=0)
    error_category: ErrorCategory | None = None
    stage_timings_ms: dict[str, int] = Field(default_factory=dict)
    provider_completion_reasons: list[str] = Field(default_factory=list)
    request_id: str | None = None
    debug_trace: list[AgentTraceResponse] | None = None
    intent: Literal["greeting", "system_help", "general_chat", "research", "follow_up"] = "research"
    response_mode: Literal["research", "conversation", "help"] = "research"
    model_id: str | None = None
    execution_location: Literal["local", "external", "unknown"] = "unknown"
    usage: ProviderUsageResponse = Field(default_factory=ProviderUsageResponse)
    provider_latency_ms: int = Field(default=0, ge=0)
    provider_call_count: int = Field(default=0, ge=0)
