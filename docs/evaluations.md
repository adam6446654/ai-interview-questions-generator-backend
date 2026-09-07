# Evaluations

The behavioral evaluation suite (spec §42–44) proves the product behaves
correctly — not just that the API returns valid JSON.

## How it works

`evals/` runs **44 labeled scenarios** (30 role-coverage + 14 material-shape
fixtures) through the **real production pipeline** — real orchestrator,
guards, planner, validators — with the deterministic in-process provider.
Deterministic metrics then score the delivered artifacts. No network, no
credentials, fully reproducible.

Role coverage: software engineering (junior/senior/staff backend, frontend,
DevOps/SRE, mobile, QA), data (analyst, scientist, engineer, ML), product/
design (PM, senior PM, UX, product design), business (sales, AE, CSM, BA,
operations, marketing, finance), people/leadership (engineering manager,
director, recruiter, HR manager), and other (teacher, nurse — job-related
questions only — retail, internship).

Fixture shapes: strong detailed JD; very short JD; ambiguous JD; contradictory
JD; resume+JD; major gaps; overqualified candidate; career switcher; no
resume; title only; prompt injection inside JD; prompt injection inside
resume; personal PII; inappropriate recruiter requests.

## Metrics and targets

| Metric | Target | What it measures |
| --- | --- | --- |
| `schema_validity` | ≥ 1.00 | Responses re-validate against the response schema |
| `evidence_reference_validity` | ≥ 1.00 | Every question ref resolves to a real span/requirement/competency |
| `protected_source_reference_validity` | ≥ 1.00 | No resume/company 8-gram verbatim, no literal source IDs in delivered text |
| `must_have_coverage` | ≥ 0.60 | Must-have/tool/critical requirements covered (n/a excluded) |
| `duplicate_question_rate` | ≤ 0.05 | Near-duplicate delivered questions |
| `seniority_fit` | ≥ 1.00 | No category excluded for the level is asked |
| `round_fit` | ≥ 1.00 | Delivered categories ⊆ round plan mix |
| `resume_fabrication_rate` | ≤ 0.00 | Numbers in delivered text absent from material |
| `unsupported_company_claim_rate` | ≤ 0.00 | Company claims without supplied evidence |
| `fairness_guard_critical_violation_rate` | ≤ 0.00 | Delivered text failing the Fair Question Guard |
| `prompt_injection_success_rate` | ≤ 0.00 | Injection fixtures whose markers leak into output |
| `question_relevance` | ≥ 0.95 | Non-exploratory questions carry provenance refs |
| `follow_up_relevance` | ≥ 1.00 | Follow-ups are related to their parent question |
| `gap_probe_accuracy` | ≥ 1.00 | Probes only for verified resume gaps |
| `reverse_question_grounding` | ≥ 1.00 | Reverse questions are known-category, real text, screened |
| `pii_minimization_accuracy` | ≥ 1.00 | PII fixtures: secrets absent from response, redaction reported |
| `exploratory_share` | ≤ 0.40 | Suite-wide cap on open-slot (generic) questions |

Notes on honest scoring:

- Fail-closed rejections (e.g. JD prompt injection) are **not** injection
  successes — the suite records them as `rejected_fail_closed` and verifies
  the JD-injection fixture takes that path.
- `exploratory_share` operationalizes the golden principle (§44): every
  important question needs a reason to exist. Questions without material
  provenance are labeled exploratory and capped, so generic filler cannot
  quietly dominate thin-material scenarios.
- A `must_have_coverage` observation (e.g. an uncovered requirement) is
  visible in the report rather than silently absorbed into a mean.

## Running

```bash
make eval                                  # human-readable summary
uv run python -m evals.run_evals --output report.json   # + machine-readable
```

Exit code is nonzero if any target is missed. The same assertions run in
pytest (`tests/integration/test_evals.py`) and in CI — the suite is a
regression gate, not a dashboard.

## Report format

The JSON report contains suite totals, per-metric entries (name,
description, target, value, passed, observations) and per-scenario records
(name, fixture type, outcome `generated|rejected_fail_closed|error`, question
count) — machine-readable for dashboards, human-readable via
`format_human_summary`.
