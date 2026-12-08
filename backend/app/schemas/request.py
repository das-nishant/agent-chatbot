from typing import Literal

from pydantic import BaseModel, Field, field_validator


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Search query string")
    limit: int = Field(default=5, ge=1, le=20, description="Maximum number of results")
    include_web: bool = Field(default=False, description="Also query live Wikipedia instant answers")

    @field_validator("query")
    @classmethod
    def strip_non_empty_query(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Query must not be blank")
        return cleaned


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(..., min_length=1)


class AgentChatRequest(BaseModel):
    prompt: str = Field(..., min_length=1, description="User prompt for the agent")
    session_id: str = Field(default="default", description="Conversation session identifier")
    use_search: bool = Field(default=True, description="Include knowledge base context before answering")
    use_web_search: bool = Field(default=False, description="Include live web instant answers")
    history: list[ChatMessage] = Field(default_factory=list, description="Optional prior turns")

    @field_validator("prompt")
    @classmethod
    def strip_non_empty_prompt(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Prompt must not be blank")
        return cleaned


class KnowledgeCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=256)
    content: str = Field(..., min_length=1)
    source: str = Field(default="user-note", max_length=256)

    @field_validator("title", "content")
    @classmethod
    def strip_non_empty_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank")
        return cleaned


class LLMSettingsUpdateRequest(BaseModel):
    openai_api_key: str | None = Field(default=None, description="API key (leave blank to keep unchanged)")
    openai_base_url: str | None = Field(default=None, description="Optional OpenAI-compatible base URL (OpenAI, Gemini, Groq, Ollama)")
    openai_model: str = Field(default="gpt-4o-mini", min_length=1)
    clear_api_key: bool = Field(default=False)

    @field_validator("openai_model")
    @classmethod
    def strip_non_empty_model(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Model name must not be blank")
        return cleaned
