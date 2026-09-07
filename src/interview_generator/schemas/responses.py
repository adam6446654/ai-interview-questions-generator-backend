"""API response contracts.

Responses carry span IDs (e.g. ``JD-003``) as evidence pointers — never the
span text itself, which would re-expose user material verbatim.
"""

from pydantic import BaseModel, ConfigDict, Field

from interview_generator.schemas.enums import (
    CoverageStatus,
    Difficulty,
    FeedbackCategory,
    InterviewRound,
    MatchLevel,
    Relevance,
    Seniority,
)


class SeniorityInferenceOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    seniority: Seniority
    reasoning_category: str
    basis: str


class RoleOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    title: str
    seniority: Seniority
    seniority_inference: SeniorityInferenceOut | None = None


class CategoryMixItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    category: str
    share: float


class RoundOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    round: InterviewRound
    duration_minutes: int
    average_answer_seconds: int
    recommended_question_count: int
    category_mix: tuple[CategoryMixItem, ...]


class FollowUpOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: str
    text: str


class AnswerGuidanceOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    what_it_tests: str
    strong_answer_signals: tuple[str, ...]
    common_mistakes: tuple[str, ...]
    star_prompts: tuple[str, ...]


class QuestionOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    slot_index: int
    text: str
    category: str
    relevance: Relevance
    difficulty: Difficulty
    estimated_answer_seconds: int
    requirement_refs: tuple[str, ...] = ()
    competency_refs: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = ()
    follow_ups: tuple[FollowUpOut, ...] = ()
    answer_guidance: AnswerGuidanceOut | None = None


class GapProbeOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    requirement_id: str
    requirement_text_excerpt: str
    text: str
    match: MatchLevel


class ReverseQuestionOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    category: str
    text: str


class RequirementCoverageOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    requirement_id: str
    status: CoverageStatus
    question_ids: tuple[str, ...] = ()


class CompetencyCoverageOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    competency_id: str
    status: CoverageStatus
    question_ids: tuple[str, ...] = ()


class CoverageOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    rate: float
    requirements: tuple[RequirementCoverageOut, ...] = ()
    competencies: tuple[CompetencyCoverageOut, ...] = ()


class ProviderOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    model: str
    fallback_used: bool


class PipelineNotes(BaseModel):
    model_config = ConfigDict(frozen=True)

    fairness_reviewed: int = 0
    duplicates_removed: int = 0
    questions_dropped: int = 0
    repaired: bool = False
    notes: tuple[str, ...] = ()


class InterviewQuestionsResponse(BaseModel):
    """Strongly-typed generation response."""

    model_config = ConfigDict(frozen=True)

    request_id: str
    role: RoleOut
    round: RoundOut
    questions: tuple[QuestionOut, ...]
    gap_probes: tuple[GapProbeOut, ...] = ()
    reverse_questions: tuple[ReverseQuestionOut, ...] = ()
    coverage: CoverageOut
    resume_pii_removed: dict[str, int] = Field(default_factory=dict)
    provider: ProviderOut
    pipeline: PipelineNotes


class FeedbackAcceptedResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: str = "accepted"
    category: FeedbackCategory


class HealthResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: str


class ReadyResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: str
    checks: dict[str, bool]


class MetaResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    service: str
    version: str
    audiences: tuple[str, ...]
    rounds: tuple[str, ...]
    seniority_levels: tuple[str, ...]
    durations_minutes: tuple[int, ...]
    question_count_range: tuple[int, int]
    follow_ups_range: tuple[int, int]
    languages: tuple[str, ...]
    limits: dict[str, int]
