import json
from collections.abc import AsyncIterator
from typing import Any

from app.agent.context import build_context
from app.agent.output_parser import parse_output
from app.repository.chat_repository import chat_repository
from app.repository.usage_repository import usage_repository
from app.services.llm_service import llm_service
from app.services.search_service import search_service


async def stream_response(
    prompt: str,
    session_id: str = "default",
    history: list[dict[str, str]] | None = None,
    use_search: bool = True,
    use_web_search: bool = False,
) -> AsyncIterator[dict[str, str]]:
    """Yield SSE event dictionaries for real-time agent streaming."""
    yield {
        "event": "status",
        "data": json.dumps({"stage": "searching" if (use_search or use_web_search) else "preparing"}),
    }

    search_hits: list[dict[str, Any]] = []
    if use_search or use_web_search:
        search_result = await search_service.search(
            prompt,
            limit=4,
            include_web=use_web_search,
            include_local=use_search,
        )
        search_hits = search_result.get("hits", [])

    yield {
        "event": "sources",
        "data": json.dumps({"sources": search_hits}),
    }

    ctx = build_context(prompt=prompt, history=history, search_hits=search_hits)
    collected: list[str] = []
    final_mode = "fallback"
    final_model = "local-knowledge"

    async for chunk in llm_service.stream_complete(
        prompt=prompt,
        messages=ctx["messages"],
        search_hits=search_hits,
    ):
        token = chunk["token"]
        final_mode = chunk["mode"]
        final_model = chunk["model"]
        collected.append(token)
        yield {
            "event": "token",
            "data": json.dumps({"token": token}),
        }

    full_text = "".join(collected)
    parsed = parse_output(full_text, sources=search_hits)

    chat_repository.save(
        {
            "session_id": session_id,
            "prompt": prompt,
            "answer": parsed["parsed"],
            "mode": final_mode,
        }
    )
    usage_repository.record({"metric": "stream", "detail": session_id})
    usage_repository.record({"metric": f"mode:{final_mode}", "detail": final_model})

    yield {
        "event": "done",
        "data": json.dumps(
            {
                "session_id": session_id,
                "answer": parsed["parsed"],
                "mode": final_mode,
                "model": final_model,
                "suggestions": parsed["suggestions"],
            }
        ),
    }
