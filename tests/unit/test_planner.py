"""Coverage planner: slot allocation priority and custom requirements."""

from tests.testing_stubs import make_extraction, make_spans

from interview_generator.coverage.planner import build_plan
from interview_generator.profile.role_profile import materialize_profile
from interview_generator.profile.round_sense import plan_round
from interview_generator.schemas.enums import InterviewRound, Seniority


def _plan(question_count: int = 5, custom: tuple[str, ...] = ()):
    profile = materialize_profile(make_extraction(), make_spans(), fallback_seniority=Seniority.MID)
    round_plan = plan_round(InterviewRound.GENERAL, duration_minutes=45, seniority=Seniority.SENIOR)
    return profile, build_plan(
        profile, round_plan, question_count=question_count, custom_requirements=custom
    )


def test_slot_count_matches_request() -> None:
    _, plan = _plan(question_count=5)
    assert len(plan.slots) == 5
    assert [slot.index for slot in plan.slots] == [0, 1, 2, 3, 4]


def test_custom_requirements_get_first_slots() -> None:
    profile, plan = _plan(question_count=5, custom=("Probe distributed systems trade-offs.",))
    assert plan.slots[0].focus_id in {s.id for s in make_spans().spans if s.id.startswith("REQCTX")}
    assert plan.slots[0].tier == "custom_requirement"
    del profile


def test_must_have_beats_secondary_in_priority() -> None:
    _, plan = _plan(question_count=5)
    # With no custom requirements, the critical must-have takes the first slot.
    assert plan.focus_ids[0] == "REQ-001"


def test_out_of_scope_requirements_are_marked() -> None:
    profile, plan = _plan(question_count=5)
    for req_id in plan.out_of_scope_requirement_ids:
        assert req_id.startswith("REQ-")
    del profile


def test_expansion_covers_every_slot_with_a_category() -> None:
    _, plan = _plan(question_count=7)
    assert all(slot.category is not None for slot in plan.slots)
