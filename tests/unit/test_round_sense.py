"""RoundSense: duration calibration and per-seniority category mix."""

from interview_generator.profile.round_sense import (
    SUPPORTED_DURATIONS,
    clamp_duration,
    estimated_answer_seconds,
    plan_round,
    requirement_in_round_scope,
)
from interview_generator.schemas.enums import (
    InterviewRound,
    QuestionCategory,
    RequirementKind,
    Seniority,
)


def test_supported_durations_are_exact() -> None:
    assert set(SUPPORTED_DURATIONS) == {15, 30, 45, 60, 90}


def test_clamp_duration_snaps_to_nearest_supported() -> None:
    for supported in SUPPORTED_DURATIONS:
        assert clamp_duration(supported) == supported
    assert clamp_duration(1) in SUPPORTED_DURATIONS
    assert clamp_duration(600) in SUPPORTED_DURATIONS


def test_answer_seconds_differ_by_category() -> None:
    assert estimated_answer_seconds(QuestionCategory.CODING) >= estimated_answer_seconds(
        QuestionCategory.BEHAVIORAL
    )
    assert estimated_answer_seconds(QuestionCategory.MOTIVATION) <= estimated_answer_seconds(
        QuestionCategory.SYSTEM_DESIGN
    )


def test_plan_round_mix_is_normalized_and_recommended_scales() -> None:
    plan_30 = plan_round(InterviewRound.TECHNICAL, duration_minutes=30, seniority=Seniority.SENIOR)
    plan_90 = plan_round(InterviewRound.TECHNICAL, duration_minutes=90, seniority=Seniority.SENIOR)
    assert plan_30.duration_minutes == 30
    total = sum(weight for _, weight in plan_30.mix)
    assert 0.99 <= total <= 1.01
    assert plan_90.recommended_question_count >= plan_30.recommended_question_count
    assert plan_30.avg_answer_seconds > 0
    assert len(plan_30.categories) > 0


def test_junior_mix_excludes_leadership_and_strategy() -> None:
    plan = plan_round(InterviewRound.GENERAL, duration_minutes=30, seniority=Seniority.JUNIOR)
    assert QuestionCategory.LEADERSHIP not in plan.categories
    assert QuestionCategory.STRATEGY not in plan.categories


def test_intern_mix_excludes_system_design() -> None:
    plan = plan_round(InterviewRound.GENERAL, duration_minutes=30, seniority=Seniority.INTERN)
    assert QuestionCategory.SYSTEM_DESIGN not in plan.categories


def test_round_scope_filters_requirement_kinds() -> None:
    # Rounds without a focus kind map keep everything in scope.
    assert requirement_in_round_scope(InterviewRound.GENERAL, RequirementKind.TOOL.value)
    assert requirement_in_round_scope(
        InterviewRound.BEHAVIORAL, RequirementKind.MUST_HAVE_SKILL.value
    )
    # Coding rounds screen skills and tools, not responsibilities.
    assert requirement_in_round_scope(InterviewRound.CODING, RequirementKind.TOOL.value)
    assert not requirement_in_round_scope(
        InterviewRound.CODING, RequirementKind.RESPONSIBILITY.value
    )
