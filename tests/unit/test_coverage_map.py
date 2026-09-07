"""Coverage Map: covered / partial / uncovered / not-applicable states."""

from interview_generator.coverage.map import build_coverage_map
from interview_generator.profile.role_profile import Competency, Requirement
from interview_generator.schemas.enums import (
    CompetencyType,
    CoverageStatus,
    Provenance,
    RequirementImportance,
    RequirementKind,
)


def _req(req_id: str, evidence: tuple[str, ...]) -> Requirement:
    return Requirement(
        id=req_id,
        kind=RequirementKind.MUST_HAVE_SKILL,
        text=f"Requirement {req_id}",
        importance=RequirementImportance.HIGH,
        evidence_refs=evidence,
        evidence_provenance=Provenance.JOB_DESCRIPTION,
    )


def _comp(comp_id: str, evidence: tuple[str, ...]) -> Competency:
    return Competency(
        id=comp_id,
        name=f"Competency {comp_id}",
        type=CompetencyType.TECHNICAL,
        evidence_refs=evidence,
        evidence_provenance=Provenance.JOB_DESCRIPTION,
    )


def _q(qid: str, *, reqs=(), comps=(), evidence=()):
    from interview_generator.coverage.map import CoverageQuestion

    return CoverageQuestion(
        question_id=qid,
        requirement_refs=tuple(reqs),
        competency_refs=tuple(comps),
        evidence_refs=tuple(evidence),
    )


def test_direct_target_is_covered() -> None:
    mapping = build_coverage_map(
        requirements=(_req("REQ-001", ("JD-001",)),),
        competencies=(),
        questions=(_q("q1", reqs=("REQ-001",), evidence=("JD-001",)),),
    )
    entry = mapping.requirements[0]
    assert entry.status is CoverageStatus.COVERED
    assert entry.question_ids == ("q1",)
    assert mapping.coverage_rate == 1.0


def test_evidence_overlap_is_partial() -> None:
    mapping = build_coverage_map(
        requirements=(_req("REQ-001", ("JD-001", "JD-002")),),
        competencies=(),
        questions=(_q("q1", evidence=("JD-002",)),),
    )
    entry = mapping.requirements[0]
    assert entry.status is CoverageStatus.PARTIALLY_COVERED
    assert entry.question_ids == ("q1",)


def test_nothing_touching_is_uncovered() -> None:
    mapping = build_coverage_map(
        requirements=(_req("REQ-001", ("JD-001",)),),
        competencies=(),
        questions=(_q("q1", evidence=("JD-009",)),),
    )
    entry = mapping.requirements[0]
    assert entry.status is CoverageStatus.UNCOVERED
    assert mapping.uncovered_requirement_ids == ("REQ-001",)
    assert mapping.coverage_rate == 0.0


def test_out_of_scope_is_not_applicable() -> None:
    mapping = build_coverage_map(
        requirements=(_req("REQ-001", ("JD-001",)),),
        competencies=(),
        questions=(),
        out_of_scope_requirement_ids=("REQ-001",),
    )
    entry = mapping.requirements[0]
    assert entry.status is CoverageStatus.NOT_APPLICABLE
    assert mapping.applicable_requirement_count == 0
    assert mapping.uncovered_requirement_ids == ()


def test_competency_coverage_tracked_separately() -> None:
    mapping = build_coverage_map(
        requirements=(),
        competencies=(_comp("COMP-001", ("JD-001",)),),
        questions=(_q("q1", comps=("COMP-001",), evidence=("JD-001",)),),
    )
    assert mapping.competencies[0].status is CoverageStatus.COVERED


def test_rate_reflects_partial_coverage() -> None:
    mapping = build_coverage_map(
        requirements=(_req("REQ-001", ("JD-001",)), _req("REQ-002", ("JD-002",))),
        competencies=(),
        questions=(_q("q1", reqs=("REQ-001",), evidence=("JD-001",)),),
    )
    assert mapping.covered_requirement_count == 1
    assert mapping.applicable_requirement_count == 2
    assert mapping.coverage_rate == 0.5
