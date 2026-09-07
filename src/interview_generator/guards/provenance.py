"""Company Hallucination Guard: no company facts without supplied evidence.

Generated questions may reference the company, its stack, or its
situation only when the underlying terms appear in material the caller
supplied (JD, resume, company context, custom requirements). Anything
else is an unsupported company claim. The check is deterministic: a
vocabulary built from the caller's own material, plus targeted rules
for possessive claims ("your microservices") and invented proper nouns.

This module classifies; it does not log. Unsupported terms are counts
and matched pattern names only — never raw provider text.
"""

import re
from dataclasses import dataclass

from interview_generator.sources.spans import SpanCollection

_POSSESSIVE = re.compile(r"\byour\s+((?:[a-z][a-z'’-]+(?:\s+|$)){1,4})", re.IGNORECASE)
_WORD = re.compile(r"[A-Za-z][A-Za-z'’-]+")

#: Head nouns that make no specific claim about the company even after
#: "your" (the question is about the candidate, not about facts).
_GENERIC_HEADS: frozenset[str] = frozenset(
    {
        "team",
        "teams",
        "company",
        "companies",
        "organization",
        "organisation",
        "manager",
        "managers",
        "leadership",
        "role",
        "work",
        "experience",
        "approach",
        "process",
        "background",
        "strengths",
        "weaknesses",
        "goals",
        "career",
        "project",
        "projects",
        "colleagues",
        "peers",
        "current",
        "previous",
        "recent",
        "last",
        "first",
        "biggest",
        "hardest",
        "favorite",
        "favourite",
        "most",
        "own",
    }
)

_CONTRIB = {"a", "an", "the", "and", "or", "of", "for", "to", "in", "on", "with", "your"}


@dataclass(frozen=True)
class ProvenanceVerdict:
    ok: bool
    unsupported_terms: tuple[str, ...]  # matched claim terms, never full sentences


def _supplied_vocabulary(spans: SpanCollection) -> frozenset[str]:
    vocab: set[str] = set()
    for span in spans.spans:
        vocab.update(w.lower() for w in _WORD.findall(span.text))
    return frozenset(vocab)


def _is_proper_noun_violation(token: str, sentence_start: bool, vocab: frozenset[str]) -> bool:
    if token.lower() in vocab:
        return False
    if sentence_start:
        return False
    is_caps_word = token[:1].isupper() or token.isupper()
    return is_caps_word and len(token) >= 2


def check_company_claims(text: str, spans: SpanCollection) -> ProvenanceVerdict:
    """Flag possessive company claims and proper nouns absent from supplied material."""
    vocab = _supplied_vocabulary(spans)
    unsupported: list[str] = []
    for match in _POSSESSIVE.finditer(text):
        words = [w for w in match.group(1).strip().split() if w]
        head = words[-1].strip(".,;:!?") if words else ""
        head_lower = head.lower()
        if not head_lower or head_lower in _GENERIC_HEADS or head_lower in _CONTRIB:
            continue
        # Claim allowed when any word of the claim phrase appears in supplied material.
        if not any(w.lower().strip(".,;:!?") in vocab for w in words):
            unsupported.append(head)
    sentences = re.split(r"(?<=[.!?])\s+|\n", text)
    for sentence in sentences:
        for i, token in enumerate(_WORD.findall(sentence)):
            if _is_proper_noun_violation(token, i == 0, vocab):
                unsupported.append(token)
    unique = tuple(dict.fromkeys(unsupported))
    return ProvenanceVerdict(ok=not unique, unsupported_terms=unique)
