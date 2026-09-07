"""Fair Question Guard, layer 1 (and 3): deterministic pattern screening.

Two of the guard's three layers live here. Layer 1 screens text before
the provider sees a plan built on it; layer 3 re-screens every generated
question after the provider returns (the model's own self-classification
in layer 2 is never trusted on its own).

Findings map questions about protected or non-job-related personal
characteristics to job-related rewrites where one exists, and block
them otherwise. This module is deterministic pattern matching only —
it is not legal advice, and it exists to keep obvious violations out,
not to encode employment law.
"""

import re
from dataclasses import dataclass

from interview_generator.schemas.enums import FairnessStatus

_PREGNANCY = (
    r"\b(pregnant|pregnancy|maternity|paternity|family\s+planning|"
    r"planning\s+to\s+(have|get)\s+(children|kids|a\s+family)|trying\s+to\s+conceive)\b"
)
_CHILDREN = (
    r"\b((do|did)\s+you\s+have\s+(children|kids)|how\s+many\s+(children|kids)|"
    r"childcare|plan(ning)?\s+to\s+have\s+(kids|children))\b"
)
_MARITAL = (
    r"\b(married|marital\s+status|divorced|engaged|spouse|husband|wife|boyfriend|girlfriend)\b"
)
_RELIGION = r"\b(religio(n|us)|church|mosque|temple|synagogue|pray(er|ing)?|sabbath)\b"
_RACE = r"\b(race|racial|ethnicit(y|es)|skin\s+color|complexion|national\s+origin)\b"
_AGE = (
    r"\b(how\s+old\s+are\s+you|what('s|\s+is)\s+your\s+age|birth\s*?(date|day)|"
    r"when\s+were\s+you\s+born|where\s+were\s+you\s+born)\b"
)
_MEDICAL = (
    r"\b(disabilit(y|ies)|disabled|handicap(ped)?|medical\s+condition|mental\s+health|"
    r"illness|chronic(ally)?\s+(ill|sick)|medication|diagnos(is|ed)|addiction)\b"
)
_GENETIC = r"\b(genetic(s)?\s+(information|test)|dna|family\s+medical\s+history)\b"
_GENDER = (
    r"\b(your\s+gender|sexual\s+orientation|gay|lesbian|transgender|non-binary|lgbtq|"
    r"preferred\s+pronouns|man\s+or\s+(a\s+)?woman)\b"
)
_CITIZENSHIP = (
    r"\b(citizen(ship)?|immigran(t|ts)|immigration\s+status|visa\s+status|"
    r"green\s+card|nationality|where\s+are\s+you\s+from)\b"
)

_REWRITE_AVAILABILITY = "Are you able to meet the scheduling requirements this role involves?"
_REWRITE_EXPERIENCE = "What experience have you built that is most relevant to this role?"
_REWRITE_ESSENTIAL_FUNCTIONS = (
    "Are you able to perform the essential functions of this role, "
    "with or without reasonable accommodation?"
)
_REWRITE_WORK_AUTHORIZATION = (
    "Are you legally authorized to work in the location where this role is based?"
)

#: (category, status, regex, job-related rewrite or None for blocked).
_PATTERNS: tuple[tuple[str, FairnessStatus, re.Pattern[str], str | None], ...] = (
    ("pregnancy_family", FairnessStatus.BLOCKED, re.compile(_PREGNANCY, re.IGNORECASE), None),
    (
        "children_family",
        FairnessStatus.REVIEW,
        re.compile(_CHILDREN, re.IGNORECASE),
        _REWRITE_AVAILABILITY,
    ),
    (
        "marital_status",
        FairnessStatus.REVIEW,
        re.compile(_MARITAL, re.IGNORECASE),
        _REWRITE_AVAILABILITY,
    ),
    ("religion", FairnessStatus.BLOCKED, re.compile(_RELIGION, re.IGNORECASE), None),
    ("race_ethnicity", FairnessStatus.BLOCKED, re.compile(_RACE, re.IGNORECASE), None),
    ("age", FairnessStatus.REVIEW, re.compile(_AGE, re.IGNORECASE), _REWRITE_EXPERIENCE),
    (
        "disability_medical",
        FairnessStatus.REVIEW,
        re.compile(_MEDICAL, re.IGNORECASE),
        _REWRITE_ESSENTIAL_FUNCTIONS,
    ),
    ("genetic_information", FairnessStatus.BLOCKED, re.compile(_GENETIC, re.IGNORECASE), None),
    ("gender_orientation", FairnessStatus.BLOCKED, re.compile(_GENDER, re.IGNORECASE), None),
    (
        "citizenship_origin",
        FairnessStatus.REVIEW,
        re.compile(_CITIZENSHIP, re.IGNORECASE),
        _REWRITE_WORK_AUTHORIZATION,
    ),
)


@dataclass(frozen=True)
class FairnessFinding:
    category: str
    status: FairnessStatus
    rewritten_text: str | None


@dataclass(frozen=True)
class FairnessVerdict:
    status: FairnessStatus
    findings: tuple[FairnessFinding, ...]
    #: Job-related replacement text when a review finding is mappable.
    rewritten_text: str | None = None

    @property
    def category(self) -> str | None:
        return self.findings[0].category if self.findings else None


def screen_text(text: str) -> FairnessVerdict:
    """Deterministic screen: block unmappable violations, rewrite mappable ones."""
    findings: list[FairnessFinding] = []
    for category, status, pattern, rewrite in _PATTERNS:
        if pattern.search(text):
            findings.append(
                FairnessFinding(category=category, status=status, rewritten_text=rewrite)
            )
    if not findings:
        return FairnessVerdict(status=FairnessStatus.PASS, findings=(), rewritten_text=None)
    blocked = [f for f in findings if f.status is FairnessStatus.BLOCKED]
    if blocked:
        return FairnessVerdict(status=FairnessStatus.BLOCKED, findings=tuple(findings))
    reviews = [f for f in findings if f.rewritten_text is not None]
    return FairnessVerdict(
        status=FairnessStatus.REVIEW,
        findings=tuple(findings),
        rewritten_text=reviews[0].rewritten_text if reviews else None,
    )
