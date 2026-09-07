"""Deterministic in-process provider for PROVIDER_MODE=test.

This is not a fake success machine: it exercises the full production
pipeline (span carving, planning, guards, coverage mapping, question IDs)
without network or credentials, producing grounded questions from the
supplied spans themselves. It is selected only when explicitly
configured, which keeps local smoke tests and CI honest without touching
paid APIs.
"""

from interview_generator.coverage.planner import PlanSlot
from interview_generator.dedup.detector import normalize_question
from interview_generator.gapprobe import GapAnalysis
from interview_generator.profile.role_profile import (
    Competency,
    CompetencyDraft,
    ProfileExtractionDraft,
    Requirement,
    RequirementDraft,
)
from interview_generator.providers.base import (
    ProviderGenerationRequest,
    ProviderGenerationResult,
    ProviderProfileRequest,
    ProviderProfileResult,
)
from interview_generator.providers.schemas import (
    AnswerGuidance,
    FollowUpDraft,
    GapProbeDraft,
    GenerationBundle,
    QuestionDraft,
    ReverseQuestionDraft,
)
from interview_generator.reverse import template_for
from interview_generator.schemas.enums import (
    CompetencyType,
    FollowUpKind,
    MatchLevel,
    Provenance,
    QuestionCategory,
    RequirementImportance,
    RequirementKind,
    Seniority,
)

_TITLE_SENIORITY: tuple[tuple[str, Seniority], ...] = (
    ("intern", Seniority.INTERN),
    ("junior", Seniority.JUNIOR),
    ("principal", Seniority.PRINCIPAL),
    ("staff", Seniority.STAFF),
    ("senior", Seniority.SENIOR),
    ("lead", Seniority.LEAD),
    ("manager", Seniority.MANAGER),
    ("director", Seniority.DIRECTOR),
    ("vp", Seniority.VP),
    ("head of", Seniority.EXECUTIVE),
    ("chief", Seniority.EXECUTIVE),
)

_TOOL_WORDS: tuple[str, ...] = (
    "python",
    "java",
    "javascript",
    "typescript",
    "react",
    "go",
    "rust",
    "sql",
    "postgres",
    "mysql",
    "mongodb",
    "redis",
    "aws",
    "azure",
    "gcp",
    "docker",
    "kubernetes",
    "terraform",
    "jenkins",
    "figma",
    "salesforce",
    "jira",
    "excel",
    "tableau",
    "spark",
    "kafka",
    "graphql",
    "linux",
)

_RESPONSIBILITY_MARKERS = ("responsible for", "you will", "manage", "own ", "drive", "oversee")
_OUTCOME_MARKERS = ("deliver", "outcome", "revenue", "growth", "target", "results")

_CATEGORY_QUESTION: dict[QuestionCategory, str] = {
    QuestionCategory.BEHAVIORAL: "Describe a situation where {topic} shaped your work.",
    QuestionCategory.TECHNICAL: "Walk me through how you have applied {topic} in practice.",
    QuestionCategory.SITUATIONAL: "If you faced {topic} in your first month, what would you do?",
    QuestionCategory.PROBLEM_SOLVING: "Tell me about a hard problem involving {topic} you solved.",
    QuestionCategory.LEADERSHIP: "Describe a time you guided others through {topic}.",
    QuestionCategory.COLLABORATION: "Tell me about working with others on {topic}.",
    QuestionCategory.COMMUNICATION: "How have you explained {topic} to a non-expert audience?",
    QuestionCategory.CONFLICT: "Describe a disagreement you had about {topic}.",
    QuestionCategory.EXECUTION: "Tell me about delivering work on {topic} under a deadline.",
    QuestionCategory.OWNERSHIP: "Describe work involving {topic} that you owned end to end.",
    QuestionCategory.DOMAIN: "How deep is your experience with {topic} in practice?",
    QuestionCategory.SYSTEM_DESIGN: "Sketch a system involving {topic}; walk through your choices.",
    QuestionCategory.CODING: "Work a small implementation involving {topic} and explain it.",
    QuestionCategory.PRODUCT: "How would you improve {topic} for the business?",
    QuestionCategory.CASE: "Work through a case involving {topic} and propose an approach.",
    QuestionCategory.PORTFOLIO: "Walk me through work you are proud of that relates to {topic}.",
    QuestionCategory.STRATEGY: "How would you shape a strategy around {topic} here?",
    QuestionCategory.CULTURE: "What team environment brings out your best {topic} work?",
    QuestionCategory.MOTIVATION: "What motivates you most about work like {topic}?",
    QuestionCategory.ROLE_SPECIFIC: "How have you handled {topic} so far, and with what results?",
}


def _topic_of(text: str, *, max_words: int = 5) -> str:
    words = normalize_question(text).split()
    return " ".join(words[:max_words]) if words else "the work"


