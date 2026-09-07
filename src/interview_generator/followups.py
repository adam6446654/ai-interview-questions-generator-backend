"""Follow-Up Trees: each primary question may carry a small probing tree.

Follow-ups must be one of the three kinds (clarify/deepen/challenge),
bounded in count, and *related* to their parent — a follow-up either
shares a significant token with the parent question or refers to it
deictically ("that project", "the approach you described"). Unrelated
drift is rejected by the orchestrator's validation pass.
"""

import re
from dataclasses import dataclass

from interview_generator.dedup.detector import normalize_question

_DEIXIS = re.compile(
    r"\b(that|this|it|those|these|there|the\s+(approach|project|situation|challenge|decision|process)|"
    r"you\s+(mentioned|described|outlined)|which\s+you)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class FollowUpValidation:
    valid_indexes: tuple[int, ...]
    #: (index into the submitted list, machine-readable reason)
    invalid: tuple[tuple[int, str], ...]


def _tokens(text: str) -> frozenset[str]:
    return frozenset(normalize_question(text).split())


def is_related(parent_text: str, follow_up_text: str) -> bool:
    if _DEIXIS.search(follow_up_text):
        return True
    parent_tokens = _tokens(parent_text)
    if not parent_tokens:
        return False
    return bool(parent_tokens & _tokens(follow_up_text))


def validate_follow_ups(
    parent_text: str,
    follow_up_texts: "list[str]",
    *,
    max_count: int,
) -> FollowUpValidation:
    """Validate a follow-up list for one parent question."""
    valid: list[int] = []
    invalid: list[tuple[int, str]] = []
    if len(follow_up_texts) > max_count:
        for i in range(max_count, len(follow_up_texts)):
            invalid.append((i, "exceeds_max_count"))
    for i, text in enumerate(follow_up_texts[:max_count]):
        stripped = text.strip()
        if len(stripped) < 8:
            invalid.append((i, "too_short"))
        elif len(stripped) > 500:
            invalid.append((i, "too_long"))
        elif not is_related(parent_text, stripped):
            invalid.append((i, "unrelated_to_parent"))
        else:
            valid.append(i)
    return FollowUpValidation(valid_indexes=tuple(valid), invalid=tuple(invalid))
