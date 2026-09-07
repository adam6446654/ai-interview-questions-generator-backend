"""TestProvider: deterministic, grounded, pipeline-exercising test double."""

from tests.testing_stubs import make_generation_request, make_spans

from interview_generator.providers.base import ProviderProfileRequest
from interview_generator.providers.test_provider import TestProvider
from interview_generator.reverse import REVERSE_CATEGORIES
from interview_generator.schemas.enums import MatchLevel


def _profile_request() -> ProviderProfileRequest:
    return ProviderProfileRequest(
        role_title="Senior Backend Engineer",
        seniority_request="auto",
        audience="candidate_prep",
        language="en",
        spans=make_spans(),
    )


async def test_extraction_is_deterministic_and_titled() -> None:
    provider = TestProvider()
    first = await provider.extract_profile(_profile_request())
    second = await provider.extract_profile(_profile_request())
    assert first.draft == second.draft
    assert first.draft.normalized_title == "Senior Backend Engineer"
    assert first.draft.seniority_inferred is not None
    assert first.provider == "test"


async def test_extraction_guards_against_injection_in_spans() -> None:
    provider = TestProvider()
    result = await provider.extract_profile(_profile_request())
    # Every requirement must cite a real JD span; nothing is invented.
    jd_ids = {span.id for span in make_spans().spans}
    assert all(set(req.evidence_refs) <= jd_ids and req.text for req in result.draft.requirements)


async def test_generation_matches_plan_slots() -> None:
    provider = TestProvider()
    request = make_generation_request()
    result = await provider.generate(request)

    slots = sorted(slot.index for slot in request.plan.slots)
    assert [q.slot_index for q in result.bundle.questions] == slots
    profile_ids = {req.id for req in request.profile.requirements} | {
        comp.id for comp in request.profile.competencies
    }
    span_ids = {span.id for span in request.spans.spans}
    for question in result.bundle.questions:
        assert question.text.strip()
        assert set(question.requirement_refs) <= profile_ids
        assert set(question.competency_refs) <= profile_ids
        assert set(question.evidence_refs) <= span_ids
        assert len(question.follow_ups) <= request.follow_ups_max
        assert question.answer_guidance is not None


async def test_gap_probes_only_for_resume_gaps() -> None:
    provider = TestProvider()
    request = make_generation_request()
    result = await provider.generate(request)

    gap_map = dict(request.gap_analyses)
    expected = {
        req_id for req_id, analysis in gap_map.items() if analysis.match is MatchLevel.RESUME_GAP
    }
    delivered = {probe.requirement_id for probe in result.bundle.gap_probes}
    assert delivered == expected
    for probe in result.bundle.gap_probes:
        assert gap_map[probe.requirement_id].missing_skills  # honest, specific text


async def test_reverse_questions_come_from_known_categories() -> None:
    provider = TestProvider()
    result = await provider.generate(make_generation_request(question_count=8))

    assert 0 < len(result.bundle.reverse_questions) <= 3
    for question in result.bundle.reverse_questions:
        assert question.category in REVERSE_CATEGORIES
        assert question.text.strip()


async def test_generation_is_fully_deterministic() -> None:
    provider = TestProvider()
    request = make_generation_request()
    first = await provider.generate(request)
    second = await provider.generate(request)
    assert first == second
