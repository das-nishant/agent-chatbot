from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class SearchHit(BaseModel):
    id: str
    title: str
    snippet: str
    source: str
    score: float = 1.0


class SearchResponse(BaseModel):
    query: str
    results: list[SearchHit] = Field(default_factory=list)
    total: int = 0


class AgentChatResponse(BaseModel):
    session_id: str
    prompt: str
    answer: str
    mode: str
    model: str
    sources: list[SearchHit] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    request_id: str | None = None


class ChatRecordResponse(BaseModel):
    id: int
    session_id: str
    prompt: str
    answer: str
    mode: str
    created_at: datetime


class UsageSummaryResponse(BaseModel):
    total_requests: int = 0
    search_requests: int = 0
    chat_requests: int = 0
    stream_requests: int = 0
    live_llm_requests: int = 0
    fallback_requests: int = 0
    recent_metrics: list[dict[str, Any]] = Field(default_factory=list)


class KnowledgeDocumentResponse(BaseModel):
    id: int
    doc_key: str
    title: str
    content: str
    source: str
    created_at: datetime


class LLMSettingsResponse(BaseModel):
    llm_mode: str
    has_api_key: bool
    masked_api_key: str | None = None
    openai_base_url: str | None = None
    openai_model: str
