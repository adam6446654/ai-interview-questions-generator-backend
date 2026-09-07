"""Reusable fakes and deterministic builders shared across test suites.

``FakeRouter`` implements the orchestrator's router protocol with scripted
outcomes; the ``make_*`` builders produce schema-valid extraction drafts
and generation bundles wired to the canonical sample spans.
"""

from typing import Any, cast

from interview_generator.profile.role_profile import (
    CompetencyDraft,
    ProfileExtractionDraft,
    RequirementDraft,
)
from interview_generator.providers.base import (
    ProviderGenerationRequest,
    ProviderGenerationResult,
    ProviderProfileRequest,
    ProviderProfileResult,
)
from interview_generator.providers.schemas import (
    FollowUpDraft,
    GapProbeDraft,
    GenerationBundle,
    QuestionDraft,
    ReverseQuestionDraft,
)
from interview_generator.schemas.enums import (
    CompetencyType,
    FollowUpKind,
    Provenance,
    QuestionCategory,
    RequirementImportance,
    RequirementKind,
    Seniority,
)
from interview_generator.sources.spans import SpanCollection, build_spans

SAMPLE_JD = (
    "We are hiring a senior backend engineer for the payments team. "
    "You will design scalable APIs in Python and PostgreSQL. "
    "You will own the on-call rotation for the platform. "
    "Must have 5+ years of Python experience and deep database knowledge."
)
SAMPLE_RESUME = (
    "Six years of Python experience building FastAPI services. "
    "Reduced p99 latency by 40 percent and led a team of three engineers."
)
SAMPLE_COMPANY = "Acme Corp builds payment infrastructure. Founded in 2015 in Berlin."
SAMPLE_CUSTOM = ("Probe distributed systems trade-offs.",)


def make_spans() -> SpanCollection:
    return build_spans(
        job_description=SAMPLE_JD,
        resume=SAMPLE_RESUME,
        company_context=SAMPLE_COMPANY,
        custom_requirements=SAMPLE_CUSTOM,
    )


def make_profile_request(**overrides: Any) -> ProviderProfileRequest:
    """A real, honestly-typed profile request (provider doubles ignore it)."""
    kwargs: dict[str, Any] = {
        "role_title": "Senior Backend Engineer",
        "seniority_request": "auto",
        "audience": "candidate_prep",
        "language": "en",
        "spans": make_spans(),
    }
    kwargs.update(overrides)
    return ProviderProfileRequest(**kwargs)


def make_extraction(spans: SpanCollection | None = None) -> ProfileExtractionDraft:
    spans = spans or make_spans()
    jd_ids = spans.ids_of_kind(Provenance.JOB_DESCRIPTION)
    return ProfileExtractionDraft(
        normalized_title="Senior Backend Engineer",
        industry="fintech",
        seniority_inferred=Seniority.SENIOR,
        seniority_reasoning_category="title_convention",
        seniority_basis="The title explicitly says senior.",
        requirements=(
            RequirementDraft(
                kind=RequirementKind.MUST_HAVE_SKILL,
                text="Must have 5+ years of Python experience",
                importance=RequirementImportance.CRITICAL,
                evidence_refs=(jd_ids[0],),
            ),
            RequirementDraft(
                kind=RequirementKind.RESPONSIBILITY,
                text="You will design scalable APIs",
                importance=RequirementImportance.HIGH,
                evidence_refs=(jd_ids[1],),
            ),
            RequirementDraft(
                kind=RequirementKind.TOOL,
                text="Deep PostgreSQL knowledge",
                importance=RequirementImportance.MEDIUM,
                evidence_refs=(jd_ids[1],),
            ),
        ),
        competencies=(
            CompetencyDraft(
                name="System design depth",
                type=CompetencyType.TECHNICAL,
                evidence_refs=(jd_ids[1],),
            ),
            CompetencyDraft(
                name="Communication",
                type=CompetencyType.BEHAVIORAL,
                evidence_refs=(),
            ),
        ),
    )


def make_profile_result(
    draft: ProfileExtractionDraft | None = None,
    spans: SpanCollection | None = None,
    *,
    provider: str = "fake",
) -> ProviderProfileResult:
    return ProviderProfileResult(
        provider=provider,
        model=f"{provider}-model-1",
        draft=draft or make_extraction(spans),
    )


def default_follow_ups() -> tuple[FollowUpDraft, ...]:
    return (
        FollowUpDraft(
            kind=FollowUpKind.CLARIFY,
            text="When you say the required skills, which parts did you use most?",
        ),
        FollowUpDraft(
            kind=FollowUpKind.DEEPEN,
            text="What trade-offs did you weigh in that work, and why?",
        ),
    )


