from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String, Text

from ..db.base import Base


class Chat(Base):
    __tablename__ = "chats"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(128), nullable=False, default="default", index=True)
    prompt = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    mode = Column(String(32), nullable=False, default="fallback")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
