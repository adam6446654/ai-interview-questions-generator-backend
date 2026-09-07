"""Request contract validation: field limits, defaults, forbidden extras."""

import pytest
from pydantic import ValidationError

from interview_generator.schemas.enums import Audience, InterviewRound
from interview_generator.schemas.requests import InterviewFeedbackRequest, InterviewQuestionsRequest


def _req(**overrides: object) -> InterviewQuestionsRequest:
    base: dict[str, object] = {"role_title": "Backend Engineer"}
    base.update(overrides)
    return InterviewQuestionsRequest(**base)


def test_minimal_request_uses_defaults() -> None:
    req = _req()
    assert req.question_count == 10
    assert req.follow_ups_per_question == 3
    assert req.audience is Audience.CANDIDATE_PREP
    assert req.interview_round is InterviewRound.GENERAL
    assert req.duration_minutes == 30


def test_role_title_upper_limit() -> None:
    assert _req(role_title="x" * 200).role_title == "x" * 200
    with pytest.raises(ValidationError):
        _req(role_title="x" * 201)


def test_job_description_limit() -> None:
    assert _req(job_description="x" * 20_000) is not None
    with pytest.raises(ValidationError):
        _req(job_description="x" * 20_001)


def test_resume_limit() -> None:
    assert _req(resume="x" * 25_000) is not None
    with pytest.raises(ValidationError):
        _req(resume="x" * 25_001)


def test_company_context_limit() -> None:
    assert _req(company_context="x" * 10_000) is not None
    with pytest.raises(ValidationError):
        _req(company_context="x" * 10_001)


def test_question_count_bounds() -> None:
    assert _req(question_count=3) is not None
    assert _req(question_count=30) is not None
    for bad in (2, 31, 0, -1):
        with pytest.raises(ValidationError):
            _req(question_count=bad)


def test_follow_ups_bounds() -> None:
    assert _req(follow_ups_per_question=0) is not None
    with pytest.raises(ValidationError):
        _req(follow_ups_per_question=4)


def test_duration_must_be_supported() -> None:
    for good in (15, 30, 45, 60, 90):
        assert _req(duration_minutes=good) is not None
    for bad in (20, 10, 120):
        with pytest.raises(ValidationError):
            _req(duration_minutes=bad)


def test_whitespace_only_text_rejected() -> None:
    for field in ("role_title", "job_description", "resume", "company_context"):
        with pytest.raises(ValidationError):
            _req(**{field: "   \n\t  "})


def test_custom_requirements_bounds() -> None:
    assert _req(custom_requirements=["Focus on API design."]) is not None
    with pytest.raises(ValidationError):
        _req(custom_requirements=["x" * 501])
    with pytest.raises(ValidationError):
        _req(custom_requirements=["ok", "   "])
    with pytest.raises(ValidationError):
        _req(custom_requirements=[f"r{i}" for i in range(11)])


def test_unknown_fields_rejected() -> None:
    with pytest.raises(ValidationError):
        _req(sneaky_extra="nope")


def test_feedback_request_requires_valid_question_id() -> None:
    ok = InterviewFeedbackRequest(question_id="a" * 24, category="useful")
    assert ok.question_id == "a" * 24
    with pytest.raises(ValidationError):
        InterviewFeedbackRequest(question_id="short", category="useful")
    with pytest.raises(ValidationError):
        InterviewFeedbackRequest(question_id="Z" * 24, category="useful")
    with pytest.raises(ValidationError):
        InterviewFeedbackRequest(question_id="a" * 24, category="not-a-thing")
    # Feedback is deliberately text-free: extra fields are forbidden outright.
    with pytest.raises(ValidationError):
        InterviewFeedbackRequest.model_validate(
            {"question_id": "a" * 24, "category": "useful", "comment": "free text"}
        )
