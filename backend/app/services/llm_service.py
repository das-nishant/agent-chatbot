import asyncio
import logging
from collections.abc import AsyncIterator
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from app.agent.fallback import fallback_response
from app.core.config import settings

logger = logging.getLogger("agent_project.llm")


class LLMService:
    """LangChain-backed LLM service supporting OpenAI & OpenAI-compatible endpoints."""

    def is_live_configured(self) -> bool:
        has_key = bool(settings.openai_api_key and settings.openai_api_key.strip())
        base_url = (settings.openai_base_url or "").strip().lower()
        is_local_provider = base_url.startswith(
            ("http://localhost", "http://127.0.0.1", "http://host.docker.internal", "http://ollama")
        )
        return has_key or is_local_provider

    def _build_client(self, streaming: bool = False) -> ChatOpenAI:
        api_key = (settings.openai_api_key or "").strip() or "local-ollama"
        kwargs: dict[str, Any] = {
            "api_key": api_key,
            "model": settings.openai_model,
            "streaming": streaming,
            "temperature": 0.3,
        }
        base_url = (settings.openai_base_url or "").strip()
        if base_url:
            kwargs["base_url"] = base_url
        return ChatOpenAI(**kwargs)

    @staticmethod
    def _to_langchain_messages(messages: list[dict[str, str]]) -> list[Any]:
        converted: list[Any] = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "system":
                converted.append(SystemMessage(content=content))
            elif role == "assistant":
                converted.append(AIMessage(content=content))
            else:
                converted.append(HumanMessage(content=content))
        return converted

    async def complete(
        self,
        prompt: str,
        messages: list[dict[str, str]] | None = None,
        search_hits: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if not self.is_live_configured():
            fb = fallback_response(prompt=prompt, search_hits=search_hits)
            return {
                "text": fb["message"],
                "mode": "fallback",
                "model": "local-knowledge",
            }

        try:
            client = self._build_client(streaming=False)
            lc_messages = self._to_langchain_messages(
                messages or [{"role": "user", "content": prompt}]
            )
            result = await client.ainvoke(lc_messages)
            return {
                "text": str(result.content),
                "mode": "live",
                "model": settings.openai_model,
            }
        except Exception as exc:  # pragma: no cover - network/key errors
            logger.warning("Live LLM call failed, switching to fallback: %s", exc)
            fb = fallback_response(
                prompt=prompt,
                search_hits=search_hits,
                reason=f"LLM request failed ({type(exc).__name__})",
            )
            return {
                "text": fb["message"],
                "mode": "fallback",
                "model": "local-knowledge",
            }

    async def stream_complete(
        self,
        prompt: str,
        messages: list[dict[str, str]] | None = None,
        search_hits: list[dict[str, Any]] | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        if not self.is_live_configured():
            fb = fallback_response(prompt=prompt, search_hits=search_hits)
            words = fb["message"].split(" ")
            for idx, word in enumerate(words):
                token = word if idx == 0 else f" {word}"
                yield {"token": token, "mode": "fallback", "model": "local-knowledge"}
                await asyncio.sleep(0.012)
            return

        try:
            client = self._build_client(streaming=True)
            lc_messages = self._to_langchain_messages(
                messages or [{"role": "user", "content": prompt}]
            )
            async for chunk in client.astream(lc_messages):
                text = getattr(chunk, "content", "")
                if text:
                    yield {"token": str(text), "mode": "live", "model": settings.openai_model}
        except Exception as exc:  # pragma: no cover - network/key errors
            logger.warning("Live LLM stream failed, switching to fallback: %s", exc)
            fb = fallback_response(
                prompt=prompt,
                search_hits=search_hits,
                reason=f"LLM stream failed ({type(exc).__name__})",
            )
            yield {"token": fb["message"], "mode": "fallback", "model": "local-knowledge"}

    async def test_connection(self) -> dict[str, Any]:
        """Verify live LLM credentials/endpoint with a minimal prompt."""
        if not self.is_live_configured():
            return {
                "ok": False,
                "mode": "fallback",
                "model": "local-knowledge",
                "detail": "No API key or local Ollama base URL configured.",
            }
        try:
            client = self._build_client(streaming=False)
            result = await client.ainvoke([HumanMessage(content="Reply with OK.")])
            return {
                "ok": True,
                "mode": "live",
                "model": settings.openai_model,
                "detail": f"Connected successfully ({str(result.content).strip()[:60]})",
            }
        except Exception as exc:
            return {
                "ok": False,
                "mode": "live",
                "model": settings.openai_model,
                "detail": f"{type(exc).__name__}: {exc}",
            }


llm_service = LLMService()
