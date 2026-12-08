import uuid
from typing import Any

from sqlalchemy import delete, func, select

from app.db.session import SessionLocal, init_db
from app.models.knowledge import KnowledgeDocument

_DEFAULT_SEED_DOCS: list[dict[str, str]] = [
    {
        "doc_key": "kb-overview",
        "title": "AgentProject Architecture Overview",
        "content": (
            "AgentProject is a FastAPI AI Knowledge Assistant using LangChain, SSE streaming, "
            "SQLAlchemy persistence for chats, usage telemetry, and a user-editable knowledge base."
        ),
        "source": "app/main.py",
    },
    {
        "doc_key": "kb-agent-graph",
        "title": "Agent Pipeline & Graph",
        "content": (
            "The agent pipeline retrieves matching knowledge base and optional web context, "
            "builds conversation history, invokes an OpenAI-compatible LangChain model "
            "(or synthesizes an answer locally when no API key is configured), and extracts suggestions."
        ),
        "source": "app/agent/graph.py",
    },
    {
        "doc_key": "kb-streaming",
        "title": "Server-Sent Events (SSE) Streaming",
        "content": (
            "POST /api/v1/agent/stream returns real-time SSE events (status, sources, "
            "token, done) powered by sse-starlette."
        ),
        "source": "app/agent/streaming.py",
    },
    {
        "doc_key": "kb-api-endpoints",
        "title": "REST API v1 Interface",
        "content": (
            "Endpoints under /api/v1 include /search, /knowledge, /agent/chat, /agent/stream, "
            "/agent/chats, /agent/usage, /agent/settings, and /agent/interface."
        ),
        "source": "app/api/v1/router.py",
    },
]


class KnowledgeRepository:
    """SQLAlchemy-backed repository for searchable knowledge base documents."""

    def __init__(self, session_factory=SessionLocal) -> None:
        self._session_factory = session_factory
        self._seeded = False

    def ensure_seeded(self) -> None:
        init_db()
        if self._seeded:
            return
        with self._session_factory() as db:
            count = db.execute(select(func.count(KnowledgeDocument.id))).scalar() or 0
            if count == 0:
                for item in _DEFAULT_SEED_DOCS:
                    db.add(KnowledgeDocument(**item))
                db.commit()
        self._seeded = True

    def list_all(self, limit: int = 100) -> list[dict[str, Any]]:
        self.ensure_seeded()
        with self._session_factory() as db:
            rows = list(
                db.execute(select(KnowledgeDocument).order_by(KnowledgeDocument.id.desc()).limit(limit))
                .scalars()
                .all()
            )
            return [
                {
                    "id": r.id,
                    "doc_key": r.doc_key,
                    "title": r.title,
                    "content": r.content,
                    "source": r.source,
                    "created_at": r.created_at,
                }
                for r in rows
            ]

    def add(self, title: str, content: str, source: str = "user-note") -> dict[str, Any]:
        self.ensure_seeded()
        with self._session_factory() as db:
            row = KnowledgeDocument(
                doc_key=f"doc-{uuid.uuid4().hex[:10]}",
                title=title.strip(),
                content=content.strip(),
                source=source.strip() or "user-note",
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return {
                "id": row.id,
                "doc_key": row.doc_key,
                "title": row.title,
                "content": row.content,
                "source": row.source,
                "created_at": row.created_at,
            }

    def remove(self, doc_id: int) -> bool:
        self.ensure_seeded()
        with self._session_factory() as db:
            result = db.execute(delete(KnowledgeDocument).where(KnowledgeDocument.id == doc_id))
            db.commit()
            return bool(result.rowcount)

    def clear_all(self) -> int:
        init_db()
        with self._session_factory() as db:
            result = db.execute(delete(KnowledgeDocument))
            db.commit()
            self._seeded = False
            return int(result.rowcount or 0)


knowledge_repository = KnowledgeRepository()
