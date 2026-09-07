"""Provider router with bounded retry and failover.

Order is always the configured priority: OpenAI first; Gemini is
contacted only when OpenAI fails with a retryable class (timeout,
network, rate limit, 5xx, or structured-output validation failure after
its in-provider retry) or while the OpenAI circuit is open. Auth/config
failures are not retried against the same provider, are surfaced in
metrics/health, and do route to the backup so users stay online. Every
attempt is measured; raw provider output is never logged.
"""

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Protocol, TypeVar

from interview_generator.logging_setup import log_event
from interview_generator.obs import metrics
from interview_generator.providers.base import (
    FailureClass,
    InterviewProvider,
    ProviderError,
    ProviderGenerationRequest,
    ProviderGenerationResult,
    ProviderProfileRequest,
    ProviderProfileResult,
)

logger = logging.getLogger(__name__)

_BACKOFF_BASE_SECONDS = 0.25
_BACKOFF_JITTER_SECONDS = 0.15

_T = TypeVar("_T")


class CircuitBreakerLike(Protocol):
    """Breaker surface the router relies on (see providers.circuit_breaker)."""

    async def before_call(self) -> bool: ...

    async def record_success(self) -> None: ...

    async def record_failure(self) -> None: ...


@dataclass(frozen=True)
class AttemptRecord:
    provider: str
    model: str
    attempt: int
    failure_class: str | None


class AllProvidersFailedError(ProviderError):
    """Both configured providers failed; mapped to HTTP 503 upstream."""

    def __init__(self, attempts: tuple[AttemptRecord, ...]) -> None:
        super().__init__(
            "The interview service is temporarily unavailable.",
            FailureClass.UNKNOWN,
        )
        self.attempts = attempts


class ProviderRouter:
    def __init__(
        self,
        providers: list[InterviewProvider],
        breakers: Mapping[str, CircuitBreakerLike],
        max_attempts: int,
    ) -> None:
        """``breakers`` maps provider name to a circuit-breaker-like object
        exposing ``before_call``, ``record_success``, ``record_failure``."""
        self._providers = providers
        self._breakers = breakers
        self._max_attempts = max_attempts

    @property
    def providers(self) -> list[InterviewProvider]:
        """Provider chain in priority order (primary first)."""
        return list(self._providers)

    async def extract_profile(self, request: ProviderProfileRequest) -> ProviderProfileResult:
        return await self._run(
            "extract_profile",
            request.role_title,
            request,
            lambda provider: provider.extract_profile(request),
        )

    async def generate(self, request: ProviderGenerationRequest) -> ProviderGenerationResult:
        return await self._run(
            "generate",
            request.role_title,
            request,
            lambda provider: provider.generate(request),
        )

    async def _run(
        self,
        operation: str,
        role_title: str,
        request: ProviderProfileRequest | ProviderGenerationRequest,
        call: Callable[[InterviewProvider], Awaitable[_T]],
    ) -> _T:
        """Run one provider operation with retry, failover, and breakers."""
        del request  # carried by the closure; kept for signature symmetry
        attempts: list[AttemptRecord] = []
        for index, provider in enumerate(self._providers):
            if not provider.configured:
                log_event(
                    logger,
                    "interview.provider.misconfigured",
                    provider=provider.name,
                )
                continue
            breaker = self._breakers.get(provider.name)
            if breaker is not None and not await breaker.before_call():
                log_event(logger, "interview.provider.circuit_open", provider=provider.name)
                attempts.append(AttemptRecord(provider.name, provider.model, 0, "circuit_open"))
                continue
            result = await self._try_provider(provider, operation, role_title, call, attempts)
            if result is not None:
                await self._record_success(breaker)
                return result
            await self._record_failure(breaker)
            if index < len(self._providers) - 1:
                metrics.PROVIDER_FALLBACK_TOTAL.labels(
                    from_provider=provider.name,
                    to_provider=self._providers[index + 1].name,
                ).inc()
                log_event(
                    logger,
                    "interview.provider.fallback",
                    from_provider=provider.name,
                    to_provider=self._providers[index + 1].name,
                )
        raise AllProvidersFailedError(tuple(attempts))

    async def _try_provider(
        self,
        provider: InterviewProvider,
        operation: str,
        role_title: str,
        call: Callable[[InterviewProvider], Awaitable[_T]],
        attempts: list[AttemptRecord],
    ) -> _T | None:
        for attempt in range(1, self._max_attempts + 1):
            started = time.perf_counter()
            try:
                result = await call(provider)
                self._validate(operation, role_title, result)
            except ProviderError as exc:
                latency = time.perf_counter() - started
                metrics.PROVIDER_LATENCY.labels(provider=provider.name, outcome="error").observe(
                    latency
                )
                metrics.PROVIDER_ERRORS_TOTAL.labels(
                    provider=provider.name, failure_class=exc.failure_class.value
                ).inc()
                attempts.append(
                    AttemptRecord(provider.name, provider.model, attempt, exc.failure_class.value)
                )
                log_event(
                    logger,
                    "interview.provider.attempt_failed",
                    provider=provider.name,
                    operation=operation,
                    attempt=attempt,
                    failure_class=exc.failure_class.value,
                    retryable=exc.retryable,
                )
                if not exc.retryable or attempt >= self._max_attempts:
                    return None
                await asyncio.sleep(
                    _BACKOFF_BASE_SECONDS * (2 ** (attempt - 1))
                    + random.uniform(0, _BACKOFF_JITTER_SECONDS)
                )
                continue
            metrics.PROVIDER_LATENCY.labels(provider=provider.name, outcome="success").observe(
                time.perf_counter() - started
            )
            metrics.PROVIDER_TOKENS_TOTAL.labels(provider=provider.name, kind="input").inc(
                getattr(result, "input_tokens", 0)
            )
            metrics.PROVIDER_TOKENS_TOTAL.labels(provider=provider.name, kind="output").inc(
                getattr(result, "output_tokens", 0)
            )
            return result
        return None

    def _validate(self, operation: str, role_title: str, result: _T) -> None:
        """Structural sanity checks before semantic validation downstream."""
        if operation == "extract_profile":
            assert isinstance(result, ProviderProfileResult)
            draft = result.draft
            if not draft.normalized_title.strip():
                raise ProviderError(
                    "The provider returned an empty role title.",
                    FailureClass.INVALID_OUTPUT,
                )
            return
        assert isinstance(result, ProviderGenerationResult)
        bundle = result.bundle
        seen_slots: set[int] = set()
        for question in bundle.questions:
            if question.slot_index in seen_slots:
                raise ProviderError(
                    "The provider returned duplicate question slots.",
                    FailureClass.INVALID_OUTPUT,
                )
            seen_slots.add(question.slot_index)
            if not question.text.strip():
                raise ProviderError(
                    "The provider returned an empty question.",
                    FailureClass.INVALID_OUTPUT,
                )
        if not seen_slots and role_title.strip():
            raise ProviderError(
                "The provider returned no questions.",
                FailureClass.INVALID_OUTPUT,
            )

    async def _record_success(self, breaker: CircuitBreakerLike | None) -> None:
        if breaker is not None:
            await breaker.record_success()

    async def _record_failure(self, breaker: CircuitBreakerLike | None) -> None:
        if breaker is not None:
            await breaker.record_failure()
