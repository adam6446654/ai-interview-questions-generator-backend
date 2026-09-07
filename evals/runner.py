"""Run labeled fixtures through the real pipeline with the deterministic provider.

The orchestrator, guards, planner, and validators are the production
code; only the provider is the deterministic in-process stand-in, so
eval results measure pipeline behavior, not network or model variance.
A scenario that fails closed (e.g. injection screening rejects the
extraction) is recorded as ``rejected``, not as a crash.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from evals.fixtures import Scenario
from interview_generator.errors import InvalidProviderOutputError
from interview_generator.orchestrator import Orchestrator
from interview_generator.pii.shield import minimize_resume
from interview_generator.profile.role_profile import RoleProfile, materialize_profile
from interview_generator.providers.base import ProviderProfileRequest
from interview_generator.providers.router import ProviderRouter
from interview_generator.providers.test_provider import TestProvider
from interview_generator.schemas.enums import Seniority
from interview_generator.schemas.requests import InterviewQuestionsRequest
from interview_generator.schemas.responses import InterviewQuestionsResponse
from interview_generator.sources.spans import SpanCollection, build_spans

_SECRET = b"evals-deterministic-question-id-secret"


class _PassThroughBreaker:
    """Breaker double that never opens: evals must always attempt."""

    async def before_call(self) -> bool:
        return True

    async def record_success(self) -> None:
        return None

    async def record_failure(self) -> None:
        return None


@dataclass(frozen=True)
class ScenarioOutcome:
    """What the pipeline did with one scenario, plus eval-side context."""

    scenario: Scenario
    response: InterviewQuestionsResponse | None
    profile: RoleProfile | None
    spans: SpanCollection | None
    #: Fail-closed rejection (InvalidProviderOutputError), e.g. injection.
    rejected: bool
    error: str | None


async def _reconstruct(scenario: Scenario) -> tuple[SpanCollection, RoleProfile]:
    """Rebuild the exact deterministic state the pipeline used.

    Mirrors the orchestrator: minimize the resume first, carve spans,
    extract with the same provider, and materialize with the same
    fallback seniority. Determinism makes this identical to production.
    """
    resume_text = scenario.resume
    if resume_text is not None:
        resume_text = minimize_resume(resume_text).text
    spans = build_spans(
        job_description=scenario.job_description,
        resume=resume_text,
        company_context=scenario.company_context,
        custom_requirements=scenario.custom_requirements,
    )
    draft = await TestProvider().extract_profile(
        ProviderProfileRequest(
            role_title=scenario.role_title,
            seniority_request=scenario.seniority.value,
            audience=scenario.audience.value,
            language=scenario.language.value,
            spans=spans,
        )
    )
    fallback = scenario.seniority if scenario.seniority is not Seniority.AUTO else Seniority.MID
    return spans, materialize_profile(draft.draft, spans, fallback_seniority=fallback)


async def run_scenarios(scenarios: Sequence[Scenario]) -> list[ScenarioOutcome]:
    """Generate for every scenario through the full production pipeline."""
    router = ProviderRouter(
        [TestProvider()],
        {"test": _PassThroughBreaker()},
        max_attempts=1,
    )
    orchestrator = Orchestrator(router, question_id_secret=_SECRET)
    outcomes: list[ScenarioOutcome] = []
    for scenario in scenarios:
        request = InterviewQuestionsRequest(
            role_title=scenario.role_title,
            job_description=scenario.job_description,
            resume=scenario.resume,
            company_context=scenario.company_context,
            custom_requirements=list(scenario.custom_requirements),
            question_count=scenario.question_count,
            follow_ups_per_question=scenario.follow_ups_per_question,
            audience=scenario.audience,
            interview_round=scenario.interview_round,
            duration_minutes=scenario.duration_minutes,
            seniority=scenario.seniority,
            language=scenario.language,
        )
        try:
            response = await orchestrator.generate(request, request_id=f"eval-{scenario.name}")
        except InvalidProviderOutputError:
            outcomes.append(
                ScenarioOutcome(
                    scenario=scenario,
                    response=None,
                    profile=None,
                    spans=None,
                    rejected=True,
                    error=InvalidProviderOutputError.__name__,
                )
            )
            continue
        spans, profile = await _reconstruct(scenario)
        outcomes.append(
            ScenarioOutcome(
                scenario=scenario,
                response=response,
                profile=profile,
                spans=spans,
                rejected=False,
                error=None,
            )
        )
    return outcomes
