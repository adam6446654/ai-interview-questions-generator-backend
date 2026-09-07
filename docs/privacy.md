# Privacy

The product processes some of the most sensitive documents people write —
their resumes. The design treats that as a liability to minimize, not an
asset to mine.

## PII minimization before any LLM call

When `RESUME_PII_MINIMIZATION_ENABLED` is `true` (the default), the resume is
redacted **before** spans are carved or any provider sees it. Detected and
removed: contact-label lines, street addresses (line-leading and inline),
email addresses, URLs (TLD-whitelisted and bare domains), social handles,
and phone numbers.

- The caller receives **counts only** (`resume_pii_removed: {"email": 1}`) —
  never the redacted values.
- Redacted values are never logged.
- Redaction happens once, before everything downstream, so no component —
  guard, planner, provider, or cache — ever sees the original.

## What is never persisted

The database stores exactly one thing: anonymous feedback metadata
(`interview_feedback`: UUID, HMAC question ID, category, timestamp). The
following are **never** written to the database, logs, files, or disk:

- original resumes
- minimized resumes
- job descriptions
- company context
- generated question text
- generated answer guidance
- full request payloads

Requests live in memory for the duration of processing and are gone when the
response is returned. The only artifacts with request-derived content are the
response body itself and (transiently) question IDs — which are HMACs, not
reversible or correlatable to a person.

## Anonymous feedback

Feedback takes a 24-hex HMAC question ID and a closed category enum. No
account, no email, no free text — so there is nothing to deanonymize and
nowhere to stash sensitive content.

## Logging rules

- Never log API keys (keys are `SecretStr`; they never reach a format string)
- Never log authorization headers
- Never log raw provider responses
- Never log request bodies or redacted PII

JSON logs carry route, status, duration, request ID, and pipeline note codes.

## Provider data flow

Provider calls are made with `store=false` (OpenAI Responses API) so prompts
and outputs are not retained for training or storage by the provider. Only
the minimized material is ever sent. See [security.md](security.md) for the
transport and secret-handling controls.
