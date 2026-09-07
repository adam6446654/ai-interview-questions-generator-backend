"""GapProbe: deterministic requirement-vs-resume match classification.

Each JD requirement is matched against the (already minimized) resume
using a skill-alias table plus a significant-token fallback. The match
level is computed in code — the provider is told the outcome, it never
decides it. When the caller supplied no resume, the match is ``unknown``
and no gap is ever claimed. Prep questions for gaps ask the candidate to
discuss their actual related experience; they never advise fabrication.
"""

import re
from dataclasses import dataclass

from interview_generator.schemas.enums import MatchLevel

_WORD = re.compile(r"[a-z0-9+#./]+", re.IGNORECASE)
_PUNCT = re.compile(r"[^\w\s+#]", re.UNICODE)

#: Skill → aliases searched (word-boundary-ish, case-insensitive).
_SKILL_ALIASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("python", ("python", "python3", "pandas", "django", "flask", "fastapi")),
    ("java", ("java", "spring boot", "jvm")),
    ("javascript", ("javascript", "typescript", "node.js", "nodejs", "react", "vue", "angular")),
    ("go", ("golang",)),
    ("c#", ("c#", "c++", ".net", "dotnet")),
    ("sql", ("sql", "postgres", "postgresql", "mysql", "sqlite", "database")),
    ("nosql", ("mongodb", "redis", "dynamodb", "cassandra", "elasticsearch")),
    ("aws", ("aws", "amazon web services", "lambda", "s3", "ec2", "cloudformation")),
    ("azure", ("azure", "gcp", "google cloud")),
    ("docker", ("docker", "container", "containers", "containerization")),
    ("kubernetes", ("kubernetes", "k8s", "helm")),
    (
        "ci_cd",
        (
            "ci/cd",
            "continuous integration",
            "continuous delivery",
            "jenkins",
            "github actions",
            "gitlab ci",
        ),
    ),
    ("testing", ("unit test", "unit tests", "testing", "pytest", "jest", "test automation")),
    (
        "system_design",
        ("system design", "architecture", "distributed systems", "scalability", "microservices"),
    ),
    ("apis", ("api", "apis", "rest", "graphql", "grpc")),
    ("security", ("security", "oauth", "authentication", "authorization", "encryption")),
    (
        "machine_learning",
        ("machine learning", "deep learning", "pytorch", "tensorflow", "ml models"),
    ),
    ("data_analysis", ("data analysis", "analytics", "reporting", "dashboards", "etl")),
    (
        "leadership",
        ("led", "leadership", "mentored", "managed a team", "managed teams", "team lead"),
    ),
    ("communication", ("communication", "stakeholder", "presented", "documentation")),
    ("agile", ("agile", "scrum", "kanban", "sprint", "sprints")),
    ("product", ("product management", "product roadmap", "prd", "user stories")),
    ("project_management", ("project management", "roadmap", "jira", "pmp")),
    ("sales", ("sales", "quota", "pipeline", "crm", "prospecting", "closing deals")),
    ("marketing", ("marketing", "seo", "campaign", "campaigns", "content strategy")),
    ("design", ("ui", "ux", "figma", "design system", "wireframes", "prototyp")),
)

_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "will",
        "are",
        "you",
        "our",
        "their",
        "have",
        "has",
        "had",
        "was",
        "were",
        "been",
        "being",
        "into",
        "your",
        "who",
        "whom",
        "which",
        "what",
        "role",
        "work",
        "team",
        "years",
        "year",
        "strong",
        "good",
        "great",
        "excellent",
        "ability",
        "able",
        "must",
        "should",
        "plus",
        "etc",
        "via",
        "using",
        "use",
        "used",
        "new",
        "other",
        "all",
        "any",
        "can",
        "may",
        "not",
        "but",
        "also",
        "experience",
        "experienced",
        "skills",
        "skill",
        "knowledge",
        "including",
        "include",
        "includes",
        "working",
        "help",
        "helps",
        "across",
        "within",
    }
)


@dataclass(frozen=True)
class GapAnalysis:
    match: MatchLevel
    matched_skills: tuple[str, ...]
    missing_skills: tuple[str, ...]


def _contains(haystack_lower: str, needle: str) -> bool:
    """Boundary-aware containment (aliases like 'c#' or 'ci/cd' handled)."""
    escaped = re.escape(needle.lower())
    return re.search(rf"(?<!\w){escaped}(?!\w)", haystack_lower) is not None


def _tokens(text: str) -> set[str]:
    return {t for t in _PUNCT.sub(" ", text.lower()).split() if len(t) >= 3 and t not in _STOPWORDS}


def classify_requirement(requirement_text: str, resume_text: str | None) -> GapAnalysis:
    """Classify one requirement against the resume (or ``unknown`` without one)."""
    if resume_text is None or not resume_text.strip():
        return GapAnalysis(match=MatchLevel.UNKNOWN, matched_skills=(), missing_skills=())
    requirement_lower = requirement_text.lower()
    resume_lower = resume_text.lower()

    matched: list[str] = []
    missing: list[str] = []
    for skill, aliases in _SKILL_ALIASES:
        in_requirement = any(_contains(requirement_lower, a) for a in aliases)
        if not in_requirement:
            continue
        if any(_contains(resume_lower, a) for a in aliases):
            matched.append(skill)
        else:
            missing.append(skill)

    if matched or missing:
        total = len(matched) + len(missing)
        ratio = len(matched) / total
        if ratio >= 0.99:
            level = MatchLevel.STRONG_MATCH
        elif ratio > 0:
            level = MatchLevel.PARTIAL_MATCH
        else:
            level = MatchLevel.RESUME_GAP
        return GapAnalysis(
            match=level, matched_skills=tuple(matched), missing_skills=tuple(missing)
        )

    # No skill table hit: fall back to significant-token overlap.
    req_tokens = _tokens(requirement_text)
    if not req_tokens:
        return GapAnalysis(match=MatchLevel.UNKNOWN, matched_skills=(), missing_skills=())
    resume_tokens = set(_tokens(resume_text))
    overlap = sorted(req_tokens & resume_tokens)
    ratio = len(overlap) / len(req_tokens)
    if ratio >= 0.5:
        level = MatchLevel.STRONG_MATCH
    elif overlap:
        level = MatchLevel.PARTIAL_MATCH
    else:
        level = MatchLevel.RESUME_GAP
    return GapAnalysis(match=level, matched_skills=tuple(overlap[:6]), missing_skills=())
