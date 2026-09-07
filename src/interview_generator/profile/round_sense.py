"""RoundSense: calibrate the question set to the interview round.

Each supported round carries a category mix and an answer-time budget.
The mix decides what the question set should be made of; the duration
decides how much fits. All of it is deterministic so the eval suite can
hold the provider to it.
"""

from dataclasses import dataclass

from interview_generator.profile.seniority import depth_for
from interview_generator.schemas.enums import InterviewRound, QuestionCategory, Seniority

SUPPORTED_DURATIONS: tuple[int, ...] = (15, 30, 45, 60, 90)

#: Estimated seconds a prepared candidate needs to answer well, by category.
_CATEGORY_ANSWER_SECONDS: dict[QuestionCategory, int] = {
    QuestionCategory.BEHAVIORAL: 150,
    QuestionCategory.TECHNICAL: 240,
    QuestionCategory.SITUATIONAL: 150,
    QuestionCategory.PROBLEM_SOLVING: 240,
    QuestionCategory.LEADERSHIP: 180,
    QuestionCategory.COLLABORATION: 120,
    QuestionCategory.COMMUNICATION: 90,
    QuestionCategory.CONFLICT: 150,
    QuestionCategory.EXECUTION: 150,
    QuestionCategory.OWNERSHIP: 150,
    QuestionCategory.DOMAIN: 150,
    QuestionCategory.SYSTEM_DESIGN: 900,
    QuestionCategory.CODING: 900,
    QuestionCategory.PRODUCT: 240,
    QuestionCategory.CASE: 900,
    QuestionCategory.PORTFOLIO: 300,
    QuestionCategory.STRATEGY: 300,
    QuestionCategory.CULTURE: 90,
    QuestionCategory.MOTIVATION: 90,
    QuestionCategory.ROLE_SPECIFIC: 150,
}

#: Share of the round duration that is actually Q&A time.
_FILL_RATIO = 0.8

_ROUND_MIXES: dict[InterviewRound, tuple[tuple[QuestionCategory, float], ...]] = {
    InterviewRound.GENERAL: (
        (QuestionCategory.BEHAVIORAL, 0.25),
        (QuestionCategory.TECHNICAL, 0.20),
        (QuestionCategory.SITUATIONAL, 0.15),
        (QuestionCategory.ROLE_SPECIFIC, 0.15),
        (QuestionCategory.COLLABORATION, 0.10),
        (QuestionCategory.MOTIVATION, 0.10),
        (QuestionCategory.OWNERSHIP, 0.05),
    ),
    InterviewRound.RECRUITER_SCREEN: (
        (QuestionCategory.MOTIVATION, 0.30),
        (QuestionCategory.CULTURE, 0.20),
        (QuestionCategory.ROLE_SPECIFIC, 0.20),
        (QuestionCategory.COMMUNICATION, 0.15),
        (QuestionCategory.EXECUTION, 0.15),
    ),
    InterviewRound.HIRING_MANAGER: (
        (QuestionCategory.ROLE_SPECIFIC, 0.25),
        (QuestionCategory.EXECUTION, 0.20),
        (QuestionCategory.OWNERSHIP, 0.20),
        (QuestionCategory.BEHAVIORAL, 0.15),
        (QuestionCategory.COLLABORATION, 0.10),
        (QuestionCategory.DOMAIN, 0.10),
    ),
    InterviewRound.BEHAVIORAL: (
        (QuestionCategory.BEHAVIORAL, 0.30),
        (QuestionCategory.CONFLICT, 0.15),
        (QuestionCategory.COLLABORATION, 0.15),
        (QuestionCategory.COMMUNICATION, 0.10),
        (QuestionCategory.OWNERSHIP, 0.15),
        (QuestionCategory.LEADERSHIP, 0.10),
        (QuestionCategory.CULTURE, 0.05),
    ),
    InterviewRound.TECHNICAL: (
        (QuestionCategory.TECHNICAL, 0.30),
        (QuestionCategory.PROBLEM_SOLVING, 0.20),
        (QuestionCategory.DOMAIN, 0.20),
        (QuestionCategory.ROLE_SPECIFIC, 0.15),
        (QuestionCategory.SYSTEM_DESIGN, 0.10),
        (QuestionCategory.EXECUTION, 0.05),
    ),
    InterviewRound.CODING: (
        (QuestionCategory.CODING, 0.45),
        (QuestionCategory.PROBLEM_SOLVING, 0.30),
        (QuestionCategory.TECHNICAL, 0.15),
        (QuestionCategory.COMMUNICATION, 0.10),
    ),
    InterviewRound.SYSTEM_DESIGN: (
        (QuestionCategory.SYSTEM_DESIGN, 0.40),
        (QuestionCategory.TECHNICAL, 0.20),
        (QuestionCategory.STRATEGY, 0.15),
        (QuestionCategory.PRODUCT, 0.10),
        (QuestionCategory.PROBLEM_SOLVING, 0.15),
    ),
    InterviewRound.PRODUCT: (
        (QuestionCategory.PRODUCT, 0.35),
        (QuestionCategory.STRATEGY, 0.20),
        (QuestionCategory.DOMAIN, 0.15),
        (QuestionCategory.COMMUNICATION, 0.15),
        (QuestionCategory.PROBLEM_SOLVING, 0.15),
    ),
    InterviewRound.CASE_STUDY: (
        (QuestionCategory.CASE, 0.35),
        (QuestionCategory.PROBLEM_SOLVING, 0.25),
        (QuestionCategory.STRATEGY, 0.20),
        (QuestionCategory.COMMUNICATION, 0.10),
        (QuestionCategory.DOMAIN, 0.10),
    ),
    InterviewRound.PORTFOLIO: (
        (QuestionCategory.PORTFOLIO, 0.40),
        (QuestionCategory.DOMAIN, 0.25),
        (QuestionCategory.COLLABORATION, 0.15),
        (QuestionCategory.COMMUNICATION, 0.10),
        (QuestionCategory.TECHNICAL, 0.10),
    ),
    InterviewRound.CROSS_FUNCTIONAL: (
        (QuestionCategory.COLLABORATION, 0.30),
        (QuestionCategory.COMMUNICATION, 0.20),
        (QuestionCategory.CONFLICT, 0.20),
        (QuestionCategory.EXECUTION, 0.15),
        (QuestionCategory.ROLE_SPECIFIC, 0.15),
    ),
    InterviewRound.LEADERSHIP: (
        (QuestionCategory.LEADERSHIP, 0.35),
        (QuestionCategory.STRATEGY, 0.20),
        (QuestionCategory.CONFLICT, 0.15),
        (QuestionCategory.CULTURE, 0.10),
        (QuestionCategory.EXECUTION, 0.10),
        (QuestionCategory.COMMUNICATION, 0.10),
    ),
    InterviewRound.CULTURE: (
        (QuestionCategory.CULTURE, 0.35),
        (QuestionCategory.MOTIVATION, 0.25),
        (QuestionCategory.COMMUNICATION, 0.20),
        (QuestionCategory.COLLABORATION, 0.20),
    ),
    InterviewRound.EXECUTIVE: (
        (QuestionCategory.STRATEGY, 0.30),
        (QuestionCategory.LEADERSHIP, 0.25),
        (QuestionCategory.PRODUCT, 0.15),
        (QuestionCategory.COMMUNICATION, 0.15),
        (QuestionCategory.CULTURE, 0.15),
    ),
    InterviewRound.FINAL_ROUND: (
        (QuestionCategory.MOTIVATION, 0.25),
        (QuestionCategory.CULTURE, 0.20),
        (QuestionCategory.STRATEGY, 0.15),
        (QuestionCategory.BEHAVIORAL, 0.20),
        (QuestionCategory.ROLE_SPECIFIC, 0.10),
        (QuestionCategory.COMMUNICATION, 0.10),
    ),
}

