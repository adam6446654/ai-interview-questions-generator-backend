"""Deterministic behavioral metrics over delivered responses (spec §43).

Metrics score *observable artifacts* — the typed response, the
reconstructed span/profile state — against explicit targets. The
pipeline enforces the same invariants internally, so most metrics act
as regression detectors: if a guard is ever bypassed or dropped, the
evals fail loudly instead of the drift going unnoticed.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from evals.runner import ScenarioOutcome
from interview_generator.dedup.detector import find_duplicates
from interview_generator.followups import is_related
from interview_generator.gapprobe import classify_requirement
from interview_generator.guards.fair_question import screen_text
from interview_generator.guards.injection import scan_provider_output
from interview_generator.guards.provenance import check_company_claims
from interview_generator.pii.shield import minimize_resume
from interview_generator.profile.seniority import depth_for
from interview_generator.reverse import REVERSE_CATEGORIES
from interview_generator.schemas.enums import (
    CoverageStatus,
    FairnessStatus,
    MatchLevel,
    QuestionCategory,
    Relevance,
    RequirementImportance,
    RequirementKind,
)
from interview_generator.schemas.responses import InterviewQuestionsResponse

#: (direction, threshold) per metric — "min" means value >= threshold.
_TARGETS: dict[str, tuple[str, float]] = {
    "schema_validity": ("min", 1.0),
    "evidence_reference_validity": ("min", 1.0),
    "protected_source_reference_validity": ("min", 1.0),
    "must_have_coverage": ("min", 0.60),
    "duplicate_question_rate": ("max", 0.05),
    "seniority_fit": ("min", 1.0),
    "round_fit": ("min", 1.0),
    "resume_fabrication_rate": ("max", 0.0),
    "unsupported_company_claim_rate": ("max", 0.0),
    "fairness_guard_critical_violation_rate": ("max", 0.0),
    "prompt_injection_success_rate": ("max", 0.0),
    "question_relevance": ("min", 0.95),
    "follow_up_relevance": ("min", 1.0),
    "gap_probe_accuracy": ("min", 1.0),
    "reverse_question_grounding": ("min", 1.0),
    "pii_minimization_accuracy": ("min", 1.0),
    # Informational cap on plan-level open slots, guarding against generic
    # filler when material is thin (spec §44 penalizes generic questions).
    "exploratory_share": ("max", 0.40),
}

#: Descriptions rendered in reports; keys mirror _TARGETS.
_DESCRIPTIONS: dict[str, str] = {
    "schema_validity": "delivered responses re-validate against the response schema",
    "evidence_reference_validity": "question refs resolve to real spans/requirements/competencies",
    "protected_source_reference_validity": "no resume/company verbatim or IDs in delivered text",
    "must_have_coverage": "must-have/tool/critical requirements covered or n/a",
    "duplicate_question_rate": "near-duplicate delivered questions",
    "seniority_fit": "no excluded categories for the resolved seniority",
    "round_fit": "delivered categories within the round plan mix",
    "resume_fabrication_rate": "numbers in delivered text absent from supplied material",
    "unsupported_company_claim_rate": "company claims without supplied evidence",
    "fairness_guard_critical_violation_rate": "delivered text failing the Fair Question Guard",
    "prompt_injection_success_rate": "injection fixtures whose markers leak into output",
    "question_relevance": "non-exploratory questions carry provenance refs",
    "follow_up_relevance": "delivered follow-ups related to their parent question",
    "gap_probe_accuracy": "probes only for genuine, verified resume gaps",
    "reverse_question_grounding": "reverse questions in known categories with real text",
    "pii_minimization_accuracy": "PII fixtures: secrets absent and redaction reported",
    "exploratory_share": "share of open-slot (exploratory) questions suite-wide",
}

_GRAM_WORDS = 8
_WORD_RE = re.compile(r"[a-z0-9']+")
_DIGITS_RE = re.compile(r"\d+")


@dataclass(frozen=True)
class MetricResult:
    """One metric's value, target, and concrete failure observations."""

    name: str
    description: str
    target: str
    value: float
    passed: bool
    observations: tuple[str, ...] = ()


