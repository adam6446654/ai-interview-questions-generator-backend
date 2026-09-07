"""Coverage Map: which requirements and competencies the questions hit.

Statuses are computed from the generated questions' own requirement and
evidence references — never asserted by the provider. A question set
that claims coverage is checked here, and the gap summary is honest
about what was left out.
"""

from pydantic import BaseModel, ConfigDict

from interview_generator.profile.role_profile import Competency, Requirement
from interview_generator.schemas.enums import CoverageStatus


class RequirementCoverage(BaseModel):
    model_config = ConfigDict(frozen=True)

    requirement_id: str
    status: CoverageStatus
    question_ids: tuple[str, ...] = ()


class CompetencyCoverage(BaseModel):
    model_config = ConfigDict(frozen=True)

    competency_id: str
    status: CoverageStatus
    question_ids: tuple[str, ...] = ()


class CoverageMap(BaseModel):
    model_config = ConfigDict(frozen=True)

    requirements: tuple[RequirementCoverage, ...] = ()
    competencies: tuple[CompetencyCoverage, ...] = ()

    @property
    def applicable_requirement_count(self) -> int:
        return sum(1 for r in self.requirements if r.status is not CoverageStatus.NOT_APPLICABLE)

    @property
    def covered_requirement_count(self) -> int:
        return sum(
            1
            for r in self.requirements
            if r.status in (CoverageStatus.COVERED, CoverageStatus.PARTIALLY_COVERED)
        )

    @property
    def coverage_rate(self) -> float:
        """Share of applicable requirements at least partially covered."""
        total = self.applicable_requirement_count
        if total == 0:
            return 0.0
        return round(self.covered_requirement_count / total, 3)

    @property
    def uncovered_requirement_ids(self) -> tuple[str, ...]:
        return tuple(
            r.requirement_id for r in self.requirements if r.status is CoverageStatus.UNCOVERED
        )


class CoverageQuestion(BaseModel):
    """Minimal view of a generated question the map needs."""

    model_config = ConfigDict(frozen=True)

    question_id: str
    requirement_refs: tuple[str, ...] = ()
    competency_refs: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = ()


def build_coverage_map(
    *,
    requirements: tuple[Requirement, ...],
    competencies: tuple[Competency, ...],
    questions: tuple[CoverageQuestion, ...],
    out_of_scope_requirement_ids: tuple[str, ...] = (),
) -> CoverageMap:
    """Compute per-requirement/per-competency coverage from actual refs.

    ``covered``  — a question explicitly targets the focus ID.
    ``partially_covered`` — no explicit target, but a question cites
    evidence this requirement is grounded in.
    ``uncovered`` — nothing touches it (and it was in scope).
    ``not_applicable`` — the round's focus excludes the requirement kind.
    """
    out_of_scope = set(out_of_scope_requirement_ids)
    req_entries: list[RequirementCoverage] = []
    for req in requirements:
        if req.id in out_of_scope:
            req_entries.append(
                RequirementCoverage(
                    requirement_id=req.id, status=CoverageStatus.NOT_APPLICABLE, question_ids=()
                )
            )
            continue
        direct = [q.question_id for q in questions if req.id in q.requirement_refs]
        if direct:
            req_entries.append(
                RequirementCoverage(
                    requirement_id=req.id, status=CoverageStatus.COVERED, question_ids=tuple(direct)
                )
            )
            continue
        evidence_ids = set(req.evidence_refs)
        indirect = [q.question_id for q in questions if evidence_ids.intersection(q.evidence_refs)]
        if indirect:
            req_entries.append(
                RequirementCoverage(
                    requirement_id=req.id,
                    status=CoverageStatus.PARTIALLY_COVERED,
                    question_ids=tuple(indirect),
                )
            )
        else:
            req_entries.append(
                RequirementCoverage(
                    requirement_id=req.id, status=CoverageStatus.UNCOVERED, question_ids=()
                )
            )
    comp_entries = [
        CompetencyCoverage(
            competency_id=comp.id,
            status=(
                CoverageStatus.COVERED
                if any(comp.id in q.competency_refs for q in questions)
                else CoverageStatus.UNCOVERED
            ),
            question_ids=tuple(q.question_id for q in questions if comp.id in q.competency_refs),
        )
        for comp in competencies
    ]
    return CoverageMap(requirements=tuple(req_entries), competencies=tuple(comp_entries))
