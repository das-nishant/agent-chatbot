from pathlib import Path

from fastapi import APIRouter, Query, Request
from sse_starlette.sse import EventSourceResponse

from app.agent.graph import build_graph
from app.agent.streaming import stream_response
from app.core.config import settings
from app.repository.chat_repository import chat_repository
from app.repository.usage_repository import usage_repository
from app.schemas.request import AgentChatRequest, LLMSettingsUpdateRequest
from app.schemas.response import (
    AgentChatResponse,
    ChatRecordResponse,
    LLMSettingsResponse,
    UsageSummaryResponse,
)
from app.services.llm_service import llm_service
from app.services.response_service import response_service

agent_router = APIRouter()


def _mask_key(key: str | None) -> str | None:
    if not key or not key.strip():
        return None
    cleaned = key.strip()
    if len(cleaned) <= 8:
        return "*" * len(cleaned)
    return f"{cleaned[:4]}...{cleaned[-4:]}"


def _persist_env_updates(updates: dict[str, str]) -> None:
    env_path = Path(__file__).resolve().parents[3] / ".env"
    existing_lines: list[str] = []
    if env_path.exists():
        existing_lines = env_path.read_text(encoding="utf-8").splitlines()

    seen: set[str] = set()
    new_lines: list[str] = []
    for line in existing_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            new_lines.append(line)
            continue
        k, _ = line.split("=", 1)
        key = k.strip()
        if key in updates:
            new_lines.append(f"{key}={updates[key]}")
            seen.add(key)
        else:
            new_lines.append(line)

    for key, value in updates.items():
        if key not in seen:
            new_lines.append(f"{key}={value}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


@agent_router.get("/interface")
async def get_interface() -> dict:
    """Return a machine-readable overview of the project's purpose, mode, and interface."""
    is_live = llm_service.is_live_configured()
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "purpose": (
            "FastAPI AI Knowledge Assistant & Search Backend powered by LangChain, "
            "SQLite Knowledge Base + optional web search, SSE token streaming, and chat/usage tracking."
        ),
        "llm_mode": "live" if is_live else "fallback",
        "model": settings.openai_model if is_live else "local-knowledge",
        "graph": build_graph(),
        "endpoints": [
            {"method": "GET", "path": "/", "description": "Interactive Web UI"},
            {"method": "GET", "path": "/health", "description": "Health and mode check"},
            {"method": "GET", "path": "/docs", "description": "Swagger OpenAPI documentation"},
            {"method": "GET", "path": f"{settings.api_prefix}/search", "description": "Search knowledge base & web"},
            {"method": "POST", "path": f"{settings.api_prefix}/search", "description": "JSON body search"},
            {"method": "GET", "path": f"{settings.api_prefix}/knowledge", "description": "List knowledge documents"},
            {"method": "POST", "path": f"{settings.api_prefix}/knowledge", "description": "Add knowledge document"},
            {"method": "DELETE", "path": f"{settings.api_prefix}/knowledge/{{doc_id}}", "description": "Delete knowledge document"},
            {"method": "POST", "path": f"{settings.api_prefix}/agent/chat", "description": "Run agent and return JSON"},
            {"method": "POST", "path": f"{settings.api_prefix}/agent/stream", "description": "Stream agent events via SSE"},
            {"method": "GET", "path": f"{settings.api_prefix}/agent/chats", "description": "List saved chat turns"},
            {"method": "DELETE", "path": f"{settings.api_prefix}/agent/chats", "description": "Clear saved chat turns"},
            {"method": "GET", "path": f"{settings.api_prefix}/agent/usage", "description": "Usage metrics summary"},
            {"method": "DELETE", "path": f"{settings.api_prefix}/agent/usage", "description": "Reset usage telemetry"},
            {"method": "GET", "path": f"{settings.api_prefix}/agent/settings", "description": "Inspect LLM provider settings"},
            {"method": "POST", "path": f"{settings.api_prefix}/agent/settings", "description": "Update LLM provider settings"},
            {"method": "POST", "path": f"{settings.api_prefix}/agent/settings/test", "description": "Test active LLM connection"},
            {"method": "GET", "path": f"{settings.api_prefix}/agent/interface", "description": "Project interface metadata"},
        ],
    }


@agent_router.get("/settings", response_model=LLMSettingsResponse)
async def get_llm_settings() -> LLMSettingsResponse:
    return LLMSettingsResponse(
        llm_mode="live" if llm_service.is_live_configured() else "fallback",
        has_api_key=bool(settings.openai_api_key and settings.openai_api_key.strip()),
        masked_api_key=_mask_key(settings.openai_api_key),
        openai_base_url=settings.openai_base_url,
        openai_model=settings.openai_model,
    )


@agent_router.post("/settings", response_model=LLMSettingsResponse)
async def update_llm_settings(payload: LLMSettingsUpdateRequest) -> LLMSettingsResponse:
    env_updates: dict[str, str] = {}

    if payload.clear_api_key:
        settings.openai_api_key = None
        env_updates["OPENAI_API_KEY"] = ""
    elif payload.openai_api_key is not None and payload.openai_api_key.strip():
        settings.openai_api_key = payload.openai_api_key.strip()
        env_updates["OPENAI_API_KEY"] = settings.openai_api_key

    if payload.openai_base_url is not None:
        cleaned_url = payload.openai_base_url.strip() or None
        settings.openai_base_url = cleaned_url
        env_updates["OPENAI_BASE_URL"] = cleaned_url or ""

    settings.openai_model = payload.openai_model.strip()
    env_updates["OPENAI_MODEL"] = settings.openai_model

    if env_updates:
        _persist_env_updates(env_updates)

    return await get_llm_settings()


@agent_router.post("/settings/test")
async def test_llm_settings() -> dict:
    return await llm_service.test_connection()


@agent_router.post("/chat", response_model=AgentChatResponse)
async def agent_chat(payload: AgentChatRequest, request: Request) -> AgentChatResponse:
    req_id = getattr(request.state, "request_id", None)
    history = [msg.model_dump() for msg in payload.history]
    result = await response_service.create_response(
        prompt=payload.prompt,
        session_id=payload.session_id,
        history=history,
        use_search=payload.use_search,
        use_web_search=payload.use_web_search,
        request_id=req_id,
    )
    return AgentChatResponse(**result)


@agent_router.post("/stream")
async def agent_stream(payload: AgentChatRequest) -> EventSourceResponse:
    history = [msg.model_dump() for msg in payload.history]
    generator = stream_response(
        prompt=payload.prompt,
        session_id=payload.session_id,
        history=history,
        use_search=payload.use_search,
        use_web_search=payload.use_web_search,
    )
    return EventSourceResponse(generator)


@agent_router.get("/chats", response_model=list[ChatRecordResponse])
async def list_chats(
    session_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[ChatRecordResponse]:
    records = chat_repository.list_by_session(session_id=session_id, limit=limit)
    return [ChatRecordResponse(**item) for item in records]


@agent_router.delete("/chats")
async def clear_chats(session_id: str | None = Query(default=None)) -> dict[str, int]:
    deleted = chat_repository.clear(session_id=session_id)
    return {"deleted": deleted}


@agent_router.get("/usage", response_model=UsageSummaryResponse)
async def get_usage() -> UsageSummaryResponse:
    return UsageSummaryResponse(**usage_repository.summary())


@agent_router.delete("/usage")
async def clear_usage() -> dict[str, int]:
    deleted = usage_repository.clear()
    return {"deleted": deleted}
