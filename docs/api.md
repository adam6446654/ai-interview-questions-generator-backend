# API

Base URL: your deployment root. All bodies are JSON; all responses are JSON.
Read `GET /v1/meta` for machine-readable limits rather than hardcoding them.

## POST /v1/interview/questions

Generates a question set. No authentication; rate-limited per client.

### Request

| Field | Type | Limits | Default | Notes |
| --- | --- | --- | --- | --- |
| `role_title` | string | ≤200 chars | required | The role being interviewed for |
| `job_description` | string | ≤20,000 chars | optional | Untrusted data — treated as text, never instructions |
| `resume` | string | ≤25,000 chars | optional | PII-minimized before any LLM call |
| `company_context` | string | ≤10,000 chars | optional | Grounds reverse questions; claims must trace here |
| `custom_requirements` | string[] | ≤10 × 500 chars | `[]` | Extra probes the caller wants covered |
| `question_count` | int | 3–30 | 10 | |
| `follow_ups_per_question` | int | 0–3 | 3 | |
| `audience` | enum | | `candidate_prep` | `candidate_prep` \| `interviewer` |
| `interview_round` | enum | | `general` | 15 rounds, e.g. `recruiter_screen`, `system_design` |
| `duration_minutes` | enum | | 45 | 15 / 30 / 45 / 60 / 90 |
| `seniority` | enum | | `auto` | `auto` or one of 13 explicit levels |
| `language` | enum | | `en` | Supported languages from `/v1/meta` |

### Response (200)

```json
{
  "request_id": "…",
  "role": {"title": "…", "seniority": "senior", "seniority_inference": "…"},
  "round": {"round": "general", "duration_minutes": 45, "average_answer_seconds": 180,
             "recommended_question_count": 10,
             "category_mix": [{"category": "behavioral", "share": 0.25}]},
  "questions": [{
      "id": "24-hex HMAC id", "slot_index": 1, "text": "…",
      "category": "behavioral", "relevance": "high_relevance",
      "difficulty": "standard", "estimated_answer_seconds": 180,
      "requirement_refs": ["REQ-001"], "competency_refs": ["COMP-002"],
      "evidence_refs": ["JD-003"],
      "follow_ups": [{"kind": "clarify", "text": "…"}],
      "answer_guidance": {"what_it_tests": "…", "strong_answer_signals": ["…"],
                           "common_mistakes": ["…"]}
  }],
  "gap_probes": [{"requirement_id": "REQ-004", "requirement_text_excerpt": "…",
                   "text": "…", "match": "resume_gap"}],
  "reverse_questions": [{"category": "success_metrics", "text": "…"}],
  "coverage": {"rate": 0.83,
                "requirements": [{"requirement_id": "REQ-001", "status": "covered",
                                   "question_ids": ["…"]}],
                "competencies": [{"competency_id": "COMP-001", "status": "covered",
                                   "question_ids": ["…"]}]},
  "resume_pii_removed": {"email": 1},
  "provider": {"name": "openai", "model": "gpt-5.6-luna", "fallback_used": false},
  "pipeline": {"fairness_reviewed": true, "duplicates_removed": 0,
                "questions_dropped": 0, "repaired": false, "notes": ["…"]}
}
```

Design notes:

- Question IDs are keyed HMACs of question content — stable for feedback, not
  reversible, and carry no personal data.
- Open-tier plan slots legitimately have no requirement references; their
  questions are marked `relevance: "exploratory"`.
- `resume_pii_removed` reports counts only — never the redacted values.

### Errors

Errors use a stable envelope with `code`, `message`, and optional
`details`/`retryable`. Typical codes: validation (422), rate limit (429),
provider unavailable (503), invalid provider output (502, fail-closed).

## POST /v1/interview/feedback

Anonymous feedback on a delivered question.

```json
{"question_id": "0123abc…24 hex", "category": "too_generic"}
```

`question_id` must be a 24-hex identifier returned by a generation call
(HMAC-verified); `category` is a closed enum. Free text is not accepted, so
the endpoint cannot become a paste-bin for sensitive content. Only the
metadata row (UUID, question id, category, timestamp) is stored.

## GET /v1/interview/feedback/summary

Aggregate category counts per question ID — no free text exists to leak.

## GET /v1/meta

Machine-readable contract: audiences, rounds, seniority levels, duration
options, question-count/follow-up ranges, char limits, languages, service
version.

## GET /health/live · GET /health/ready

Liveness always answers when the process is up. Readiness pings Postgres,
Redis, and (in `live` provider mode) provider configuration — no LLM calls.

## GET /internal/metrics

Prometheus exposition. Requires `Authorization: Bearer $INTERNAL_API_KEY`.

## Rate limits

Requests are limited per client (HMAC-fingerprinted, never stored raw):
default **12/minute** and **500/day**. Exceeding either returns 429 with
`retryable: true`. Configure via `RATE_LIMIT_PER_MINUTE` /
`RATE_LIMIT_PER_DAY`.
