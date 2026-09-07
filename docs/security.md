# Security

## Threat model in one line

Untrusted text (JD, resume, company context, custom requirements) meets a
powerful LLM; the service must deliver only content that is traceable to the
caller's material and never let the text control the system.

## Prompt-injection defense

JD/resume/company text is data, never instructions:

- **Layer 1 — span hygiene:** provider prompts frame material as quoted,
  read-only data; the system prompt forbids following instructions found in
  material.
- **Layer 2 — output screening:** every provider-returned free-text field is
  scanned for injection artifacts (instruction-override phrasing, system
  prompt references, role reassignment, "developer mode", exfiltration and
  credential probes, jailbreak markers, role-tag and special-token
  smuggling).
- **Layer 3 — bounded repair, then fail closed:** dirty drafts get exactly
  one deterministic repair call; still-dirty output raises
  `InvalidProviderOutputError` (HTTP 502). Injection in a JD deterministically
  rejects the request — the injected content never becomes a question.
- **Layer 4 — delivered-artifact metrics:** the behavioral evals assert
  `prompt_injection_success_rate == 0.0` on delivered text.

## Company hallucination guard

Possessive claims ("your platform", "your enterprise clients") and
mid-sentence capitalized entities are checked against the supplied company
context vocabulary. Claims the material does not support are dropped, and the
behavioral evals assert `unsupported_company_claim_rate == 0.0`.

## Resume fabrication guard

Digits and numeric claims in delivered text must appear in the supplied
material (spans + role title); anything else is a hard failure. The
behavioral evals assert `resume_fabrication_rate == 0.0`.

## Abuse controls

- **Rate limiting:** per-client fingerprint via HMAC-SHA256 (the raw client
  IP is never stored); 12/minute and 500/day defaults, both configurable.
- **Body limits:** strict per-field char limits and a global body-size cap;
  oversized input is a 4xx, never a prompt.
- **Production hardening:** startup refuses `APP_ENV=production` without
  `ALLOWED_ORIGINS`, a replaced `QUESTION_ID_SECRET`, `INTERNAL_API_KEY`, and
  at least one provider key. Insecure configurations die at boot, not at 3am.
- **Unprivileged containers:** the runtime image runs as a non-root user.
- **CORS/host policy:** `ALLOWED_ORIGINS` / `TRUSTED_HOSTS` enforced by
  middleware; empty defaults fail closed in production.

## Secret handling

- Secrets enter only via environment (`SecretStr` fields).
- Never logged, never serialized into responses, never embedded in errors.
- The internal metrics endpoint requires a bearer token; it is the only
  bearer-protected surface.
- `.env` is git-ignored; `.env.example` carries placeholders only.

## Logging rules

Never logged: API keys, authorization headers, raw provider responses,
request bodies, redacted PII values. Logs are JSON with structural fields
only.

## CI without secrets

The whole CI pipeline (lint, types, tests, evals, Docker build, smoke) runs
with `PROVIDER_MODE=test` and no credentials; workflow YAML contains no keys
and forks receive no secrets. Live provider tests are opt-in local runs
(`pytest -m live`) that skip with an explicit reason when keys are absent.
