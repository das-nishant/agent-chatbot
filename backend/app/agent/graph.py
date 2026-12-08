from typing import Any

from app.agent.context import build_context
from app.agent.output_parser import parse_output
from app.services.llm_service import llm_service
from app.services.search_service import search_service


def build_graph() -> dict[str, Any]:
    """Describe and return the agent pipeline graph structure."""
    return {
        "name": "agent_project_graph",
        "nodes": ["search", "build_context", "llm_or_fallback", "parse_output"],
        "edges": [
            ("input", "search"),
            ("search", "build_context"),
            ("build_context", "llm_or_fallback"),
            ("llm_or_fallback", "parse_output"),
            ("parse_output", "output"),
        ],
    }


async def run_agent(
    prompt: str,
    history: list[dict[str, str]] | None = None,
    use_search: bool = True,
    use_web_search: bool = False,
) -> dict[str, Any]:
    """Execute the agent pipeline end-to-end."""
    search_hits: list[dict[str, Any]] = []
    if use_search or use_web_search:
        search_result = await search_service.search(
            prompt,
            limit=4,
            include_web=use_web_search,
            include_local=use_search,
        )
        search_hits = search_result.get("hits", [])

    ctx = build_context(prompt=prompt, history=history, search_hits=search_hits)
    completion = await llm_service.complete(
        prompt=prompt,
        messages=ctx["messages"],
        search_hits=search_hits,
    )
    parsed = parse_output(completion["text"], sources=search_hits)

    return {
        "answer": parsed["parsed"],
        "suggestions": parsed["suggestions"],
        "sources": search_hits,
        "mode": completion["mode"],
        "model": completion["model"],
    }
