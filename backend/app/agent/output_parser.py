from typing import Any


def parse_output(output: str, sources: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Normalize raw model/fallback text into structured agent response data."""
    cleaned = output.strip()
    suggestions: list[str] = []
    if sources:
        top_title = sources[0].get("title", "this topic")
        suggestions.append(f"Tell me more about {top_title}")
        if len(sources) > 1:
            second_title = sources[1].get("title", "related concepts")
            suggestions.append(f"How does {second_title} relate to {top_title}?")
        suggestions.append(f"Summarize key points about {top_title}")
    else:
        suggestions = [
            "What topics are stored in my Knowledge Base?",
            "How does streaming work in AgentProject?",
        ]
    return {
        "parsed": cleaned,
        "suggestions": suggestions,
    }
