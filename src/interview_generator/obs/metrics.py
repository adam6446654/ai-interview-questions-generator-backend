"""Prometheus metrics.

Cardinality rule: label values must come from small closed sets (route,
provider, category, status). Never use request IDs, hashes, or any text
derived from user content as a label.
"""

from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

registry = CollectorRegistry()

HTTP_REQUESTS_TOTAL = Counter(
    "interview_http_requests_total",
    "Total HTTP requests.",
    ["route", "method", "status"],
    registry=registry,
)
HTTP_REQUEST_LATENCY = Histogram(
    "interview_http_request_latency_seconds",
    "HTTP request latency in seconds.",
    ["route", "method"],
    registry=registry,
)
PROVIDER_LATENCY = Histogram(
    "interview_provider_latency_seconds",
    "Provider call latency in seconds.",
    ["provider", "outcome"],
    registry=registry,
)
PROVIDER_ERRORS_TOTAL = Counter(
    "interview_provider_errors_total",
    "Provider errors by safe failure class.",
    ["provider", "failure_class"],
    registry=registry,
)
PROVIDER_FALLBACK_TOTAL = Counter(
    "interview_provider_fallback_total",
    "Failovers from one provider to another.",
    ["from_provider", "to_provider"],
    registry=registry,
)
CIRCUIT_BREAKER_STATE = Gauge(
    "interview_circuit_breaker_state",
    "Circuit breaker state: 0 closed, 1 half-open, 2 open.",
    ["provider"],
    registry=registry,
)
PROVIDER_CONFIGURED = Gauge(
    "interview_provider_configured",
    "Whether a provider's credentials are configured: 1 yes, 0 no.",
    ["provider"],
    registry=registry,
)
INPUT_CHARS = Histogram(
    "interview_input_chars",
    "Submitted text size in characters.",
    ["route", "field"],
    buckets=(100, 500, 1000, 2500, 5000, 10000, 20000, 25000, float("inf")),
    registry=registry,
)
QUESTIONS_GENERATED_TOTAL = Counter(
    "interview_questions_generated_total",
    "Questions kept after validation, by round and relevance.",
    ["round", "relevance"],
    registry=registry,
)
QUESTIONS_RETURNED = Histogram(
    "interview_questions_returned",
    "Number of questions delivered per request.",
    buckets=(1, 3, 5, 10, 15, 20, 25, 30),
    registry=registry,
)
COVERAGE_RATE = Gauge(
    "interview_last_coverage_rate",
    "Coverage rate of the most recent generation (0.0-1.0).",
    registry=registry,
)
FAIRNESS_DECISIONS_TOTAL = Counter(
    "interview_fairness_decisions_total",
    "Fair Question Guard outcomes.",
    ["decision", "category"],
    registry=registry,
)
DUPLICATE_REPLACEMENTS_TOTAL = Counter(
    "interview_duplicate_replacements_total",
    "Near-duplicate questions dropped or replaced.",
    registry=registry,
)
PII_REMOVALS_TOTAL = Counter(
    "interview_pii_removals_total",
    "Resume PII items removed by the minimization shield.",
    ["item_kind"],
    registry=registry,
)
PROVIDER_TOKENS_TOTAL = Counter(
    "interview_provider_tokens_total",
    "Provider tokens consumed.",
    ["provider", "kind"],
    registry=registry,
)
REPAIRS_TOTAL = Counter(
    "interview_provider_repairs_total",
    "Bounded single-repair attempts after invalid provider output.",
    ["provider", "outcome"],
    registry=registry,
)
RATE_LIMIT_BLOCKED_TOTAL = Counter(
    "interview_rate_limit_blocked_total",
    "Requests rejected by the rate limiter.",
    registry=registry,
)
FEEDBACK_TOTAL = Counter(
    "interview_feedback_total",
    "Feedback submissions by category.",
    ["category"],
    registry=registry,
)
REDIS_ERRORS_TOTAL = Counter(
    "interview_redis_errors_total",
    "Redis operation failures (rate limiter / breaker degraded mode).",
    ["component"],
    registry=registry,
)


def render_metrics() -> bytes:
    """Serialize the registry in Prometheus text exposition format."""
    return generate_latest(registry)
