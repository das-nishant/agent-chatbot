from collections.abc import Generator
from pathlib import Path
from threading import Lock

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.base import Base


def _build_engine_url(raw_url: str) -> str:
    if raw_url.startswith("postgresql+asyncpg://"):
        return raw_url.replace("postgresql+asyncpg://", "postgresql://", 1)
    return raw_url


_engine_url = _build_engine_url(settings.database_url)
if (
    _engine_url.startswith("sqlite:///")
    and not _engine_url.startswith("sqlite:///:memory:")
    and "mode=memory" not in _engine_url
    and not _engine_url.startswith("sqlite:///file:")
):
    db_file = Path(_engine_url.removeprefix("sqlite:///"))
    db_file.parent.mkdir(parents=True, exist_ok=True)
_connect_args = {"check_same_thread": False} if _engine_url.startswith("sqlite") else {}

engine = create_engine(_engine_url, connect_args=_connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


_db_lock = Lock()
_db_initialized = False


def init_db(force: bool = False) -> None:
    global _db_initialized
    if _db_initialized and not force:
        return
    with _db_lock:
        if _db_initialized and not force:
            return
        import app.models.chat  # noqa: F401
        import app.models.knowledge  # noqa: F401
        import app.models.usage  # noqa: F401

        Base.metadata.create_all(bind=engine)
        _db_initialized = True


def get_session() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