def make_bundle(
    *,
    slot_count: int = 3,
    requirement_refs: tuple[str, ...] = ("REQ-001",),
    competency_refs: tuple[str, ...] = (),
    evidence_refs: tuple[str, ...] = ("JD-001",),
    follow_ups: tuple[FollowUpDraft, ...] | None = None,
    gap_probes: tuple[GapProbeDraft, ...] = (),
    reverse_count: int = 1,
    text_prefix: str = "Walk me through your experience with the required systems",
) -> GenerationBundle:
    follow_ups = default_follow_ups() if follow_ups is None else follow_ups
    questions = tuple(
        QuestionDraft(
            slot_index=index,
            text=f"{text_prefix} ({index})?",
            category=QuestionCategory.TECHNICAL if index % 2 == 0 else QuestionCategory.BEHAVIORAL,
            requirement_refs=requirement_refs,
            competency_refs=competency_refs,
            evidence_refs=evidence_refs,
            follow_ups=follow_ups,
            answer_guidance=None,
        )
        for index in range(slot_count)
    )
    reverse = tuple(
        ReverseQuestionDraft(category="role_expectations", text="What does success look like?")
        for _ in range(reverse_count)
    )
    return GenerationBundle(questions=questions, gap_probes=gap_probes, reverse_questions=reverse)


def make_generation_result(
    bundle: GenerationBundle | None = None,
    *,
    slot_count: int = 3,
    provider: str = "fake",
) -> ProviderGenerationResult:
    return ProviderGenerationResult(
        provider=provider,
        model=f"{provider}-model-1",
        bundle=bundle or make_bundle(slot_count=slot_count),
    )


def make_generation_request(**overrides: Any) -> ProviderGenerationRequest:
    """A real generation request built through the production pipeline steps."""
    from interview_generator.coverage.planner import build_plan
    from interview_generator.gapprobe import classify_requirement
    from interview_generator.profile.role_profile import materialize_profile
    from interview_generator.profile.round_sense import plan_round
    from interview_generator.reverse import REVERSE_CATEGORIES
    from interview_generator.schemas.enums import InterviewRound

    spans = make_spans()
    profile = materialize_profile(make_extraction(spans), spans, fallback_seniority=Seniority.MID)
    round_plan = plan_round(
        InterviewRound.GENERAL, duration_minutes=45, seniority=profile.seniority
    )
    plan = build_plan(profile, round_plan, question_count=3, custom_requirements=SAMPLE_CUSTOM)
    gap_analyses = tuple(
        (req.id, classify_requirement(req.text, SAMPLE_RESUME)) for req in profile.requirements
    )
    kwargs: dict[str, Any] = {
        "role_title": "Senior Backend Engineer",
        "profile": profile,
        "plan": plan,
        "round_plan": round_plan,
        "spans": spans,
        "audience": "candidate_prep",
        "question_count": 3,
        "follow_ups_max": 2,
        "gap_analyses": gap_analyses,
        "has_company_context": True,
        "language": "en",
        "reverse_categories": REVERSE_CATEGORIES[:5],
    }
    kwargs.update(overrides)
    return ProviderGenerationRequest(**kwargs)


class FakeRouter:
    """Scripted router double: records calls, pops queued outcomes.

    The last queued generation outcome repeats, so a single-entry queue
    serves any number of calls; multi-entry queues model the repair retry.
    """

    def __init__(
        self,
        extraction_outcome: Any,
        generation_outcomes: list[Any],
    ) -> None:
        self.extraction_outcome = extraction_outcome
        self._generation_outcomes = list(generation_outcomes)
        self.profile_calls: list[ProviderProfileRequest] = []
        self.generation_calls: list[ProviderGenerationRequest] = []

    async def extract_profile(self, request: ProviderProfileRequest) -> ProviderProfileResult:
        self.profile_calls.append(request)
        if isinstance(self.extraction_outcome, Exception):
            raise self.extraction_outcome
        return cast(ProviderProfileResult, self.extraction_outcome)

    async def generate(self, request: ProviderGenerationRequest) -> ProviderGenerationResult:
        self.generation_calls.append(request)
        outcome = (
            self._generation_outcomes.pop(0)
            if len(self._generation_outcomes) > 1
            else self._generation_outcomes[0]
        )
        if isinstance(outcome, Exception):
            raise outcome
        return cast(ProviderGenerationResult, outcome)
