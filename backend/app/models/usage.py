from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String

from ..db.base import Base


class Usage(Base):
    __tablename__ = "usage"

    id = Column(Integer, primary_key=True, index=True)
    metric = Column(String(64), nullable=False, index=True)
    value = Column(Integer, nullable=False, default=1)
    detail = Column(String(256), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
