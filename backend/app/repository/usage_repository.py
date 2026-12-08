from typing import Any

from sqlalchemy import delete, select

from app.db.session import SessionLocal, init_db
from app.models.usage import Usage


class UsageRepository:
    """SQLAlchemy-backed usage telemetry repository."""

    def __init__(self, session_factory=SessionLocal) -> None:
        self._session_factory = session_factory

    def record(self, usage: dict[str, Any]) -> dict[str, Any]:
        init_db()
        with self._session_factory() as db:
            row = Usage(
                metric=usage["metric"],
                value=int(usage.get("value", 1)),
                detail=usage.get("detail"),
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return {
                "metric": row.metric,
                "value": row.value,
                "detail": row.detail,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }

    def summary(self) -> dict[str, Any]:
        init_db()
        with self._session_factory() as db:
            rows = list(db.execute(select(Usage).order_by(Usage.id.asc())).scalars().all())
            counts: dict[str, int] = {}
            for row in rows:
                counts[row.metric] = counts.get(row.metric, 0) + int(row.value or 1)

            recent = [
                {
                    "metric": r.metric,
                    "value": r.value,
                    "detail": r.detail,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows[-15:]
            ]
            return {
                "total_requests": counts.get("search", 0) + counts.get("chat", 0) + counts.get("stream", 0),
                "search_requests": counts.get("search", 0),
                "chat_requests": counts.get("chat", 0),
                "stream_requests": counts.get("stream", 0),
                "live_llm_requests": counts.get("mode:live", 0),
                "fallback_requests": counts.get("mode:fallback", 0),
                "recent_metrics": recent,
            }

    def clear(self) -> int:
        init_db()
        with self._session_factory() as db:
            result = db.execute(delete(Usage))
            db.commit()
            return int(result.rowcount or 0)


usage_repository = UsageRepository()
