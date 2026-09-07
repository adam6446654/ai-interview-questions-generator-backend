"""Role profile materialization: stable IDs, evidence freeze, rejection."""

import pytest
from tests.testing_stubs import make_extraction, make_spans

from interview_generator.errors import InvalidProviderOutputError
from interview_generator.profile.role_profile import (
    CompetencyDraft,
    ProfileExtractionDraft,
    RequirementDraft,
    materialize_profile,
)
from interview_generator.schemas.enums import (
    CompetencyType,
    Provenance,
    RequirementImportance,
    RequirementKind,
    Seniority,
)


def test_stable_ids_are_assigned_in_order() -> None:
    profile = materialize_profile(make_extraction(), make_spans(), fallback_seniority=Seniority.MID)
    assert [r.id for r in profile.requirements] == ["REQ-001", "REQ-002", "REQ-003"]
    assert [c.id for c in profile.competencies] == ["COMP-001", "COMP-002"]
    assert profile.seniority is Seniority.SENIOR


def test_fallback_seniority_used_when_not_inferred() -> None:
    draft = make_extraction().model_copy(update={"seniority_inferred": None})
    profile = materialize_profile(draft, make_spans(), fallback_seniority=Seniority.MID)
    assert profile.seniority is Seniority.MID
    assert profile.seniority_inference is None


def test_evidence_provenance_is_derived_from_spans() -> None:
    profile = materialize_profile(make_extraction(), make_spans(), fallback_seniority=Seniority.MID)
    assert profile.requirements[0].evidence_provenance is Provenance.JOB_DESCRIPTION
    assert profile.competencies[0].evidence_provenance is Provenance.JOB_DESCRIPTION


def test_role_buckets_split_requirements_by_kind() -> None:
    profile = materialize_profile(make_extraction(), make_spans(), fallback_seniority=Seniority.MID)
    assert profile.tools == ("Deep PostgreSQL knowledge",)
    assert profile.responsibilities == ("You will design scalable APIs",)


def test_unknown_evidence_reference_is_rejected() -> None:
    draft = make_extraction()
    bad = draft.model_copy(
        update={
            "requirements": (
                RequirementDraft(
                    kind=RequirementKind.MUST_HAVE_SKILL,
                    text="5+ years of Python",
                    importance=RequirementImportance.CRITICAL,
                    evidence_refs=("JD-999",),
                ),
            )
        }
    )
    with pytest.raises(InvalidProviderOutputError):
        materialize_profile(bad, make_spans(), fallback_seniority=Seniority.MID)


def test_unknown_competency_reference_is_rejected() -> None:
    draft = make_extraction()
    bad = draft.model_copy(
        update={
            "competencies": (
                CompetencyDraft(
                    name="Design", type=CompetencyType.TECHNICAL, evidence_refs=("NOPE-001",)
                ),
            )
        }
    )
    with pytest.raises(InvalidProviderOutputError):
        materialize_profile(bad, make_spans(), fallback_seniority=Seniority.MID)


def test_generalization_provenance_when_no_evidence() -> None:
    draft = ProfileExtractionDraft(
        normalized_title="Data Analyst",
        requirements=(
            RequirementDraft(
                kind=RequirementKind.MUST_HAVE_SKILL,
                text="Strong SQL skills",
                importance=RequirementImportance.HIGH,
                evidence_refs=(),
            ),
        ),
        competencies=(),
    )
    profile = materialize_profile(draft, make_spans(), fallback_seniority=Seniority.MID)
    assert profile.requirements[0].evidence_provenance is Provenance.ROLE_GENERALIZATION
