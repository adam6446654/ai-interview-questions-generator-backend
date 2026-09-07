"""Data access for anonymous feedback metadata."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from interview_generator.db.models import InterviewFeedback


class FeedbackRepository:
    """Persists feedback metadata only — never question or source text."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, *, question_id: str, category: str) -> str:
        feedback = InterviewFeedback(question_id=question_id, category=category)
        self._session.add(feedback)
        await self._session.commit()
        return feedback.id

    async def count_by_category(self) -> dict[str, int]:
        rows = await self._session.execute(
            select(InterviewFeedback.category, func.count()).group_by(InterviewFeedback.category)
        )
        return {row[0]: row[1] for row in rows.all()}

    async def count_since(self, since: datetime) -> int:
        rows = await self._session.execute(
            select(func.count())
            .select_from(InterviewFeedback)
            .where(InterviewFeedback.created_at >= since)
        )
        return int(rows.scalar_one())
