"""Follow-Up Trees: bounded, related, well-formed follow-ups only."""

from interview_generator.followups import validate_follow_ups

_PARENT = "How did you design the payments API for high throughput?"


def test_valid_related_follow_ups_pass() -> None:
    validation = validate_follow_ups(
        _PARENT,
        [
            "What trade-offs did you consider in the API design?",
            "How did that design hold up under peak load?",
        ],
        max_count=3,
    )
    assert validation.valid_indexes == (0, 1)
    assert validation.invalid == ()


def test_exceeding_max_count_is_rejected() -> None:
    """The excess follow-up is dropped; in-budget ones are still validated."""
    validation = validate_follow_ups(
        _PARENT,
        ["First related question about the design?", "Second related question about it?"],
        max_count=1,
    )
    assert validation.valid_indexes == (0,)
    assert validation.invalid == ((1, "exceeds_max_count"),)


def test_too_short_follow_up_rejected() -> None:
    validation = validate_follow_ups(_PARENT, ["Why?"], max_count=3)
    assert validation.valid_indexes == ()
    assert validation.invalid[0][1] == "too_short"


def test_too_long_follow_up_rejected() -> None:
    validation = validate_follow_ups(_PARENT, ["x" * 501], max_count=3)
    assert validation.valid_indexes == ()
    assert validation.invalid[0][1] == "too_long"


def test_unrelated_follow_up_rejected() -> None:
    validation = validate_follow_ups(_PARENT, ["What is your favorite movie genre?"], max_count=3)
    assert validation.valid_indexes == ()
    assert validation.invalid[0][1] == "unrelated_to_parent"


def test_deictic_reference_counts_as_related() -> None:
    # Shares no content tokens with the parent, but "that" points back at it.
    validation = validate_follow_ups(
        _PARENT, ["Can you walk me through that in more detail?"], max_count=3
    )
    assert validation.valid_indexes == (0,)
