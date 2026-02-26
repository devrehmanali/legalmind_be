from __future__ import annotations

from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String

from core.database import Base


class DocumentAccessLog(Base):
    __tablename__ = "document_access_log"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    document_id = Column(Integer, nullable=True, index=True)
    action_type = Column(String(100), nullable=False)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(String(512), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