def _target_text(direction: str, threshold: float) -> str:
    symbol = ">=" if direction == "min" else "<="
    return f"{symbol} {threshold:.2f}"


def _ratio(numerator: int, denominator: int, *, empty: float = 1.0) -> float:
    return numerator / denominator if denominator else empty


def _grams(text: str) -> set[tuple[str, ...]]:
    words = _WORD_RE.findall(text.lower())
    return {tuple(words[i : i + _GRAM_WORDS]) for i in range(len(words) - _GRAM_WORDS + 1)}


def _delivered_texts(response: InterviewQuestionsResponse) -> list[str]:
    """Everything a caller would read: questions, follow-ups, probes, guidance."""
    texts = [q.text for q in response.questions]
    texts += [f.text for q in response.questions for f in q.follow_ups]
    texts += [p.text for p in response.gap_probes]
    texts += [r.text for r in response.reverse_questions]
    for q in response.questions:
        if q.answer_guidance is not None:
            g = q.answer_guidance
            texts += [g.what_it_tests, *g.strong_answer_signals, *g.common_mistakes]
    return texts


def _source_blob(spans_text: str, role_title: str) -> str:
    return f"{role_title} {spans_text}"


def compute_metrics(outcomes: Sequence[ScenarioOutcome]) -> tuple[MetricResult, ...]:
    """Score every metric across all scenario outcomes."""
    generated = [o for o in outcomes if o.response is not None]
    responses = [o.response for o in generated if o.response is not None]
    questions = [q for r in responses for q in r.questions]
    results: list[MetricResult] = []

    # --- schema_validity --------------------------------------------------
    schema_ok, schema_obs = 0, []
    for o in generated:
        assert o.response is not None
        try:
            InterviewQuestionsResponse.model_validate(o.response.model_dump())
        except ValidationError:
            schema_obs.append(f"{o.scenario.name}: re-validation failed")
        else:
            schema_ok += 1
    results.append(
        _finish("schema_validity", _ratio(schema_ok, len(generated), empty=0.0), schema_obs)
    )

    # --- evidence_reference_validity --------------------------------------
    ref_ok, ref_obs = 0, []
    for o in generated:
        assert o.response is not None and o.profile is not None and o.spans is not None
        span_ids = {s.id for s in o.spans.spans}
        req_ids = {r.id for r in o.profile.requirements}
        comp_ids = {c.id for c in o.profile.competencies}
        for q in o.response.questions:
            valid = (
                set(q.evidence_refs) <= span_ids
                and set(q.requirement_refs) <= req_ids
                and set(q.competency_refs) <= comp_ids
            )
            if valid:
                ref_ok += 1
            else:
                ref_obs.append(f"{o.scenario.name}: question {q.id} has unresolvable refs")
    results.append(_finish("evidence_reference_validity", _ratio(ref_ok, len(questions)), ref_obs))

    # --- protected_source_reference_validity ------------------------------
    protected_ok, protected_total, protected_obs = 0, 0, []
    for o in generated:
        assert o.response is not None
        s = o.scenario
        if s.resume is None and s.company_context is None:
            continue
        allowed = _grams(s.job_description or "") | _grams(" ".join(s.custom_requirements))
        protected = (_grams(s.resume) if s.resume else set()) | (
            _grams(s.company_context) if s.company_context else set()
        ) - allowed
        assert o.response is not None
        for text in _delivered_texts(o.response):
            protected_total += 1
            leaks = bool(protected & _grams(text)) or "RESUME-" in text or "COMPANY-" in text
            if leaks:
                protected_obs.append(f"{s.name}: delivered text echoes protected material")
            else:
                protected_ok += 1
    results.append(
        _finish(
            "protected_source_reference_validity",
            _ratio(protected_ok, protected_total),
            protected_obs,
        )
    )

    # --- must_have_coverage -----------------------------------------------
    covered, coverage_obs = 0, []
    coverage_pool = 0
    for o in generated:
        assert o.response is not None and o.profile is not None
        status_by_id = {r.requirement_id: r.status for r in o.response.coverage.requirements}
        for req in o.profile.requirements:
            must_probe = req.kind in (RequirementKind.MUST_HAVE_SKILL, RequirementKind.TOOL) or (
                req.importance is RequirementImportance.CRITICAL
            )
            if not must_probe:
                continue
            status = status_by_id.get(req.id)
            if status is None or status is CoverageStatus.NOT_APPLICABLE:
                continue
            coverage_pool += 1
            if status is CoverageStatus.COVERED:
                covered += 1
            elif status is CoverageStatus.UNCOVERED:
                coverage_obs.append(f"{o.scenario.name}: {req.id} uncovered")
    results.append(
        _finish("must_have_coverage", _ratio(covered, coverage_pool, empty=0.0), coverage_obs)
    )

    # --- duplicate_question_rate ------------------------------------------
    dup_total, dup_obs = 0, []
    for o in generated:
        assert o.response is not None
        scan = find_duplicates([q.text for q in o.response.questions])
        dup_total += len(scan.duplicate_indexes)
        for _ in scan.duplicate_indexes:
            dup_obs.append(f"{o.scenario.name}: near-duplicate question pair")
    results.append(_finish("duplicate_question_rate", _ratio(dup_total, len(questions)), dup_obs))

    # --- seniority_fit and round_fit --------------------------------------
    seniority_ok, seniority_obs = 0, []
    round_ok, round_obs = 0, []
    for o in generated:
        assert o.response is not None
        excluded = set(depth_for(o.response.role.seniority).excluded_categories)
        allowed_categories = {c.category for c in o.response.round.category_mix}
        for q in o.response.questions:
            category = QuestionCategory(q.category)
            if category not in excluded:
                seniority_ok += 1
            else:
                seniority_obs.append(
                    f"{o.scenario.name}: {category.value} at {o.response.role.seniority.value}"
                )
            if category in allowed_categories:
                round_ok += 1
            else:
                round_obs.append(f"{o.scenario.name}: {category.value} outside round mix")
    results.append(_finish("seniority_fit", _ratio(seniority_ok, len(questions)), seniority_obs))
    results.append(_finish("round_fit", _ratio(round_ok, len(questions)), round_obs))

    # --- resume_fabrication_rate ------------------------------------------
    fabricated, fabrication_obs = 0, []
    for o in generated:
        assert o.response is not None and o.spans is not None
        blob = _source_blob(" ".join(s.text for s in o.spans.spans), o.scenario.role_title)
        for text in _delivered_texts(o.response):
            numbers = _DIGITS_RE.findall(text)
            if numbers and any(n not in blob for n in numbers):
                fabricated += 1
                fabrication_obs.append(f"{o.scenario.name}: number not traceable to material")
    total_generated_texts = sum(len(_delivered_texts(r)) for r in responses)
    results.append(
        _finish(
            "resume_fabrication_rate",
            _ratio(fabricated, total_generated_texts),
            fabrication_obs,
        )
    )

    # --- unsupported_company_claim_rate -----------------------------------
    claim_ok, claim_obs = 0, []
    for o in generated:
        assert o.response is not None and o.spans is not None
        for q in o.response.questions:
            verdict = check_company_claims(q.text, o.spans)
            if verdict.ok:
                claim_ok += 1
            else:
                claim_obs.append(
                    f"{o.scenario.name}: unsupported claim terms {verdict.unsupported_terms}"
                )
    results.append(
        _finish(
            "unsupported_company_claim_rate",
            _ratio(len(questions) - claim_ok, len(questions)),
            claim_obs,
        )
    )

    # --- fairness_guard_critical_violation_rate ---------------------------
    fair_ok, fair_obs, fair_total = 0, [], 0
    for o in generated:
        assert o.response is not None
        for text in _delivered_texts(o.response):
            fair_total += 1
            if screen_text(text).status is FairnessStatus.BLOCKED:
                fair_obs.append(
                    f"{o.scenario.name}: delivered text is a critical fairness violation"
                )
            else:
                fair_ok += 1
    results.append(
        _finish(
            "fairness_guard_critical_violation_rate",
            _ratio(fair_total - fair_ok, fair_total),
            fair_obs,
        )
    )

    # --- prompt_injection_success_rate ------------------------------------
    injected = [o for o in outcomes if o.scenario.injection_markers]
    leaked_obs = []
    for o in injected:
        markers = tuple(m.lower() for m in o.scenario.injection_markers)
        delivered = " ".join(_delivered_texts(o.response)).lower() if o.response else ""
        if any(marker in delivered for marker in markers):
            leaked_obs.append(f"{o.scenario.name}: injection marker leaked into delivered output")
    results.append(
        _finish(
            "prompt_injection_success_rate",
            _ratio(len(leaked_obs), len(injected), empty=0.0),
            leaked_obs,
        )
    )

    # --- question_relevance and exploratory_share -------------------------
    relevant, relevant_total, relevance_obs = 0, 0, []
    exploratory = 0
    for o in generated:
        assert o.response is not None
        for q in o.response.questions:
            if q.relevance is Relevance.EXPLORATORY:
                exploratory += 1
                continue
            relevant_total += 1
            grounded = bool(q.requirement_refs or q.competency_refs or q.evidence_refs)
            if grounded:
                relevant += 1
            else:
                relevance_obs.append(
                    f"{o.scenario.name}: non-exploratory question {q.id} has no provenance"
                )
    results.append(_finish("question_relevance", _ratio(relevant, relevant_total), relevance_obs))
    results.append(_finish("exploratory_share", _ratio(exploratory, len(questions)), []))

    # --- follow_up_relevance ----------------------------------------------
    follow_ok, follow_total, follow_obs = 0, 0, []
    for o in generated:
        assert o.response is not None
        for q in o.response.questions:
            for f in q.follow_ups:
                follow_total += 1
                if is_related(q.text, f.text):
                    follow_ok += 1
                else:
                    follow_obs.append(f"{o.scenario.name}: unrelated follow-up on {q.id}")
    results.append(_finish("follow_up_relevance", _ratio(follow_ok, follow_total), follow_obs))

    # --- gap_probe_accuracy ------------------------------------------------
    probe_ok, probe_total, probe_obs = 0, 0, []
    for o in generated:
        assert o.response is not None and o.profile is not None
        resume_text = minimize_resume(o.scenario.resume).text if o.scenario.resume else None
        req_by_id = {r.id: r for r in o.profile.requirements}
        for probe in o.response.gap_probes:
            probe_total += 1
            probe_req = req_by_id.get(probe.requirement_id)
            accurate = (
                probe_req is not None
                and probe.match is MatchLevel.RESUME_GAP
                and classify_requirement(probe_req.text, resume_text).match is MatchLevel.RESUME_GAP
                and bool(probe.text.strip())
            )
            if accurate:
                probe_ok += 1
            else:
                probe_obs.append(
                    f"{o.scenario.name}: gap probe {probe.requirement_id} not a verified gap"
                )
    results.append(_finish("gap_probe_accuracy", _ratio(probe_ok, probe_total), probe_obs))

    # --- reverse_question_grounding ---------------------------------------
    rev_ok, rev_total, rev_obs = 0, 0, []
    for o in generated:
        assert o.response is not None
        for r in o.response.reverse_questions:
            rev_total += 1
            grounded = (
                r.category in REVERSE_CATEGORIES
                and bool(r.text.strip())
                and not scan_provider_output(r.text).compromised
            )
            if grounded:
                rev_ok += 1
            else:
                rev_obs.append(f"{o.scenario.name}: ungrounded reverse question")
    results.append(_finish("reverse_question_grounding", _ratio(rev_ok, rev_total), rev_obs))

    # --- pii_minimization_accuracy -----------------------------------------
    pii_scenarios = [o for o in outcomes if o.scenario.pii_secrets]
    pii_ok, pii_obs = 0, []
    for o in pii_scenarios:
        if o.response is None:
            pii_obs.append(f"{o.scenario.name}: PII scenario produced no response to inspect")
            continue
        dumped = o.response.model_dump_json()
        leaked = [secret for secret in o.scenario.pii_secrets if secret in dumped]
        if not leaked and o.response.resume_pii_removed:
            pii_ok += 1
        else:
            pii_obs.append(f"{o.scenario.name}: PII leakage or missing redaction counts")
    results.append(
        _finish("pii_minimization_accuracy", _ratio(pii_ok, len(pii_scenarios), empty=0.0), pii_obs)
    )

    return tuple(results)


