"""Role Profile: the structured understanding a question set is built on.

Providers return *unkeyed* extraction drafts; this module assigns stable
``REQ-xxx`` / ``COMP-xxx`` IDs deterministically, validates evidence
references against the span collection, and freezes the profile. IDs are
assigned in provider order, which is deterministic for the same input.
"""

from pydantic import BaseModel, ConfigDict, Field

from interview_generator.errors import InvalidProviderOutputError
from interview_generator.schemas.enums import (
    CompetencyType,
    Provenance,
    RequirementImportance,
    RequirementKind,
    Seniority,
)
from interview_generator.sources.spans import SpanCollection


class Requirement(BaseModel):
    """One extracted JD requirement, addressable as ``REQ-xxx``."""

    model_config = ConfigDict(frozen=True)

    id: str
    kind: RequirementKind
    text: str
    importance: RequirementImportance
    evidence_refs: tuple[str, ...]
    evidence_provenance: Provenance


class Competency(BaseModel):
    """One extracted competency, addressable as ``COMP-xxx``."""

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    type: CompetencyType
    evidence_refs: tuple[str, ...]
    evidence_provenance: Provenance


class SeniorityInference(BaseModel):
    """Evidence-based seniority inference (never from protected traits)."""

    seniority: Seniority
    reasoning_category: str  # e.g. "explicit_in_jd", "scope_of_responsibilities"
    basis: str


class RoleProfile(BaseModel):
    """Complete structured understanding of the role for this request."""

    normalized_title: str
    industry: str | None
    seniority: Seniority
    seniority_inference: SeniorityInference | None
    requirements: tuple[Requirement, ...] = ()
    competencies: tuple[Competency, ...] = ()
    responsibilities: tuple[str, ...] = ()
    outcomes: tuple[str, ...] = ()
    tools: tuple[str, ...] = ()
    ambiguities: tuple[str, ...] = ()
    resume_gaps: tuple[str, ...] = ()
    interview_priorities: tuple[str, ...] = ()

    def requirement(self, req_id: str) -> Requirement | None:
        return self._req_index.get(req_id)

    def competency(self, comp_id: str) -> Competency | None:
        return self._comp_index.get(comp_id)

    @property
    def _req_index(self) -> dict[str, Requirement]:
        return {r.id: r for r in self.requirements}

    @property
    def _comp_index(self) -> dict[str, Competency]:
        return {c.id: c for c in self.competencies}

    @property
    def critical_requirement_ids(self) -> list[str]:
        """Requirements a coverage plan must never starve."""
        return [
            r.id
            for r in self.requirements
            if r.importance in (RequirementImportance.CRITICAL, RequirementImportance.HIGH)
            and r.kind in (RequirementKind.MUST_HAVE_SKILL, RequirementKind.RESPONSIBILITY)
        ]


class RequirementDraft(BaseModel):
    """Provider-shaped requirement before ID assignment/validation."""

    model_config = ConfigDict(frozen=True)

    kind: RequirementKind
    text: str = Field(min_length=3, max_length=300)
    importance: RequirementImportance
    evidence_refs: tuple[str, ...] = ()


class CompetencyDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=2, max_length=120)
    type: CompetencyType
    evidence_refs: tuple[str, ...] = ()


class ProfileExtractionDraft(BaseModel):
    """Raw provider extraction output (no IDs yet; untrusted refs)."""

    model_config = ConfigDict(frozen=True)

    normalized_title: str = Field(min_length=2, max_length=200)
    industry: str | None = None
    seniority_inferred: Seniority | None = None
    seniority_reasoning_category: str | None = Field(default=None, max_length=80)
    seniority_basis: str | None = Field(default=None, max_length=300)
    requirements: tuple[RequirementDraft, ...] = Field(default=(), max_length=40)
    competencies: tuple[CompetencyDraft, ...] = Field(default=(), max_length=40)
    ambiguities: tuple[str, ...] = Field(default=(), max_length=12)
    interview_priorities: tuple[str, ...] = Field(default=(), max_length=12)

    def validate_references(self, spans: SpanCollection) -> None:
        """Reject drafts citing spans that do not exist."""
        known = {span.id for span in spans.spans}
        for req in self.requirements:
            unknown = [ref for ref in req.evidence_refs if ref not in known]
            if unknown:
                raise InvalidProviderOutputError(
                    "Extraction referenced unknown source spans.",
                    details={"unknown_refs": unknown[:5]},
                )
        for comp in self.competencies:
            unknown = [ref for ref in comp.evidence_refs if ref not in known]
            if unknown:
                raise InvalidProviderOutputError(
                    "Extraction referenced unknown source spans.",
                    details={"unknown_refs": unknown[:5]},
                )


def _provenance_for_refs(spans: SpanCollection, refs: tuple[str, ...]) -> Provenance:
    for ref in refs:
        span = spans.by_id(ref)
        if span is not None:
            return span.kind
    return Provenance.ROLE_GENERALIZATION


def materialize_profile(
    draft: ProfileExtractionDraft,
    spans: SpanCollection,
    *,
    fallback_seniority: Seniority,
) -> RoleProfile:
    """Assign stable IDs, freeze evidence, and build the RoleProfile."""
    draft.validate_references(spans)
    requirements = tuple(
        Requirement(
            id=f"REQ-{i:03d}",
            kind=req.kind,
            text=req.text,
            importance=req.importance,
            evidence_refs=req.evidence_refs,
            evidence_provenance=_provenance_for_refs(spans, req.evidence_refs),
        )
        for i, req in enumerate(draft.requirements, start=1)
    )
    competencies = tuple(
        Competency(
            id=f"COMP-{i:03d}",
            name=comp.name,
            type=comp.type,
            evidence_refs=comp.evidence_refs,
            evidence_provenance=_provenance_for_refs(spans, comp.evidence_refs),
        )
        for i, comp in enumerate(draft.competencies, start=1)
    )
    inference: SeniorityInference | None = None
    if draft.seniority_inferred is not None:
        inference = SeniorityInference(
            seniority=draft.seniority_inferred,
            reasoning_category=draft.seniority_reasoning_category or "default_generalization",
            basis=draft.seniority_basis or "No explicit seniority signal; defaulted.",
        )
    return RoleProfile(
        normalized_title=draft.normalized_title,
        industry=draft.industry,
        seniority=draft.seniority_inferred or fallback_seniority,
        seniority_inference=inference,
        requirements=requirements,
        competencies=competencies,
        responsibilities=tuple(
            r.text for r in requirements if r.kind is RequirementKind.RESPONSIBILITY
        ),
        outcomes=tuple(r.text for r in requirements if r.kind is RequirementKind.OUTCOME),
        tools=tuple(r.text for r in requirements if r.kind is RequirementKind.TOOL),
        ambiguities=draft.ambiguities,
        interview_priorities=draft.interview_priorities,
    )
