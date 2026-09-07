# Provider Failover

## Providers

| Provider | Model | SDK surface | Notes |
| --- | --- | --- | --- |
| OpenAI (primary) | `gpt-5.6-luna` | OpenAI SDK **Responses API**, `store=false` | Structured extraction + generation calls |
| Gemini (fallback) | `gemini-3.5-flash-lite` | Google GenAI SDK | Same two-call contract |
| Test (deterministic) | — | in-process | `PROVIDER_MODE=test`; identical input → identical output, no network |

Both real providers implement the same two operations: profile extraction
(material → `RoleProfile` draft) and question generation (plan → question
drafts). Providers return structured output; they never see each other's raw
responses.

## Routing

`ProviderRouter` walks the provider list in order, up to
`PROVIDER_MAX_ATTEMPTS` (default 2):

1. Circuit breaker `before_call` — if the breaker is open, the provider is
   skipped immediately (no wasted timeout).
2. Call with `PROVIDER_TIMEOUT_SECONDS` budget.
3. Success → breaker records success → result returned.
4. Failure (exception, timeout, invalid output) → breaker records failure →
   next provider.

## Circuit breaker

Per-provider breaker backed by Redis, shared across workers:

- opens after `CIRCUIT_BREAKER_FAILURE_THRESHOLD` consecutive failures
  (default 5),
- half-opens after `CIRCUIT_BREAKER_COOLDOWN_SECONDS` (default 30) and lets
  one probe through,
- a successful probe closes it.

This keeps a misbehaving upstream from taxing every request while remaining
self-healing without operator action.

## Fail-closed semantics

Failover is for *infrastructure* failures. **Content** failures are not
retried into existence: if both providers return output that fails validation
(unknown IDs, evidence without a span, injection markers, empty text), the
request ends in `InvalidProviderOutputError` (HTTP 502) rather than a
best-guess delivery. A redacted "no questions could be generated" is more
honest than fabricated ones.

## What is never logged

Raw provider responses are never logged — they can echo user material or
attempted injections. Logs carry the provider name, model, attempt number,
outcome class, and duration. See [security.md](security.md).

## Local development and CI

`PROVIDER_MODE=test` swaps the deterministic provider into the same router,
so failover, breaker, and pipeline logic are exercised end-to-end with no
credentials. The behavioral evals and the whole pytest suite run this way.
