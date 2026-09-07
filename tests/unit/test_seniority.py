"""Seniority Ladder: deterministic depth calibration, no protected traits."""

from interview_generator.profile.seniority import depth_for, is_management
from interview_generator.schemas.enums import QuestionCategory, Seniority


def test_ladder_covers_all_levels() -> None:
    for level in (
        Seniority.INTERN,
        Seniority.JUNIOR,
        Seniority.MID,
        Seniority.SENIOR,
        Seniority.STAFF,
        Seniority.PRINCIPAL,
        Seniority.LEAD,
        Seniority.MANAGER,
        Seniority.DIRECTOR,
        Seniority.VP,
        Seniority.EXECUTIVE,
    ):
        depth = depth_for(level)
        assert depth.seniority is level
        assert len(depth.depth_markers) > 0


def test_intern_excludes_leadership_and_design() -> None:
    depth = depth_for(Seniority.INTERN)
    assert QuestionCategory.LEADERSHIP in depth.excluded_categories
    assert QuestionCategory.STRATEGY in depth.excluded_categories


def test_staff_carries_cross_team_markers() -> None:
    depth = depth_for(Seniority.STAFF)
    assert "technical_direction" in depth.depth_markers
    assert "influence_without_authority" in depth.depth_markers


def test_management_ladder_covers_managers_and_up() -> None:
    for level in (
        Seniority.MANAGER,
        Seniority.SENIOR_MANAGER,
        Seniority.DIRECTOR,
        Seniority.VP,
        Seniority.EXECUTIVE,
    ):
        assert is_management(level)
    for level in (Seniority.MID, Seniority.SENIOR, Seniority.STAFF, Seniority.PRINCIPAL):
        assert not is_management(level)
