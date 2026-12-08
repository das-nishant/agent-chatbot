import html
import logging
import re
from typing import Any

import httpx

from app.repository.knowledge_repository import knowledge_repository

logger = logging.getLogger("agent_project.search")

_STOPWORDS = {
    "what", "is", "are", "the", "this", "that", "how", "does", "do", "can", "you",
    "for", "with", "and", "or", "in", "on", "to", "of", "a", "an", "tell", "me",
    "about", "explain", "show", "please", "why", "when", "where", "which",
}


class SearchService:
    """Search service querying chunked Knowledge Base passages and optional live web summaries."""

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        tokens = [tok for tok in re.findall(r"[a-z0-9]+", text.lower()) if len(tok) > 1]
        meaningful = [tok for tok in tokens if tok not in _STOPWORDS]
        return meaningful or tokens

    @staticmethod
    def _chunk_text(text: str, chunk_size: int = 360, overlap: int = 72) -> list[str]:
        clean = " ".join(text.split())
        if len(clean) <= chunk_size:
            return [clean] if clean else [""]
        chunks: list[str] = []
        step = max(1, chunk_size - overlap)
        for start in range(0, len(clean), step):
            chunk = clean[start : start + chunk_size]
            if start > 0:
                chunk = f"...{chunk}"
            if start + chunk_size < len(clean):
                chunk = f"{chunk}..."
            chunks.append(chunk)
            if start + chunk_size >= len(clean):
                break
        return chunks

    @classmethod
    def _score_document(
        cls,
        doc: dict[str, Any],
        terms: list[str],
        raw_query: str,
    ) -> tuple[float, str] | None:
        title_lower = doc["title"].lower()
        source_lower = doc["source"].lower()
        phrase = " ".join(raw_query.lower().split())

        if not terms:
            return 0.4, cls._chunk_text(doc["content"])[0]

        best_score = 0.0
        best_chunk = ""
        title_hits = sum(1 for term in terms if term in title_lower)
        source_hits = sum(1 for term in terms if term in source_lower)

        for chunk in cls._chunk_text(doc["content"]):
            chunk_lower = chunk.lower()
            unique_hits = sum(1 for term in terms if term in chunk_lower)
            tf_hits = sum(chunk_lower.count(term) for term in terms)
            phrase_bonus = 0.2 if (len(phrase) > 3 and phrase in chunk_lower) else 0.0

            total_signal = unique_hits + title_hits + source_hits
            if total_signal == 0:
                continue

            coverage = (unique_hits + title_hits * 0.8 + source_hits * 0.4) / max(1, len(terms))
            tf_bonus = min(0.25, tf_hits * 0.04)
            score = round(min(1.0, 0.35 + coverage * 0.45 + tf_bonus + phrase_bonus), 2)
            if score > best_score:
                best_score = score
                best_chunk = chunk

        if best_score <= 0:
            return None
        return best_score, best_chunk

    async def _search_web(self, query: str, limit: int = 3) -> list[dict[str, Any]]:
        hits: list[dict[str, Any]] = []
        try:
            async with httpx.AsyncClient(timeout=4.0, follow_redirects=True) as client:
                try:
                    ddg_resp = await client.get(
                        "https://api.duckduckgo.com/",
                        params={"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"},
                        headers={"User-Agent": "AgentProject/0.1"},
                    )
                    if ddg_resp.status_code == 200:
                        ddg = ddg_resp.json()
                        abstract = (ddg.get("AbstractText") or "").strip()
                        if abstract:
                            hits.append(
                                {
                                    "id": "web-ddg-abstract",
                                    "title": ddg.get("Heading") or query,
                                    "snippet": abstract,
                                    "source": ddg.get("AbstractURL") or "https://duckduckgo.com",
                                    "score": 0.8,
                                }
                            )
                except Exception:
                    pass

                if len(hits) < limit:
                    wiki_resp = await client.get(
                        "https://en.wikipedia.org/w/api.php",
                        params={
                            "action": "query",
                            "list": "search",
                            "srsearch": query,
                            "srlimit": limit - len(hits),
                            "format": "json",
                        },
                        headers={"User-Agent": "AgentProject/0.1"},
                    )
                    if wiki_resp.status_code == 200:
                        data = wiki_resp.json()
                        for item in data.get("query", {}).get("search", [])[: limit - len(hits)]:
                            raw_snippet = html.unescape(re.sub(r"<[^>]+>", "", item.get("snippet", "")))
                            title = item.get("title", "Wikipedia")
                            hits.append(
                                {
                                    "id": f"web-wiki-{item.get('pageid', title)}",
                                    "title": title,
                                    "snippet": raw_snippet or title,
                                    "source": f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}",
                                    "score": 0.75,
                                }
                            )
        except Exception as exc:
            logger.debug("Web search skipped/unavailable: %s", exc)
        return hits

    async def search(
        self,
        query: str,
        limit: int = 5,
        include_web: bool = False,
        include_local: bool = True,
    ) -> dict[str, Any]:
        terms = self._tokenize(query)
        scored: list[dict[str, Any]] = []

        if include_local:
            docs = knowledge_repository.list_all(limit=200)
            for doc in docs:
                ranked = self._score_document(doc, terms, query)
                if ranked is None:
                    continue
                score, snippet = ranked
                scored.append(
                    {
                        "id": doc["doc_key"],
                        "title": doc["title"],
                        "snippet": snippet,
                        "source": doc["source"],
                        "score": score,
                    }
                )
            scored.sort(key=lambda item: item["score"], reverse=True)

        if include_web:
            web_budget = limit if not include_local else min(2, limit)
            local_hits = scored[: max(0, limit - web_budget)] if include_local else []
            web_hits = await self._search_web(query, limit=web_budget)
            hits = (local_hits + web_hits)[:limit]
            if include_local and len(hits) < limit:
                seen_ids = {h["id"] for h in hits}
                for item in scored:
                    if item["id"] not in seen_ids:
                        hits.append(item)
                        if len(hits) >= limit:
                            break
        else:
            hits = scored[:limit]

        return {"query": query, "hits": hits, "total": len(hits)}


search_service = SearchService()
