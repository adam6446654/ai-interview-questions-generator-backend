"""Seniority Ladder: deterministic question-depth calibration.

Depth is a *planning* concern: the ladder decides which kinds of
cognitive demands a question set should carry for the resolved
seniority, which the generation prompt must follow and the eval suite
checks. It never merely prepends "advanced" to questions.
"""

from dataclasses import dataclass

from interview_generator.schemas.enums import QuestionCategory, Seniority


@dataclass(frozen=True)
class SeniorityDepth:
    seniority: Seniority
    #: Cognitive demands the question set should exercise.
    depth_markers: tuple[str, ...]
    #: Categories inappropriate at this level (removed from the mix).
    excluded_categories: tuple[QuestionCategory, ...] = ()


_IC_LADDER: dict[Seniority, SeniorityDepth] = {
    Seniority.INTERN: SeniorityDepth(
        Seniority.INTERN,
        ("guided_learning", "basic_implementation", "curiosity"),
        (QuestionCategory.LEADERSHIP, QuestionCategory.STRATEGY, QuestionCategory.SYSTEM_DESIGN),
    ),
    Seniority.JUNIOR: SeniorityDepth(
        Seniority.JUNIOR,
        ("implementation", "learning_process", "asking_for_help"),
        (QuestionCategory.LEADERSHIP, QuestionCategory.STRATEGY),
    ),
    Seniority.MID: SeniorityDepth(
        Seniority.MID,
        ("implementation", "trade_offs", "ownership_of_deliverables"),
    ),
    Seniority.SENIOR: SeniorityDepth(
        Seniority.SENIOR,
        ("trade_off_justification", "mentorship", "end_to_end_ownership", "production_judgment"),
        (),
    ),
    Seniority.STAFF: SeniorityDepth(
        Seniority.STAFF,
        (
            "cross_team_standards",
            "migration_strategy",
            "technical_direction",
            "influence_without_authority",
        ),
    ),
    Seniority.PRINCIPAL: SeniorityDepth(
        Seniority.PRINCIPAL,
        (
            "org_wide_technical_strategy",
            "multi_year_direction",
            "standards_across_teams",
            "executive_communication",
        ),
    ),
    Seniority.LEAD: SeniorityDepth(
        Seniority.LEAD,
        ("technical_leadership", "standards", "coaching_engineers", "delivery_ownership"),
    ),
}

_MGMT_LADDER: dict[Seniority, SeniorityDepth] = {
    Seniority.MANAGER: SeniorityDepth(
        Seniority.MANAGER,
        ("team_delivery", "hiring_and_coaching", "execution_process", "stakeholder_management"),
        (QuestionCategory.CODING,),
    ),
    Seniority.SENIOR_MANAGER: SeniorityDepth(
        Seniority.SENIOR_MANAGER,
        ("multi_team_delivery", "org_process", "talent_development", "cross_stakeholder_alignment"),
        (QuestionCategory.CODING,),
    ),
    Seniority.DIRECTOR: SeniorityDepth(
        Seniority.DIRECTOR,
        ("org_strategy", "budget_and_headcount", "org_design", "executive_reporting"),
        (QuestionCategory.CODING, QuestionCategory.SYSTEM_DESIGN),
    ),
    Seniority.VP: SeniorityDepth(
        Seniority.VP,
        ("business_alignment", "org_transformation", "leadership_at_scale"),
        (QuestionCategory.CODING, QuestionCategory.SYSTEM_DESIGN),
    ),
    Seniority.EXECUTIVE: SeniorityDepth(
        Seniority.EXECUTIVE,
        ("company_level_strategy", "p_and_l_ownership", "vision_and_culture"),
        (QuestionCategory.CODING, QuestionCategory.SYSTEM_DESIGN),
    ),
}

_LADDER: dict[Seniority, SeniorityDepth] = {**_IC_LADDER, **_MGMT_LADDER}

_MANAGEMENT_LEVELS = frozenset(
    {
        Seniority.MANAGER,
        Seniority.SENIOR_MANAGER,
        Seniority.DIRECTOR,
        Seniority.VP,
        Seniority.EXECUTIVE,
    }
)


def depth_for(seniority: Seniority) -> SeniorityDepth:
    """Depth profile for a resolved seniority (mid is the fallback)."""
    return _LADDER.get(seniority) or _LADDER[Seniority.MID]


def is_management(seniority: Seniority) -> bool:
    return seniority in _MANAGEMENT_LEVELS


SENIORITY_ORDER: tuple[Seniority, ...] = (
    Seniority.INTERN,
    Seniority.JUNIOR,
    Seniority.MID,
    Seniority.SENIOR,
    Seniority.STAFF,
    Seniority.PRINCIPAL,
    Seniority.LEAD,
    Seniority.MANAGER,
    Seniority.SENIOR_MANAGER,
    Seniority.DIRECTOR,
    Seniority.VP,
    Seniority.EXECUTIVE,
)