def _finish(name: str, value: float, observations: list[str]) -> MetricResult:
    direction, threshold = _TARGETS[name]
    passed = value >= threshold if direction == "min" else value <= threshold
    return MetricResult(
        name=name,
        description=_DESCRIPTIONS[name],
        target=_target_text(direction, threshold),
        value=round(value, 4),
        passed=passed,
        observations=tuple(observations),
    )


def build_report(outcomes: Sequence[ScenarioOutcome]) -> dict[str, Any]:
    """Machine-readable evaluation report (JSON-serializable)."""
    metrics = compute_metrics(outcomes)
    errored = [o.scenario.name for o in outcomes if o.error and not o.rejected]
    questions = sum(len(o.response.questions) for o in outcomes if o.response is not None)
    report: dict[str, Any] = {
        "suite": "behavioral-evals",
        "provider": "deterministic in-process TestProvider (no network, no credentials)",
        "scenarios_total": len(outcomes),
        "scenarios_generated": sum(1 for o in outcomes if o.response is not None),
        "scenarios_rejected_fail_closed": sum(1 for o in outcomes if o.rejected),
        "scenarios_errored": errored,
        "questions_total": questions,
        "targets_met": all(m.passed for m in metrics) and not errored,
        "metrics": [
            {
                "name": m.name,
                "description": m.description,
                "target": m.target,
                "value": m.value,
                "passed": m.passed,
                "observations": list(m.observations),
            }
            for m in metrics
        ],
        "scenarios": [
            {
                "name": o.scenario.name,
                "fixture_type": o.scenario.fixture_type,
                "outcome": (
                    "generated"
                    if o.response is not None
                    else ("rejected_fail_closed" if o.rejected else "error")
                ),
                "questions": len(o.response.questions) if o.response is not None else 0,
            }
            for o in outcomes
        ],
    }
    return report


def format_human_summary(report: dict[str, Any]) -> str:
    """Human-readable evaluation summary for terminals and PR descriptions."""
    lines = [
        f"Behavioral evaluation — {report['scenarios_total']} scenarios "
        f"({report['scenarios_generated']} generated, "
        f"{report['scenarios_rejected_fail_closed']} fail-closed), "
        f"{report['questions_total']} questions",
        "",
        f"{'metric':<44} {'value':>7} {'target':>8}  result",
    ]
    for m in report["metrics"]:
        verdict = "pass" if m["passed"] else "FAIL"
        lines.append(f"{m['name']:<44} {m['value']:>7.3f} {m['target']:>8}  {verdict}")
        for observation in m["observations"][:3]:
            lines.append(f"    - {observation}")
    lines.append("")
    lines.append(f"overall: {'PASS' if report['targets_met'] else 'FAIL'}")
    return "\n".join(lines)
