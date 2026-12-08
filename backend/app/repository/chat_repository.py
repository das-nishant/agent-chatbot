from typing import Any

from sqlalchemy import delete, select

from app.db.session import SessionLocal, init_db
from app.models.chat import Chat


class ChatRepository:
    """SQLAlchemy-backed chat persistence repository."""

    def __init__(self, session_factory=SessionLocal) -> None:
        self._session_factory = session_factory

    def save(self, chat: dict[str, Any]) -> dict[str, Any]:
        init_db()
        with self._session_factory() as db:
            row = Chat(
                session_id=chat.get("session_id", "default"),
                prompt=chat["prompt"],
                answer=chat["answer"],
                mode=chat.get("mode", "fallback"),
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return {
                "id": row.id,
                "session_id": row.session_id,
                "prompt": row.prompt,
                "answer": row.answer,
                "mode": row.mode,
                "created_at": row.created_at,
            }

    def list_by_session(self, session_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        init_db()
        with self._session_factory() as db:
            stmt = select(Chat).order_by(Chat.id.desc()).limit(limit)
            if session_id:
                stmt = select(Chat).where(Chat.session_id == session_id).order_by(Chat.id.desc()).limit(limit)
            rows = list(db.execute(stmt).scalars().all())
            rows.reverse()
            return [
                {
                    "id": r.id,
                    "session_id": r.session_id,
                    "prompt": r.prompt,
                    "answer": r.answer,
                    "mode": r.mode,
                    "created_at": r.created_at,
                }
                for r in rows
            ]

    def clear(self, session_id: str | None = None) -> int:
        init_db()
        with self._session_factory() as db:
            stmt = delete(Chat)
            if session_id is not None:
                stmt = stmt.where(Chat.session_id == session_id)
            result = db.execute(stmt)
            db.commit()
            return int(result.rowcount or 0)


chat_repository = ChatRepository()
