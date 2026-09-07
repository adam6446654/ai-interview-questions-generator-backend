"""Provider-facing structured output schemas and their domain translations.

The ``LLM*`` models are the wire schemas providers are forced into
(Structured Outputs). They use JSON-schema-safe shapes (lists, nullable
fields instead of defaults). Everything crossing into the pipeline is
converted to the domain shapes below, with enum validation failing
closed as ``INVALID_OUTPUT``.
"""

from pydantic import BaseModel, ConfigDict, Field

from interview_generator.errors import InvalidProviderOutputError
from interview_generator.profile.role_profile import (
    CompetencyDraft,
    ProfileExtractionDraft,
    RequirementDraft,
)
from interview_generator.reverse import REVERSE_CATEGORIES
from interview_generator.schemas.enums import (
    FollowUpKind,
    QuestionCategory,
)


class LLMFollowUp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    text: str = Field(min_length=1, max_length=500)


class LLMAnswerGuidance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    what_it_tests: str = Field(min_length=1, max_length=300)
    strong_answer_signals: list[str] = Field(max_length=4)
    common_mistakes: list[str] = Field(max_length=3)
    star_prompts: list[str] = Field(max_length=4)


class LLMQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slot_index: int = Field(ge=0, le=29)
    text: str = Field(min_length=8, max_length=400)
    category: str
    requirement_refs: list[str]
    competency_refs: list[str]
    evidence_refs: list[str]
    follow_ups: list[LLMFollowUp]
    answer_guidance: LLMAnswerGuidance | None


class LLMGapProbe(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_id: str
    text: str = Field(min_length=8, max_length=500)


class LLMReverseQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str
    text: str = Field(min_length=8, max_length=400)


class LLMGenerationBundle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    questions: list[LLMQuestion] = Field(min_length=1, max_length=60)
    gap_probes: list[LLMGapProbe] = Field(max_length=20)
    reverse_questions: list[LLMReverseQuestion] = Field(max_length=12)


class LLMRequirementDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    text: str = Field(min_length=3, max_length=300)
    importance: str
    evidence_refs: list[str] = Field(max_length=8)


class LLMCompetencyDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    type: str
    evidence_refs: list[str] = Field(max_length=8)


class LLMProfileExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    normalized_title: str = Field(min_length=2, max_length=200)
    industry: str | None = Field(default=None, max_length=80)
    seniority_inferred: str | None = None
    seniority_reasoning_category: str | None = Field(default=None, max_length=80)
    seniority_basis: str | None = Field(default=None, max_length=300)
    requirements: list[LLMRequirementDraft] = Field(max_length=40)
    competencies: list[LLMCompetencyDraft] = Field(max_length=40)
    ambiguities: list[str] = Field(max_length=12)
    interview_priorities: list[str] = Field(max_length=12)


# --- Domain shapes (what the pipeline actually works with) -----------------


class FollowUpDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: FollowUpKind
    text: str


class AnswerGuidance(BaseModel):
    model_config = ConfigDict(frozen=True)

    what_it_tests: str
    strong_answer_signals: tuple[str, ...]
    common_mistakes: tuple[str, ...]
    star_prompts: tuple[str, ...]


class QuestionDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    slot_index: int
    text: str
    category: QuestionCategory
    requirement_refs: tuple[str, ...] = ()
    competency_refs: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = ()
    follow_ups: tuple[FollowUpDraft, ...] = ()
    answer_guidance: AnswerGuidance | None = None


class GapProbeDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    requirement_id: str
    text: str


class ReverseQuestionDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    category: str
    text: str

    @property
    def known_category(self) -> bool:
        return self.category in REVERSE_CATEGORIES


class GenerationBundle(BaseModel):
    model_config = ConfigDict(frozen=True)

    questions: tuple[QuestionDraft, ...]
    gap_probes: tuple[GapProbeDraft, ...] = ()
    reverse_questions: tuple[ReverseQuestionDraft, ...] = ()


_INVALID = "The provider returned an invalid structured output."


def draft_from_llm(parsed: LLMProfileExtraction) -> ProfileExtractionDraft:
    """Translate the wire extraction into the domain draft, failing closed."""
    try:
        requirements = tuple(
            RequirementDraft(
                kind=req.kind,
                text=req.text,
                importance=req.importance,
                evidence_refs=tuple(req.evidence_refs),
            )
            for req in parsed.requirements
        )
        competencies = tuple(
            CompetencyDraft(name=comp.name, type=comp.type, evidence_refs=tuple(comp.evidence_refs))
            for comp in parsed.competencies
        )
        return ProfileExtractionDraft(
            normalized_title=parsed.normalized_title,
            industry=parsed.industry,
            seniority_inferred=parsed.seniority_inferred,
            seniority_reasoning_category=parsed.seniority_reasoning_category,
            seniority_basis=parsed.seniority_basis,
            requirements=requirements,
            competencies=competencies,
            ambiguities=tuple(parsed.ambiguities),
            interview_priorities=tuple(parsed.interview_priorities),
        )
    except ValueError as exc:  # unknown enum values from the provider
        raise InvalidProviderOutputError(_INVALID, details={"reason": str(exc)}) from exc


def bundle_from_llm(parsed: LLMGenerationBundle) -> GenerationBundle:
    """Translate the wire bundle into domain shapes, failing closed."""
    try:
        questions = tuple(
            QuestionDraft(
                slot_index=q.slot_index,
                text=q.text,
                category=QuestionCategory(q.category),
                requirement_refs=tuple(q.requirement_refs),
                competency_refs=tuple(q.competency_refs),
                evidence_refs=tuple(q.evidence_refs),
                follow_ups=tuple(
                    FollowUpDraft(kind=FollowUpKind(f.kind), text=f.text) for f in q.follow_ups
                ),
                answer_guidance=(
                    AnswerGuidance(
                        what_it_tests=q.answer_guidance.what_it_tests,
                        strong_answer_signals=tuple(q.answer_guidance.strong_answer_signals),
                        common_mistakes=tuple(q.answer_guidance.common_mistakes),
                        star_prompts=tuple(q.answer_guidance.star_prompts),
                    )
                    if q.answer_guidance is not None
                    else None
                ),
            )
            for q in parsed.questions
        )
        gap_probes = tuple(
            GapProbeDraft(requirement_id=g.requirement_id, text=g.text) for g in parsed.gap_probes
        )
        reverse = tuple(
            ReverseQuestionDraft(category=r.category, text=r.text) for r in parsed.reverse_questions
        )
    except ValueError as exc:  # unknown enum values from the provider
        raise InvalidProviderOutputError(_INVALID, details={"reason": str(exc)}) from exc
    return GenerationBundle(questions=questions, gap_probes=gap_probes, reverse_questions=reverse)