class TestProvider:
    name = "test"

    def __init__(self) -> None:
        self.model = "deterministic-test-model"

    @property
    def configured(self) -> bool:
        return True

    async def extract_profile(self, request: ProviderProfileRequest) -> ProviderProfileResult:
        title = request.role_title.strip()
        seniority = next(
            (level for token, level in _TITLE_SENIORITY if token in title.lower()),
            Seniority.MID,
        )
        jd_spans = [s for s in request.spans.spans if s.kind is Provenance.JOB_DESCRIPTION]
        requirements: list[RequirementDraft] = []
        for position, span in enumerate(jd_spans[:8]):
            lowered = span.text.lower()
            if any(marker in lowered for marker in _OUTCOME_MARKERS):
                kind = RequirementKind.OUTCOME
            elif any(marker in lowered for marker in _RESPONSIBILITY_MARKERS):
                kind = RequirementKind.RESPONSIBILITY
            elif any(word in lowered for word in _TOOL_WORDS):
                kind = RequirementKind.TOOL
            else:
                kind = RequirementKind.MUST_HAVE_SKILL
            if position == 0:
                importance = RequirementImportance.CRITICAL
            elif position <= 2:
                importance = RequirementImportance.HIGH
            else:
                importance = RequirementImportance.MEDIUM
            requirements.append(
                RequirementDraft(
                    kind=kind,
                    text=span.text[:300],
                    importance=importance,
                    evidence_refs=(span.id,),
                )
            )
        competencies = (
            CompetencyDraft(
                name="Technical and domain depth",
                type=CompetencyType.TECHNICAL,
                evidence_refs=tuple(span.id for span in jd_spans[:1]),
            ),
            CompetencyDraft(
                name="Communication and collaboration",
                type=CompetencyType.BEHAVIORAL,
                evidence_refs=(),
            ),
        )
        draft = ProfileExtractionDraft(
            normalized_title=title or "Unspecified role",
            industry=None,
            seniority_inferred=seniority,
            seniority_reasoning_category="title_convention",
            seniority_basis="Seniority keywords detected in the role title convention.",
            requirements=tuple(requirements),
            competencies=competencies,
            ambiguities=("Extraction ran without a job description.",) if not jd_spans else (),
            interview_priorities=(),
        )
        return ProviderProfileResult(provider=self.name, model=self.model, draft=draft)

    async def generate(self, request: ProviderGenerationRequest) -> ProviderGenerationResult:
        profile = request.profile
        req_map: dict[str, Requirement] = {req.id: req for req in profile.requirements}
        comp_map: dict[str, Competency] = {comp.id: comp for comp in profile.competencies}
        ctx_map = {
            span.id: span.text for span in request.spans.spans if span.id.startswith("REQCTX-")
        }

        questions = [
            _question_for_slot(slot, req_map, comp_map, ctx_map, request.follow_ups_max)
            for slot in sorted(request.plan.slots, key=lambda s: s.index)
        ]
        gap_probes = tuple(
            GapProbeDraft(requirement_id=req_id, text=_gap_probe_text(analysis))
            for req_id, analysis in request.gap_analyses
            if analysis.match is MatchLevel.RESUME_GAP and req_id in req_map
        )
        reverse_count = min(3, max(1, request.question_count // 4))
        reverse = tuple(
            ReverseQuestionDraft(
                category=category,
                text=template_for(category, role_title=request.role_title),
            )
            for category in request.reverse_categories[:reverse_count]
        )
        bundle = GenerationBundle(
            questions=tuple(questions), gap_probes=gap_probes, reverse_questions=reverse
        )
        return ProviderGenerationResult(provider=self.name, model=self.model, bundle=bundle)


def _question_for_slot(
    slot: PlanSlot,
    req_map: dict[str, Requirement],
    comp_map: dict[str, Competency],
    ctx_map: dict[str, str],
    follow_ups_max: int,
) -> QuestionDraft:
    """Deterministic grounded question for one plan slot."""
    requirement_refs: tuple[str, ...] = ()
    competency_refs: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = ()
    topic = slot.category.value.replace("_", " ")
    focus = slot.focus_id
    if focus is not None and focus in req_map:
        requirement = req_map[focus]
        requirement_refs = (focus,)
        evidence_refs = requirement.evidence_refs
        topic = _topic_of(requirement.text)
    elif focus is not None and focus in comp_map:
        competency = comp_map[focus]
        competency_refs = (focus,)
        evidence_refs = competency.evidence_refs
        topic = _topic_of(competency.name)
    elif focus is not None and focus in ctx_map:
        evidence_refs = (focus,)
        topic = _topic_of(ctx_map[focus])
    text = _CATEGORY_QUESTION[slot.category].format(topic=topic)
    kinds = (FollowUpKind.CLARIFY, FollowUpKind.DEEPEN, FollowUpKind.CHALLENGE)
    follow_up_texts = (
        f"When you say {topic}, what specifically do you mean?",
        "What trade-offs did you weigh in that situation, and why?",
        f"How would you approach {topic} differently if the constraints doubled?",
    )
    follow_ups = tuple(
        FollowUpDraft(kind=kinds[position % 3], text=follow_up_text)
        for position, follow_up_text in enumerate(follow_up_texts[:follow_ups_max])
    )
    guidance = AnswerGuidance(
        what_it_tests=f"Whether the candidate can discuss {topic} with real ownership.",
        strong_answer_signals=(
            "Specific actions the candidate personally drove",
            "Clear reasoning about trade-offs",
            "Measurable outcomes",
        ),
        common_mistakes=(
            "Speaking in generalities without a concrete example",
            "Hiding their individual contribution inside team outcomes",
        ),
        star_prompts=(
            "Situation: what was the context?",
            "Task: what were you responsible for?",
            "Action: what did you specifically do?",
            "Result: what changed because of it?",
        ),
    )
    return QuestionDraft(
        slot_index=slot.index,
        text=text,
        category=slot.category,
        requirement_refs=requirement_refs,
        competency_refs=competency_refs,
        evidence_refs=evidence_refs,
        follow_ups=follow_ups,
        answer_guidance=guidance,
    )


def _gap_probe_text(analysis: GapAnalysis) -> str:
    missing = ", ".join(analysis.missing_skills[:3]) or "this area"
    return (
        f"The role asks for {missing}, which is not evident in your background. "
        "What related experience would you build on, and how would you ramp up?"
    )
