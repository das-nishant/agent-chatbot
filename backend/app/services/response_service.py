from typing import Any

from app.agent.graph import run_agent
from app.repository.chat_repository import chat_repository
from app.repository.usage_repository import usage_repository


class ResponseService:
    """Coordinates agent execution, chat persistence, and usage tracking."""

    async def create_response(
        self,
        prompt: str,
        session_id: str = "default",
        history: list[dict[str, str]] | None = None,
        use_search: bool = True,
        use_web_search: bool = False,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        result = await run_agent(
            prompt=prompt,
            history=history,
            use_search=use_search,
            use_web_search=use_web_search,
        )

        chat_repository.save(
            {
                "session_id": session_id,
                "prompt": prompt,
                "answer": result["answer"],
                "mode": result["mode"],
            }
        )
        usage_repository.record({"metric": "chat", "detail": session_id})
        usage_repository.record({"metric": f"mode:{result['mode']}", "detail": result["model"]})

        return {
            "session_id": session_id,
            "prompt": prompt,
            "answer": result["answer"],
            "mode": result["mode"],
            "model": result["model"],
            "sources": result["sources"],
            "suggestions": result["suggestions"],
            "request_id": request_id,
        }


response_service = ResponseService()
