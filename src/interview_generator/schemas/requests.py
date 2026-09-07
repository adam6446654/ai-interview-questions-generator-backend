"""API request contracts.

Field limits here are the public API contract (mirrored by configuration
defaults); request bodies larger than the body limit are rejected earlier by
middleware, and per-field limits are enforced here with precise errors.
"""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from interview_generator.profile.round_sense import SUPPORTED_DURATIONS
from interview_generator.schemas.enums import (
    Audience,
    FeedbackCategory,
    InterviewRound,
    Seniority,
    SupportedLanguage,
)

QUESTION_ID_PATTERN = r"^[0-9a-f]{24}$"


class InterviewQuestionsRequest(BaseModel):
    """Generate interview questions for one specific role."""

    model_config = ConfigDict(extra="forbid")

    role_title: str = Field(min_length=1, max_length=200)
    job_description: str | None = Field(default=None, max_length=20_000)
    resume: str | None = Field(default=None, max_length=25_000)
    company_context: str | None = Field(default=None, max_length=10_000)
    custom_requirements: list[str] = Field(default_factory=list, max_length=10)
    question_count: int = Field(default=10, ge=3, le=30)
    follow_ups_per_question: int = Field(default=3, ge=0, le=3)
    audience: Audience = Audience.CANDIDATE_PREP
    interview_round: InterviewRound = InterviewRound.GENERAL
    duration_minutes: int = Field(default=30)
    seniority: Seniority = Seniority.AUTO
    language: SupportedLanguage = SupportedLanguage.EN

    @field_validator("role_title", "job_description", "resume", "company_context")
    @classmethod
    def _reject_whitespace_only(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("must contain visible text")
        return value

    @field_validator("custom_requirements")
    @classmethod
    def _validate_custom_requirements(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            if not item.strip():
                raise ValueError("custom requirements must contain visible text")
            if len(item) > 500:
                raise ValueError("each custom requirement must be at most 500 characters")
            cleaned.append(item.strip())
        return cleaned

    @field_validator("duration_minutes")
    @classmethod
    def _validate_duration(cls, value: int) -> int:
        if value not in SUPPORTED_DURATIONS:
            joined = ", ".join(str(d) for d in SUPPORTED_DURATIONS)
            raise ValueError(f"duration_minutes must be one of: {joined}")
        return value


class InterviewFeedbackRequest(BaseModel):
    """Anonymous feedback on one generated question.

    Deliberately text-free: no free-form comments are accepted, so nothing
    derived from source material can re-enter the system through feedback.
    """

    model_config = ConfigDict(extra="forbid")

    question_id: str = Field(pattern=QUESTION_ID_PATTERN)
    category: FeedbackCategory
