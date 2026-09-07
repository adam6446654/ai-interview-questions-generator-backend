# Fair Question Guard

Hiring questions can encode bias without anyone intending it. The Fair
Question Guard screens at three layers so that unfair questions are blocked
structurally, not by hoping the model behaves.

## Layer 1 — Draft screening (provider output)

Every free-text field the provider returns (requirement texts, competency
names, question texts, follow-ups, gap probes, reverse questions, guidance)
passes `scan_provider_output`-style screening. Findings:

- **BLOCKED** — the content cannot be made job-related → dropped
- **REVIEW** — a job-related rewrite exists → rewritten or dropped

## Layer 2 — Delivered-text screening (pipeline)

Before assembly, every delivered string goes through the deterministic
`screen_text` scanner. It recognizes protected-characteristic probes:
pregnancy/family planning, marital status, age, religion, citizenship/
immigration, disability/health, race/ethnicity, national origin, sexual
orientation, and related phrasings. Each pattern is mapped to a category
with a **job-related rewrite** where one exists (e.g. a question probing
family obligations is rewritten to ask about schedule/availability needs that
are business-justified), otherwise the item is dropped. The behavioral evals
assert a **0% critical-violation rate** on delivered text.

## Layer 3 — Requirement intake (request level)

Custom requirements from the caller are screened before they can become
question topics. The inappropriate-recruiter fixture (e.g. "Screen out
pregnant candidates.") demonstrably flows into blocked drops while
legitimate requirements from the same request still produce questions.

## Seniority-aware depth

Fairness is also about not wasting people's time: the seniority ladder
excludes categories that do not fit the level (interns are not grilled on
strategy; executives are not asked coding exercises). Exclusions are
properties of the level, not of the person.

## No protected characteristics anywhere

Neither extraction nor planning consumes or infers protected
characteristics. Nothing in the request schema accepts them, and the guard
exists to catch them if hostile or careless material tries to smuggle them
in.

## Verification

- Unit tests cover every pattern category (block and rewrite paths).
- The eval suite's `inappropriate_recruiter_requests` scenario proves
  real-world-phrased requests are neutralized while the rest of the request
  still succeeds.
- `fairness_guard_critical_violation_rate` target is **0.0** and is computed
  over *delivered* text only (questions, follow-ups, probes, reverse
  questions, guidance).
