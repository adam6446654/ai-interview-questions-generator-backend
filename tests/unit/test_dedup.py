"""Duplicate detection: normalization, paraphrase similarity, first-wins."""

from interview_generator.dedup.detector import (
    find_duplicates,
    is_near_duplicate,
    normalize_question,
)


def test_normalization_strips_punctuation_case_and_boilerplate() -> None:
    a = normalize_question("Tell me about a time you led a project!")
    b = normalize_question("Tell me about the time you led a project.")
    assert a == b


def test_identical_text_is_duplicate() -> None:
    assert is_near_duplicate(
        "How did you design the payments API?", "How did you design the payments API?"
    )


def test_close_paraphrase_is_duplicate() -> None:
    assert is_near_duplicate(
        "Walk me through how you designed the payments API.",
        "Walk me through how you designed the payments API layer.",
    )


def test_distinct_topics_are_not_duplicates() -> None:
    assert not is_near_duplicate(
        "Describe your experience mentoring junior engineers.",
        "Walk me through a database schema you designed.",
    )


def test_find_duplicates_first_occurrence_wins() -> None:
    scan = find_duplicates(
        [
            "How did you design the payments API?",
            "How did you design the payments API!",
            "Describe your experience mentoring junior engineers.",
            "How did you design the payments API?",
        ]
    )
    assert scan.duplicate_indexes == (1, 3)


def test_clean_set_has_no_duplicates() -> None:
    scan = find_duplicates(
        [
            "Describe your experience mentoring junior engineers.",
            "Walk me through a database schema you designed.",
            "How do you prioritize conflicting deadlines?",
        ]
    )
    assert scan.duplicate_indexes == ()
