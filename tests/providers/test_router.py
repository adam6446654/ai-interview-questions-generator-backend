"""Provider router: bounded retry, failover ordering, breaker integration."""

import pytest
from tests.fake_redis import FakeRedis
from tests.testing_stubs import (
    make_generation_request,
    make_generation_result,
    make_profile_request,
    make_profile_result,
)

from interview_generator.providers.base import (
    FailureClass,
    ProviderError,
)
from interview_generator.providers.circuit_breaker import CircuitBreaker
from interview_generator.providers.router import AllProvidersFailedError, ProviderRouter

# Doubles ignore the payload; these are real, honestly-typed request objects.
_REQUEST = make_profile_request()


class StubProvider:
    """Minimal provider double with scripted per-call outcomes."""

    def __init__(self, name: str, outcomes: list | None = None, *, configured: bool = True):
        self.name = name
        self.model = f"{name}-model"
        self._configured = configured
        self._outcomes = list(outcomes or [])
        self.calls = 0

    @property
    def configured(self) -> bool:
        return self._configured

    def _next(self):
        self.calls += 1
        outcome = self._outcomes.pop(0) if len(self._outcomes) > 1 else self._outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def extract_profile(self, request):
        return self._next()

    async def generate(self, request):
        return self._next()


def _router(providers, max_attempts: int = 2, breakers=None) -> ProviderRouter:
    return ProviderRouter(
        providers,
        breakers or {p.name: CircuitBreaker(p.name, None, 50, 30) for p in providers},
        max_attempts=max_attempts,
    )


async def test_first_provider_success_is_used() -> None:
    primary = StubProvider("primary", [make_profile_result(provider="primary")])
    router = _router([primary, StubProvider("backup")])
    result = await router.extract_profile(_REQUEST)
    assert result.provider == "primary"
    assert primary.calls == 1


async def test_retryable_failure_retries_then_fails_over() -> None:
    flaky = StubProvider(
        "flaky",
        [
            ProviderError("boom", FailureClass.SERVER),
            ProviderError("boom again", FailureClass.SERVER),
        ],
    )
    backup = StubProvider("backup", [make_profile_result(provider="backup")])
    router = _router([flaky, backup], max_attempts=2)
    result = await router.extract_profile(_REQUEST)
    assert result.provider == "backup"
    assert flaky.calls == 2  # max_attempts exhausted on the primary


async def test_non_retryable_failure_skips_retries() -> None:
    broken_auth = StubProvider("broken", [ProviderError("bad key", FailureClass.AUTH)])
    backup = StubProvider("backup", [make_profile_result()])
    router = _router([broken_auth, backup], max_attempts=3)
    await router.extract_profile(_REQUEST)
    assert broken_auth.calls == 1


async def test_all_providers_failing_raises_with_attempt_records() -> None:
    first = StubProvider("first", [ProviderError("x", FailureClass.SERVER)])
    second = StubProvider("second", [ProviderError("y", FailureClass.RATE_LIMIT)])
    router = _router([first, second], max_attempts=1)
    with pytest.raises(AllProvidersFailedError) as excinfo:
        await router.extract_profile(_REQUEST)
    providers_tried = [attempt.provider for attempt in excinfo.value.attempts]
    assert providers_tried == ["first", "second"]
    assert excinfo.value.attempts[0].failure_class == "server"


async def test_unconfigured_provider_is_skipped() -> None:
    dead = StubProvider("dead", configured=False)
    live = StubProvider("live", [make_generation_result(provider="live")])
    router = _router([dead, live])
    result = await router.generate(make_generation_request())
    assert result.provider == "live"
    assert dead.calls == 0


async def test_open_breaker_skips_provider() -> None:
    flaky = StubProvider("flaky", [ProviderError("x", FailureClass.SERVER)])
    backup = StubProvider("backup", [make_profile_result(provider="backup")])
    breaker = CircuitBreaker("flaky", FakeRedis(), failure_threshold=1, cooldown_seconds=60)
    router = _router(
        [flaky, backup],
        breakers={
            "flaky": breaker,
            "backup": CircuitBreaker("backup", None, 50, 30),
        },
    )
    # Trip the breaker before the call.
    await breaker.record_failure()
    result = await router.extract_profile(_REQUEST)
    assert result.provider == "backup"
    assert flaky.calls == 0


async def test_success_records_breaker_success() -> None:
    provider = StubProvider("solo", [make_profile_result()])
    breaker = CircuitBreaker("solo", FakeRedis(), failure_threshold=2, cooldown_seconds=60)
    router = _router([provider], breakers={"solo": breaker})
    await router.extract_profile(_REQUEST)
    assert await breaker.before_call() is True
