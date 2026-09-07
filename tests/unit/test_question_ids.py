"""Stable anonymous question IDs and request fingerprints."""

from typing import Any

from interview_generator.question_ids import question_id, request_fingerprint


def test_question_id_is_deterministic_24_hex() -> None:
    first = question_id(b"secret", "fp", 0, "Tell me about leading a team.")
    second = question_id(b"secret", "fp", 0, "Tell me about leading a team.")
    assert first == second
    assert len(first) == 24
    int(first, 16)  # valid hex


def test_question_id_varies_by_slot_and_text() -> None:
    base = question_id(b"secret", "fp", 0, "Question A")
    assert question_id(b"secret", "fp", 1, "Question A") != base
    assert question_id(b"secret", "fp", 0, "Question B") != base


def test_question_id_varies_by_secret() -> None:
    assert question_id(b"secret-a", "fp", 0, "Question A") != question_id(
        b"secret-b", "fp", 0, "Question A"
    )


def test_fingerprint_covers_all_inputs() -> None:
    kwargs: dict[str, Any] = {
        "role_title": "Senior Backend Engineer",
        "job_description": "JD text",
        "resume": "Resume text",
        "company_context": "Acme Corp",
        "custom_requirements": ("Probe trade-offs.",),
    }
    base = request_fingerprint(b"secret", **kwargs)
    assert base == request_fingerprint(b"secret", **kwargs)
    assert request_fingerprint(b"secret", **{**kwargs, "resume": "Changed"}) != base
    assert request_fingerprint(b"secret", **{**kwargs, "custom_requirements": ()}) != base
    assert request_fingerprint(b"other", **kwargs) != base


def test_fingerprint_normalizes_whitespace_only_in_title() -> None:
    kwargs: dict[str, Any] = {
        "role_title": "Engineer",
        "job_description": None,
        "resume": None,
        "company_context": None,
        "custom_requirements": (),
    }
    assert request_fingerprint(b"s", **kwargs) == request_fingerprint(
        b"s", **{**kwargs, "role_title": " Engineer "}
    )
