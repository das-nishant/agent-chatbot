from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String, Text

from ..db.base import Base


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id = Column(Integer, primary_key=True, index=True)
    doc_key = Column(String(128), nullable=False, unique=True, index=True)
    title = Column(String(256), nullable=False)
    content = Column(Text, nullable=False)
    source = Column(String(256), nullable=False, default="user-note")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
