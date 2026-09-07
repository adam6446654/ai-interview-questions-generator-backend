"""Public enum contracts for the interview questions generator.

These enums are part of the API surface: ``/v1/meta`` derives its option
lists directly from them, and request validation rejects anything else.
"""

from enum import StrEnum


class Audience(StrEnum):
    """Who the generated interview is for."""

    CANDIDATE_PREP = "candidate_prep"
    INTERVIEWER = "interviewer"


class InterviewRound(StrEnum):
    """Supported interview rounds (RoundSense calibrates questions to these)."""

    GENERAL = "general"
    RECRUITER_SCREEN = "recruiter_screen"
    HIRING_MANAGER = "hiring_manager"
    BEHAVIORAL = "behavioral"
    TECHNICAL = "technical"
    CODING = "coding"
    SYSTEM_DESIGN = "system_design"
    PRODUCT = "product"
    CASE_STUDY = "case_study"
    PORTFOLIO = "portfolio"
    CROSS_FUNCTIONAL = "cross_functional"
    LEADERSHIP = "leadership"
    CULTURE = "culture"
    EXECUTIVE = "executive"
    FINAL_ROUND = "final_round"


class Seniority(StrEnum):
    """Seniority ladder (``auto`` defers to evidence-based inference)."""

    AUTO = "auto"
    INTERN = "intern"
    JUNIOR = "junior"
    MID = "mid"
    SENIOR = "senior"
    STAFF = "staff"
    PRINCIPAL = "principal"
    LEAD = "lead"
    MANAGER = "manager"
    SENIOR_MANAGER = "senior_manager"
    DIRECTOR = "director"
    VP = "vp"
    EXECUTIVE = "executive"


class Difficulty(StrEnum):
    STANDARD = "standard"
    EASIER = "easier"
    HARDER = "harder"


class Relevance(StrEnum):
    """Evidence-based relevance tier. Never a numeric probability."""

    HIGH_RELEVANCE = "high_relevance"
    MEDIUM_RELEVANCE = "medium_relevance"
    EXPLORATORY = "exploratory"


class CoverageStatus(StrEnum):
    COVERED = "covered"
    PARTIALLY_COVERED = "partially_covered"
    UNCOVERED = "uncovered"
    NOT_APPLICABLE = "not_applicable"


class RequirementKind(StrEnum):
    RESPONSIBILITY = "responsibility"
    MUST_HAVE_SKILL = "must_have_skill"
    SHOULD_HAVE_SKILL = "should_have_skill"
    OUTCOME = "outcome"
    TOOL = "tool"


class RequirementImportance(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class CompetencyType(StrEnum):
    TECHNICAL = "technical"
    BEHAVIORAL = "behavioral"
    LEADERSHIP = "leadership"
    COMMUNICATION = "communication"
    DOMAIN = "domain"


class QuestionCategory(StrEnum):
    BEHAVIORAL = "behavioral"
    TECHNICAL = "technical"
    SITUATIONAL = "situational"
    PROBLEM_SOLVING = "problem_solving"
    LEADERSHIP = "leadership"
    COLLABORATION = "collaboration"
    COMMUNICATION = "communication"
    CONFLICT = "conflict"
    EXECUTION = "execution"
    OWNERSHIP = "ownership"
    DOMAIN = "domain"
    SYSTEM_DESIGN = "system_design"
    CODING = "coding"
    PRODUCT = "product"
    CASE = "case"
    PORTFOLIO = "portfolio"
    STRATEGY = "strategy"
    CULTURE = "culture"
    MOTIVATION = "motivation"
    ROLE_SPECIFIC = "role_specific"


class FollowUpKind(StrEnum):
    CLARIFY = "clarify"
    DEEPEN = "deepen"
    CHALLENGE = "challenge"


class FairnessStatus(StrEnum):
    PASS = "pass"
    REVIEW = "review"
    BLOCKED = "blocked"


class Provenance(StrEnum):
    """Where a piece of company/role information came from."""

    USER_SUPPLIED = "user_supplied"
    JOB_DESCRIPTION = "job_description"
    RESUME = "resume"
    ROLE_GENERALIZATION = "role_generalization"


class MatchLevel(StrEnum):
    """GapProbe match between a JD requirement and the resume."""

    STRONG_MATCH = "strong_match"
    PARTIAL_MATCH = "partial_match"
    RESUME_GAP = "resume_gap"
    UNKNOWN = "unknown"


class FeedbackCategory(StrEnum):
    USEFUL = "useful"
    NOT_USEFUL = "not_useful"
    TOO_GENERIC = "too_generic"
    TOO_EASY = "too_easy"
    TOO_HARD = "too_hard"
    DUPLICATE = "duplicate"
    NOT_RELEVANT = "not_relevant"
    INAPPROPRIATE = "inappropriate"
    INCORRECT_GROUNDING = "incorrect_grounding"
    OTHER = "other"


class SupportedLanguage(StrEnum):
    EN = "en"
