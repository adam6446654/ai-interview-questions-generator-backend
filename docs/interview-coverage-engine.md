# Interview Coverage Engine

The Coverage Engine is what keeps questions honest: every question exists
because a piece of material asked for it.

## Stable identifiers

Spans and profile entities get deterministic IDs:

| Prefix | Source | Example |
| --- | --- | --- |
| `JD-` | Job description | `JD-003` |
| `RESUME-` | (Minimized) resume | `RESUME-001` |
| `COMPANY-` | Company context | `COMPANY-002` |
| `REQCTX-` | Caller's custom requirements | `REQCTX-001` |
| `REQ-` | Extracted requirement | `REQ-001` |
| `COMP-` | Extracted competency | `COMP-001` |

Requirements carry a kind (`must_have_skill`, `tool`, `responsibility`,
`outcome`, `domain`, …), an importance (`critical`, `high`, `medium`,
`nice_to_have`), and evidence references back to spans. Competencies carry a
type (`technical`, `domain`, `behavioral`, `leadership`, …).

**Fail-closed materialization:** if the provider references a REQ/COMP/evidence
ID that does not exist in the materialized state, the request is rejected. The
pipeline never lets a model invent an identifier and have it silently pass.

## EvidenceTrace

Every generated question may cite `requirement_refs`, `competency_refs`, and
`evidence_refs`. Validators check:

- referenced IDs exist (hard failure otherwise),
- evidence spans exist in the current span collection,
- text is non-empty and passes injection screening.

Relevance tiers are explicit and honest: `high_relevance`,
`medium_relevance`, `exploratory`. There are **no fabricated probabilities** —
an open plan slot (material was thin) is labeled `exploratory`, not dressed up
as a grounded question.

## Coverage map

The response carries a per-requirement and per-competency status:

| Status | Meaning |
| --- | --- |
| `covered` | ≥1 delivered question cites it |
| `partially_covered` | Cited, but depth/seniority mix suggests partial treatment |
| `uncovered` | Nothing delivered addresses it |
| `not_applicable` | Excluded by seniority depth or round focus |

The coverage map plus `pipeline.notes` make every omission explainable.

## Question Diversity

Twenty question categories (behavioral, technical, situational,
system_design, coding, role_specific, collaboration, motivation, ownership,
leadership, strategy, culture, communication, problem_solving, learning,
conflict, prioritization, feedback, domain, process). The planner expands the
round's category mix across slots, and a near-duplicate detector (token
similarity) drops later duplicates so a question set never hammers one theme.

## RoundSense

Fifteen interview rounds (recruiter screen, hiring manager, technical, coding,
system design, behavioral, product, case study, portfolio, cross-functional,
leadership, culture, executive, final round, general) × five durations
(15/30/45/60/90 minutes). Each combination yields a category mix, a
recommended question count, and per-question answer-time budgets that sum to
the session length.

## Seniority ladder

Thirteen levels from `intern` to `executive`. Each depth excludes categories
that would be unfair or useless at that level — e.g. interns are not asked
strategy/leadership questions; executives are not asked coding or system
design exercises. `seniority: auto` infers the level from the title and
reports its inference in `role.seniority_inference`. The ladder never
considers protected characteristics.

## Follow-up trees

Each question can carry up to three follow-ups in three kinds: `clarify`
(nail down what the candidate claims), `deepen` (pressure-test depth),
`challenge` (probe the hard edge case). A relevance check ties every
delivered follow-up to its parent, so follow-ups never drift into unrelated
grilling.

## GapProbe

Each requirement is classified against the (minimized) resume as
`strong_match`, `partial_match`, `resume_gap`, or `unknown`. Probes are
generated **only** for verified `resume_gap` requirements, are capped, and are
phrased as preparation aids ("what related experience would you build on?").
The product never advises fabricating experience.

## Resume-triggered questions

Resume spans feed question slots directly (evidence `RESUME-xxx`), so
candidates get questions about their actual work. The pipeline cannot invent
accomplishments: resume-fabrication is a hard validator — numbers or claims in
delivered text that do not trace to supplied material fail the request.
