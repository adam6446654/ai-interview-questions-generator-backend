"""Deterministic coverage planning: which focus each question slot targets.

The plan is computed entirely in code from the RoleProfile and the
RoundPlan, in the fixed priority order: custom requirements → must-haves
→ responsibilities → seniority-defining competencies → high-signal
(outcomes, tools) → secondary. The provider fills the plan; it never
invents one.
"""

from dataclasses import dataclass

from interview_generator.profile.role_profile import RoleProfile
from interview_generator.profile.round_sense import RoundPlan, requirement_in_round_scope
from interview_generator.schemas.enums import (
    CompetencyType,
    QuestionCategory,
    RequirementImportance,
    RequirementKind,
)

_TIER_CUSTOM = "custom_requirement"
_TIER_MUST_HAVE = "must_have"
_TIER_RESPONSIBILITY = "responsibility"
_TIER_SENIORITY = "seniority_defining"
_TIER_HIGH_SIGNAL = "high_signal"
_TIER_SECONDARY = "secondary"
_TIER_OPEN = "open"

_IMPORTANCE_RANK: dict[RequirementImportance, int] = {
    RequirementImportance.CRITICAL: 0,
    RequirementImportance.HIGH: 1,
    RequirementImportance.MEDIUM: 2,
    RequirementImportance.LOW: 3,
}

_KIND_RANK: dict[RequirementKind, int] = {
    RequirementKind.MUST_HAVE_SKILL: 0,
    RequirementKind.RESPONSIBILITY: 1,
    RequirementKind.OUTCOME: 2,
    RequirementKind.SHOULD_HAVE_SKILL: 3,
    RequirementKind.TOOL: 4,
}

_SENIORITY_DEFINING_TYPES: frozenset[CompetencyType] = frozenset(
    {CompetencyType.TECHNICAL, CompetencyType.DOMAIN, CompetencyType.LEADERSHIP}
)


@dataclass(frozen=True)
class PlanSlot:
    """One question slot: what it must probe and in which category."""

    index: int  # 0-based slot in the final question set
    tier: str
    focus_id: str | None  # REQ-xxx / COMP-xxx / REQCTX-xxx, or None for open
    category: QuestionCategory


@dataclass(frozen=True)
class CoveragePlan:
    slots: tuple[PlanSlot, ...]
    #: Requirement kinds out of scope for the round (mapped to not_applicable).
    out_of_scope_requirement_ids: tuple[str, ...]

    @property
    def focus_ids(self) -> tuple[str | None, ...]:
        return tuple(slot.focus_id for slot in self.slots)


def _expand_mix(mix: tuple[tuple[QuestionCategory, float], ...], n: int) -> list[QuestionCategory]:
    """Largest-remainder allocation of n slots across the mix, stable order."""
    raw = [(c, w * n) for c, w in mix]
    counts = [(c, int(v)) for c, v in raw]
    assigned = sum(c for _, c in counts)
    remainder = [(v - int(v), i, c) for i, (c, v) in enumerate(raw)]
    remainder.sort(key=lambda t: (-t[0], t[1]))
    extra: dict[int, int] = {}
    for i in range(n - assigned):
        extra[remainder[i % len(remainder)][1]] = extra.get(remainder[i % len(remainder)][1], 0) + 1
    expanded: list[QuestionCategory] = []
    for i, (c, base) in enumerate(counts):
        expanded.extend([c] * (base + extra.get(i, 0)))
    return expanded


def build_plan(
    profile: RoleProfile,
    round_plan: RoundPlan,
    *,
    question_count: int,
    custom_requirements: tuple[str, ...] = (),
) -> CoveragePlan:
    """Allocate question slots to focuses in fixed priority order."""
    out_of_scope = tuple(
        r.id
        for r in profile.requirements
        if not requirement_in_round_scope(round_plan.round, r.kind.value)
    )
    in_scope = [r for r in profile.requirements if r.id not in out_of_scope]

    must_haves = sorted(
        (r for r in in_scope if r.kind is RequirementKind.MUST_HAVE_SKILL),
        key=lambda r: (_IMPORTANCE_RANK[r.importance], r.id),
    )
    responsibilities = sorted(
        (r for r in in_scope if r.kind is RequirementKind.RESPONSIBILITY),
        key=lambda r: (_IMPORTANCE_RANK[r.importance], r.id),
    )
    seniority_defining = sorted(
        (c for c in profile.competencies if c.type in _SENIORITY_DEFINING_TYPES),
        key=lambda c: (c.type.value, c.id),
    )
    high_signal = sorted(
        (
            r
            for r in in_scope
            if r.kind in (RequirementKind.OUTCOME, RequirementKind.TOOL)
            and r.importance in (RequirementImportance.CRITICAL, RequirementImportance.HIGH)
        ),
        key=lambda r: (_IMPORTANCE_RANK[r.importance], r.id),
    )
    secondary = sorted(
        [
            r
            for r in in_scope
            if r not in must_haves and r not in responsibilities and r not in high_signal
        ]
        + [c for c in profile.competencies if c not in seniority_defining],
        key=lambda item: item.id,
    )

    focus_queue: list[tuple[str, str]] = []
    for i in range(1, len(custom_requirements) + 1):
        focus_queue.append((f"REQCTX-{i:03d}", _TIER_CUSTOM))
    focus_queue.extend((r.id, _TIER_MUST_HAVE) for r in must_haves)
    focus_queue.extend((r.id, _TIER_RESPONSIBILITY) for r in responsibilities)
    focus_queue.extend((c.id, _TIER_SENIORITY) for c in seniority_defining)
    focus_queue.extend((r.id, _TIER_HIGH_SIGNAL) for r in high_signal)
    focus_queue.extend((item.id, _TIER_SECONDARY) for item in secondary)

    categories = _expand_mix(round_plan.mix, question_count)
    slots: list[PlanSlot] = []
    for i in range(question_count):
        if i < len(focus_queue):
            focus_id, tier = focus_queue[i]
        else:
            focus_id, tier = None, _TIER_OPEN
        slots.append(PlanSlot(index=i, tier=tier, focus_id=focus_id, category=categories[i]))
    return CoveragePlan(slots=tuple(slots), out_of_scope_requirement_ids=out_of_scope)