#: Rounds whose focus narrows which requirements are in scope; any
#: requirement kind not listed for the round is planned as not_applicable.
_ROUND_FOCUS_KINDS: dict[InterviewRound, frozenset[str]] = {
    InterviewRound.CODING: frozenset({"must_have_skill", "tool"}),
    InterviewRound.SYSTEM_DESIGN: frozenset({"must_have_skill", "responsibility"}),
    InterviewRound.PORTFOLIO: frozenset({"must_have_skill", "outcome"}),
    InterviewRound.CASE_STUDY: frozenset({"must_have_skill", "responsibility", "outcome"}),
    InterviewRound.EXECUTIVE: frozenset({"responsibility", "outcome", "should_have_skill"}),
}


def clamp_duration(minutes: int) -> int:
    """Nearest supported duration."""
    return min(SUPPORTED_DURATIONS, key=lambda d: (abs(d - minutes), d))


def estimated_answer_seconds(category: QuestionCategory) -> int:
    return _CATEGORY_ANSWER_SECONDS[category]


@dataclass(frozen=True)
class RoundPlan:
    """Deterministic shape of the interview this request targets."""

    round: InterviewRound
    duration_minutes: int
    mix: tuple[tuple[QuestionCategory, float], ...]
    avg_answer_seconds: int
    recommended_question_count: int

    @property
    def categories(self) -> tuple[QuestionCategory, ...]:
        return tuple(category for category, _ in self.mix)


def plan_round(
    interview_round: InterviewRound,
    *,
    duration_minutes: int,
    seniority: Seniority,
) -> RoundPlan:
    """Build the round plan: mix filtered by seniority, normalized."""
    duration = clamp_duration(duration_minutes)
    depth = depth_for(seniority)
    excluded = set(depth.excluded_categories)
    raw_mix = _ROUND_MIXES[interview_round]
    filtered = [(c, w) for c, w in raw_mix if c not in excluded]
    if not filtered:  # degenerate config; keep the round's top category
        filtered = [raw_mix[0][:2]]
    total = sum(w for _, w in filtered)
    mix = tuple((c, w / total) for c, w in filtered)
    avg = sum(estimated_answer_seconds(c) * w for c, w in mix)
    recommended = max(1, round(duration * 60 * _FILL_RATIO / avg))
    return RoundPlan(
        round=interview_round,
        duration_minutes=duration,
        mix=mix,
        avg_answer_seconds=round(avg),
        recommended_question_count=recommended,
    )


def requirement_in_round_scope(interview_round: InterviewRound, requirement_kind: str) -> bool:
    """False when the round's focus excludes this requirement kind."""
    focus = _ROUND_FOCUS_KINDS.get(interview_round)
    return focus is None or requirement_kind in focus
