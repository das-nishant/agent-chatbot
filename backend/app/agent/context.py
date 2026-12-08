from typing import Any

from app.agent.prompts import get_default_prompt


def build_context(
    prompt: str,
    history: list[dict[str, str]] | None = None,
    search_hits: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Assemble system prompt, formatted search context, and message history."""
    messages: list[dict[str, str]] = [{"role": "system", "content": get_default_prompt()}]

    if history:
        for item in history[-10:]:
            role = item.get("role", "user")
            content = item.get("content", "")
            if content:
                messages.append({"role": role, "content": content})

    context_block = ""
    if search_hits:
        lines = [
            f"- [{hit['title']}] ({hit['source']}): {hit['snippet']}"
            for hit in search_hits
        ]
        context_block = "\n\nRelevant context:\n" + "\n".join(lines)

    messages.append({"role": "user", "content": f"{prompt}{context_block}"})
    return {
        "prompt": prompt,
        "history": history or [],
        "search_hits": search_hits or [],
        "messages": messages,
    }
