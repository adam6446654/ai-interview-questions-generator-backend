"""Reverse Interview Generator: questions the candidate should ask *them*.

A good question set ends with leverage the candidate owns. Reverse
categories cover what an interviewee actually needs to evaluate the
role; the provider generates tailored questions in these categories,
and deterministic templates exist so the offline/test provider produces
real, role-specific output.
"""

REVERSE_CATEGORIES: tuple[str, ...] = (
    "role_expectations",
    "success_metrics",
    "decision_authority",
    "team_structure",
    "growth_path",
    "challenges",
    "tools_process",
    "working_style",
    "support_and_resources",
)

_TEMPLATES: dict[str, str] = {
    "role_expectations": (
        "What would you expect the person in this {role_title} role to accomplish"
        " in their first six months?"
    ),
    "success_metrics": "How is success measured for this {role_title} role after the first year?",
    "decision_authority": (
        "What decisions would this {role_title} role own outright, and which would be escalated?"
    ),
    "team_structure": (
        "How is the team this role joins currently structured,"
        " and where does it fit in the wider organization?"
    ),
    "growth_path": "Where have people who previously held this {role_title} role progressed to?",
    "challenges": (
        "What is the most difficult problem the team expects this {role_title} role"
        " to tackle first?"
    ),
    "tools_process": "What does the current tooling and delivery process look like for this team?",
    "working_style": "How does the team collaborate day to day, and how are priorities set?",
    "support_and_resources": (
        "What support (onboarding, mentoring, budget) would someone stepping"
        " into this role receive?"
    ),
}


def template_for(category: str, *, role_title: str) -> str:
    """Deterministic reverse question for a category (test provider/fallback)."""
    return _TEMPLATES[category].format(role_title=role_title)
