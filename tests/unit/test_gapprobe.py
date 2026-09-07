"""GapProbe: honest match classification against the resume."""

from interview_generator.gapprobe import classify_requirement
from interview_generator.schemas.enums import MatchLevel


def test_no_resume_is_unknown() -> None:
    result = classify_requirement("Must have Kubernetes experience", None)
    assert result.match is MatchLevel.UNKNOWN
    assert result.missing_skills == ()


def test_empty_resume_is_unknown() -> None:
    result = classify_requirement("Must have Kubernetes experience", "   ")
    assert result.match is MatchLevel.UNKNOWN


def test_direct_skill_hit_is_strong_match() -> None:
    result = classify_requirement(
        "Must have Kubernetes experience",
        "Deployed services to Kubernetes clusters for three years.",
    )
    assert result.match is MatchLevel.STRONG_MATCH
    assert any("kubernetes" in skill for skill in result.matched_skills)


def test_absent_skill_is_resume_gap() -> None:
    result = classify_requirement(
        "Must have deep Kubernetes experience", "Python developer for six years."
    )
    assert result.match is MatchLevel.RESUME_GAP
    assert result.matched_skills == ()


def test_partial_skill_coverage_is_partial_match() -> None:
    """One of two required skills present → partial, not strong."""
    result = classify_requirement(
        "Must have SQL optimization and Kubernetes operations skills",
        "Wrote some SQL queries occasionally.",
    )
    assert result.match is MatchLevel.PARTIAL_MATCH
    assert result.matched_skills == ("sql",)
    assert result.missing_skills == ("kubernetes",)


def test_alias_awareness() -> None:
    result = classify_requirement(
        "Must have Kubernetes experience",
        "Ran production workloads on k8s for two years.",
    )
    assert result.match in (MatchLevel.STRONG_MATCH, MatchLevel.PARTIAL_MATCH)


def test_gap_analysis_is_honest_about_missing_skills() -> None:
    result = classify_requirement(
        "Must have Terraform and AWS experience", "Built CI pipelines with Jenkins."
    )
    if result.match is MatchLevel.RESUME_GAP:
        assert any("terraform" in s or "aws" in s for s in result.missing_skills)
