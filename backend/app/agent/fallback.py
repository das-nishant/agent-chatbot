from typing import Any


def fallback_response(
    prompt: str = "",
    search_hits: list[dict[str, Any]] | None = None,
    reason: str = "No live LLM API key configured",
) -> dict[str, Any]:
    """Synthesize a useful local answer from retrieved knowledge hits when no live LLM is active."""
    if not prompt:
        return {"message": "Unable to process request.", "reason": reason}

    if search_hits:
        top = search_hits[0]
        others = search_hits[1:3]
        lines = [
            f"### {top['title']}",
            f"{top['snippet']} (`{top['source']}`)",
        ]
        if others:
            lines.append("\n**Related Knowledge:**")
            for hit in others:
                lines.append(f"- **{hit['title']}** (`{hit['source']}`): {hit['snippet']}")
        lines.append(
            f"\n*Mode: Local Knowledge Synthesis ({reason}).* Add an API key in the **LLM Settings** tab for full generative answers."
        )
        message = "\n".join(lines)
    else:
        message = (
            f"No matching Knowledge Base or web results were found for **\"{prompt}\"** (or search is disabled).\n\n"
            "**What you can do:**\n"
            "- Add notes or upload `.txt`/`.md` files in the **Knowledge Base** tab.\n"
            "- Keep **Knowledge Base** or **Web Search** enabled in Agent Chat.\n"
            "- Configure an **OpenAI / Gemini / Groq / Ollama** key in **LLM Settings** for full AI answers."
        )

    return {"message": message, "reason": reason}
