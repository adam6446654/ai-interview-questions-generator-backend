# neenja-ai-interview-questions-generator-backend

Free, privacy-first **AI Interview Questions Generator** backend. It turns a
role title, a job description, an optional resume, and optional company
context into grounded, diverse, seniority-aware interview questions — for
**candidate prep** (know what to expect and how to prepare) and for
**interviewers** (plan a structured round). It never scripts live answers and
contains no live-interview cueing functionality of any kind.

> **Repository note:** `HADO564/neenja-ai-tools` is a separate repository and
> is **not** modified by this project. This service is standalone.

## Why it is different

Every question carries provenance. The pipeline extracts stable requirement
and competency IDs from your material, binds each question to those IDs and
to evidence spans, and refuses to invent anything it cannot trace:

- **No fabricated experience**: resumes are span-mapped; questions probe what
  is there, gap probes only flag verified gaps and never advise fabrication.
- **No hallucinated company facts**: company context is span-mapped; claims
  the material does not support are dropped.
- **No redacted-value leakage**: resumes are PII-minimized *before* any LLM
  call; redacted values are never returned or logged.
- **Fair questions, structurally**: a three-layer Fair Question Guard blocks
  protected-characteristic probes and rewrites mappable ones to job-related
  equivalents.
- **Hostile material fails closed**: prompt injection in a JD/resume is
  screened, repaired once, then the request is rejected — never answered.

## Endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/v1/interview/questions` | none (rate-limited) | Generate a question set |
| POST | `/v1/interview/feedback` | none (rate-limited) | Feedback on a question ID (24-hex HMAC id, category only) |
| GET | `/v1/interview/feedback/summary` | none | Aggregate feedback counts |
| GET | `/v1/meta` | none | Machine-readable limits, rounds, seniorities |
| GET | `/health/live` | none | Liveness |
| GET | `/health/ready` | none | Readiness (DB, Redis, provider config) |
| GET | `/internal/metrics` | Bearer `INTERNAL_API_KEY` | Prometheus metrics |

`GET /v1/meta` is the source of truth for request limits — clients should read
it rather than hardcoding.

## Quickstart (no credentials needed)

```bash
make install          # uv sync --frozen
make run              # PROVIDER_MODE=test, deterministic provider
curl -s -X POST http://127.0.0.1:8000/v1/interview/questions \
  -H 'content-type: application/json' \
  -d '{"role_title":"Senior Backend Engineer","question_count":5}'
```

The `test` provider mode runs a deterministic in-process provider: identical
input yields identical output, so local runs, tests, and CI never touch the
network or need API keys.

## Development

```bash
make install        # uv sync --frozen
make lint           # ruff check .
make format         # ruff format .
make format-check   # CI's format gate
make typecheck      # mypy src evals tests (strict)
make test           # pytest (unit + integration; live tests skip without keys)
make eval           # behavioral evals (spec §42-44 metrics)
make check          # everything above
make migrate        # alembic upgrade head
make docker-up      # api + postgres + redis via compose
```

Every Make target shows the raw `uv` command it wraps; Make itself is never
required.

## Configuration

Copy `.env.example` to `.env`. Highlights: `PROVIDER_MODE=test|live`,
`OPENAI_API_KEY`/`GEMINI_API_KEY`, `DATABASE_URL`, `REDIS_URL`,
`RATE_LIMIT_PER_MINUTE`/`RATE_LIMIT_PER_DAY`,
`RESUME_PII_MINIMIZATION_ENABLED` (default `true`). Production startup
refuses to boot without `ALLOWED_ORIGINS`, a real `QUESTION_ID_SECRET`,
`INTERNAL_API_KEY`, and at least one provider key. Never commit real keys.

## Docs

- [docs/architecture.md](docs/architecture.md) — components and the 22-step pipeline
- [docs/api.md](docs/api.md) — endpoints, schemas, errors, rate limits
- [docs/interview-coverage-engine.md](docs/interview-coverage-engine.md) — REQ/COMP IDs, evidence traces, coverage map
- [docs/provider-failover.md](docs/provider-failover.md) — OpenAI → Gemini → fail-closed, circuit breaker
- [docs/fair-question-guard.md](docs/fair-question-guard.md) — three-layer fairness architecture
- [docs/privacy.md](docs/privacy.md) — PII minimization, data-not-persisted guarantees
- [docs/security.md](docs/security.md) — abuse controls, injection defense, logging rules
- [docs/evaluations.md](docs/evaluations.md) — behavioral eval suite and metric targets

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md); contributors are listed in
[CONTRIBUTORS.md](CONTRIBUTORS.md).

## License

Proprietary — © neenja. All rights reserved.
