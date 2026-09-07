# Architecture

## Stack

- **Python 3.13**, **FastAPI**, **Pydantic v2** (typed request/response contracts)
- **OpenAI SDK** (Responses API, `store=false`) with `gpt-5.6-luna`;
  **Google GenAI** `gemini-3.5-flash-lite` as fallback provider
- **PostgreSQL** via **SQLAlchemy 2.x** (async) + **Alembic** migrations
- **Redis** for rate limiting and the provider circuit breaker
- **uv** for dependency management, **Ruff** (line length 100) + **strict mypy**
  for quality, **pytest** + a deterministic provider for tests
- **Prometheus** metrics (bearer-protected `/internal/metrics`), JSON logging

## Component map

```
routes/            HTTP surface (questions, feedback, meta, health, internal)
schemas/           Pydantic v2 request/response enums and models
orchestrator.py    22-step pipeline coordinator (the only entry into generation)
sources/spans.py   Span carving + stable IDs (JD-/RESUME-/COMPANY-/REQCTX-)
profile/           RoleProfile extraction/validation, seniority ladder
coverage/          Coverage planner (rounds, seniority depth, slot mix)
providers/         OpenAI/Gemini/Test providers + router/failover/circuit breaker
guards/            Injection, provenance (company claims), fair-question
pii/shield.py      Resume PII minimization (pre-LLM)
gapprobe.py        Resume-gap classification (never advises fabrication)
dedup/             Near-duplicate question detection
followups.py       Parent/follow-up relevance checks
reverse.py         Reverse (candidate→employer) question generator
question_ids.py    24-hex HMAC question identifiers (anonymous feedback)
rate_limiter.py    HMAC-fingerprinted Redis rate limiting
db/                SQLAlchemy models + session (feedback metadata only)
obs/, middleware/  Prometheus metrics, JSON logs, request context
```

## The 22-step pipeline

`Orchestrator.generate()` executes, in order:

1. Resume PII minimization (if a resume was supplied and minimization is on)
2. Span carving over (minimized resume, JD, company context, custom requirements)
3. Request fingerprint (audit trail id, nothing request-derived is stored)
4. Provider profile extraction (LLM call #1)
5. Output screening of every draft free-text field (injection scanner)
6. One bounded repair call if screening found hostile content
7. Fail-closed `InvalidProviderOutputError` if the repair is still dirty
8. Materialization: unknown REQ/COMP/evidence IDs referenced by the provider
   fail closed — the pipeline never accepts invented identifiers
9. RoundSense: 15 interview rounds × 15/30/45/60/90-minute durations →
   category mix and pacing
10. Coverage planning: requirements/competencies → slots (20 question
    categories, seniority depth exclusions, round focus)
11. Gap analysis per requirement against the minimized resume
    (`strong_match|partial_match|resume_gap|unknown`)
12. Question generation (LLM call #2)
13. Hard validation: slot indexes, reference IDs, evidence spans, non-empty
    text, injection screening — any hard failure triggers one bounded repair
14. Fail-closed rejection if the repair does not validate
15. Fairness soft handling: REVIEW findings are rewritten to job-related
    equivalents or dropped; BLOCKED findings are dropped
16. Provenance check on company claims: unsupported claims are dropped
17. Near-duplicate suppression (later indexes dropped)
18. Gap probes: only verified `resume_gap` requirements, injection- and
    fairness-screened, capped
19. Reverse questions: known categories, screened, capped
20. Zero-question guard: an empty delivery is an error, never a success
21. Coverage map assembly (`covered|partially_covered|uncovered|not_applicable`)
22. Typed response assembly (HMAC question IDs, pipeline notes)

**LLM budget: at most 2 calls + 1 bounded repair per request.** Every
post-provider step is deterministic code, so behavior is auditable.

## What is persisted

Only feedback metadata (`interview_feedback` table: UUID, question ID,
category, timestamp). Job descriptions, resumes, company context, generated
questions, guidance, and full request payloads are never written to the
database, logs, or disk. See [privacy.md](privacy.md).

## Relationship to neenja-ai-tools

`HADO564/neenja-ai-tools` is a separate repository and is not modified by
this project. This backend is self-contained and deployable independently.
