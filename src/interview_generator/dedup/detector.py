"""Question Diversity: deterministic near-duplicate detection.

Generated questions are normalized (lowercased, punctuation stripped,
interview boilerplate removed) and compared by Jaccard token overlap.
Near-duplicates are rejected so the provider must replace them — the
question set stays diverse without any model judging its own variety.
"""

import re
from dataclasses import dataclass

_WHITESPACE = re.compile(r"\s+")
_PUNCTUATION = re.compile(r"[^\w\s]", re.UNICODE)

#: Words that carry no distinguishing meaning in interview questions.
_BOILERPLATE: frozenset[str] = frozenset(
    {
        "tell",
        "me",
        "about",
        "a",
        "an",
        "the",
        "time",
        "when",
        "you",
        "your",
        "yours",
        "describe",
        "what",
        "how",
        "do",
        "did",
        "does",
        "would",
        "can",
        "could",
        "if",
        "to",
        "of",
        "in",
        "for",
        "with",
        "and",
        "is",
        "are",
        "that",
        "this",
        "it",
        "its",
        "on",
        "at",
        "as",
        "have",
        "has",
        "had",
        "was",
        "were",
        "be",
        "been",
        "being",
        "give",
        "example",
        "examples",
        "walk",
        "through",
        "share",
        "situation",
        "instance",
        "there",
        "their",
        "some",
        "any",
        "ever",
        "explain",
        "talk",
    }
)

DEFAULT_SIMILARITY_THRESHOLD = 0.72


def normalize_question(text: str) -> str:
    """Boilerplate-stripped normalized form used for exact dup checks."""
    lowered = text.lower()
    without_punct = _PUNCTUATION.sub(" ", lowered)
    tokens = without_punct.split()
    meaningful = [t for t in tokens if t not in _BOILERPLATE]
    return _WHITESPACE.sub(" ", " ".join(meaningful)).strip()


def significant_tokens(text: str) -> frozenset[str]:
    return frozenset(normalize_question(text).split())


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    intersection = len(a & b)
    if intersection == 0:
        return 0.0
    return intersection / len(a | b)


def is_near_duplicate(
    first: str,
    second: str,
    *,
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
) -> bool:
    norm_a, norm_b = normalize_question(first), normalize_question(second)
    if norm_a and norm_a == norm_b:
        return True
    return _jaccard(significant_tokens(first), significant_tokens(second)) >= threshold


@dataclass(frozen=True)
class DuplicateScan:
    """Indexes (into the original sequence) of questions that duplicate an earlier one."""

    duplicate_indexes: tuple[int, ...]

    @property
    def has_duplicates(self) -> bool:
        return bool(self.duplicate_indexes)


def find_duplicates(
    texts: "list[str]",
    *,
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
) -> DuplicateScan:
    """First occurrence wins; later near-duplicates are flagged."""
    duplicates: list[int] = []
    for i, candidate in enumerate(texts):
        if any(is_near_duplicate(candidate, texts[j], threshold=threshold) for j in range(i)):
            duplicates.append(i)
    return DuplicateScan(duplicate_indexes=tuple(duplicates))
