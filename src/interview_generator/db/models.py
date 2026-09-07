"""ORM models.

The only persisted state is anonymous feedback metadata: a question ID
(non-reversible HMAC), a category, and a timestamp. Resumes, job
descriptions, company context, generated question text, and request
payloads are never written to the database.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base; the only table is anonymous feedback metadata."""


class InterviewFeedback(Base):
    """Anonymous feedback on one generated question (metadata only)."""

    __tablename__ = "interview_feedback"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    question_id: Mapped[str] = mapped_column(String(24), index=True)
    category: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), default=lambda: datetime.now(UTC)
    )
