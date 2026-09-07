"""Opt-in live provider smoke tests.

Run only with credentials and an explicit marker selection::

    uv run pytest -m live

Without credentials every test here is skipped with an explicit reason;
no network call is ever attempted from CI or the default test run.
"""

import os

import pytest

from interview_generator.config import get_settings
from interview_generator.coverage.planner import build_plan
from interview_generator.gapprobe import classify_requirement
from interview_generator.profile.role_profile import materialize_profile
from interview_generator.profile.round_sense import plan_round
from interview_generator.providers.base import (
    InterviewProvider,
    ProviderGenerationRequest,
    ProviderProfileRequest,
)
from interview_generator.providers.gemini_provider import GeminiProvider
from interview_generator.providers.openai_provider import OpenAIProvider
from interview_generator.providers.router import ProviderRouter
from interview_generator.reverse import REVERSE_CATEGORIES
from interview_generator.schemas.enums import InterviewRound, Seniority
from interview_generator.schemas.requests import InterviewQuestionsRequest
from interview_generator.sources.spans import SpanCollection

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        not (os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY")),
        reason="Live provider smoke tests not executed because credentials were not available.",
    ),
]

_TIMEOUT_SECONDS = 45.0
_QUESTION_COUNT = 3

_REQUEST = InterviewQuestionsRequest(
    role_title="Backend Engineer",
    job_description=(
        "We are hiring a backend engineer to design and operate REST APIs in "
        "Python. You will own Postgres schemas, improve query performance, and "
        "take part in an on-call rotation."
    ),
    question_count=_QUESTION_COUNT,
)


def _router() -> ProviderRouter:
    settings = get_settings()
    providers: list[InterviewProvider] = []
    if os.getenv("OPENAI_API_KEY"):
        providers.append(
            OpenAIProvider(
                api_key=os.environ["OPENAI_API_KEY"],
                model=settings.openai_model,
                timeout_seconds=_TIMEOUT_SECONDS,
            )
        )
    if os.getenv("GEMINI_API_KEY"):
        providers.append(
            GeminiProvider(
                api_key=os.environ["GEMINI_API_KEY"],
                model=settings.gemini_model,
                timeout_seconds=_TIMEOUT_SECONDS,
            )
        )
    return ProviderRouter(providers, {p.name: _PassThrough() for p in providers}, max_attempts=2)


def _profile_request() -> ProviderProfileRequest:
    return ProviderProfileRequest(
        role_title=_REQUEST.role_title,
        seniority_request="auto",
        audience="candidate_prep",
        language="en",
        spans=SpanCollection(spans=()),
    )


class _PassThrough:
    """Breaker double that never opens: a smoke test must always attempt."""

    async def before_call(self) -> bool:
        return True

    async def record_success(self) -> None:
        return None

    async def record_failure(self) -> None:
        return None


async def test_live_profile_extraction() -> None:
    result = await _router().extract_profile(_profile_request())
    assert result.draft.normalized_title.strip()
    assert result.draft.requirements, "live extraction produced no requirements"


async def test_live_generation_end_to_end() -> None:
    """Extract live, then generate live through the same pipeline wiring."""
    router = _router()
    profile_result = await router.extract_profile(_profile_request())

    spans = SpanCollection(spans=())
    profile = materialize_profile(profile_result.draft, spans, fallback_seniority=Seniority.MID)
    round_plan = plan_round(
        InterviewRound.GENERAL, duration_minutes=45, seniority=profile.seniority
    )
    plan = build_plan(profile, round_plan, question_count=_QUESTION_COUNT)
    gap_analyses = tuple(
        (req.id, classify_requirement(req.text, "")) for req in profile.requirements
    )
    generation_request = ProviderGenerationRequest(
        role_title=_REQUEST.role_title,
        profile=profile,
        plan=plan,
        round_plan=round_plan,
        spans=spans,
        audience="candidate_prep",
        question_count=_QUESTION_COUNT,
        follow_ups_max=2,
        gap_analyses=gap_analyses,
        has_company_context=False,
        language="en",
        reverse_categories=REVERSE_CATEGORIES[:5],
    )

    result = await router.generate(generation_request)
    assert result.bundle.questions, "live generation produced no questions"
    for question in result.bundle.questions:
        assert question.text.strip()
        for follow_up in question.follow_ups:
            assert follow_up.text.strip()
