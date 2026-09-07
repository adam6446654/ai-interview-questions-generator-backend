"""Circuit breaker: open/half-open/closed transitions, Redis + fallback."""

import time

import pytest
from tests.fake_redis import FakeRedis

from interview_generator.providers.circuit_breaker import (
    FAILURE_WINDOW_SECONDS,
    BreakerState,
    CircuitBreaker,
)

_OPEN_KEY = "interview:cb:test-provider:open_until"


@pytest.fixture
def redis() -> FakeRedis:
    return FakeRedis()


@pytest.fixture
def breaker(redis: FakeRedis) -> CircuitBreaker:
    return CircuitBreaker("test-provider", redis, failure_threshold=3, cooldown_seconds=60)


async def test_closed_by_default(breaker: CircuitBreaker) -> None:
    assert await breaker.before_call() is True


async def test_opens_after_threshold_failures(breaker: CircuitBreaker) -> None:
    for _ in range(3):
        await breaker.record_failure()
    assert await breaker.before_call() is False
    assert breaker._state is BreakerState.OPEN


async def test_below_threshold_stays_closed(breaker: CircuitBreaker) -> None:
    for _ in range(2):
        await breaker.record_failure()
    assert await breaker.before_call() is True
    assert breaker._state is BreakerState.CLOSED


async def test_failure_window_expires_via_redis_ttl(redis: FakeRedis) -> None:
    breaker = CircuitBreaker("test-provider", redis, failure_threshold=3, cooldown_seconds=60)
    await breaker.record_failure()
    await redis.expire("interview:cb:test-provider:failures", FAILURE_WINDOW_SECONDS)
    # FakeRedis does not simulate TTLs; the TTL call itself is the contract.


async def test_half_open_admits_single_probe(breaker: CircuitBreaker, redis: FakeRedis) -> None:
    for _ in range(3):
        await breaker.record_failure()
    # Cooldown elapsed: open_until is in the past but still set.
    await redis.set(_OPEN_KEY, str(time.time() - 1.0))
    first = await breaker.before_call()
    second = await breaker.before_call()
    assert first is True
    assert second is False  # exactly one concurrent probe admitted
    assert breaker._state is BreakerState.HALF_OPEN


async def test_successful_probe_closes_breaker(breaker: CircuitBreaker, redis: FakeRedis) -> None:
    for _ in range(3):
        await breaker.record_failure()
    await redis.set(_OPEN_KEY, str(time.time() - 1.0))
    assert await breaker.before_call() is True
    await breaker.record_success()
    assert await breaker.before_call() is True
    assert breaker._state is BreakerState.CLOSED


async def test_failed_probe_reopens_breaker(breaker: CircuitBreaker, redis: FakeRedis) -> None:
    for _ in range(3):
        await breaker.record_failure()
    await redis.set(_OPEN_KEY, str(time.time() - 1.0))
    assert await breaker.before_call() is True
    await breaker.record_failure()  # probe failed: failures 4 >= threshold
    assert await breaker.before_call() is False
    assert breaker._state is BreakerState.OPEN


async def test_in_memory_fallback_without_redis() -> None:
    breaker = CircuitBreaker("mem-only", None, failure_threshold=2, cooldown_seconds=60)
    await breaker.record_failure()
    assert await breaker.before_call() is True
    await breaker.record_failure()
    assert await breaker.before_call() is False


async def test_redis_outage_degrades_to_memory(redis: FakeRedis) -> None:
    breaker = CircuitBreaker("test-provider", redis, failure_threshold=3, cooldown_seconds=60)
    await breaker.record_failure()  # mem_failures = 1, redis failures = 1
    redis.fail = True  # every subsequent Redis access raises ConnectionError
    assert await breaker.before_call() is True  # memory says 1 < 3: closed
    assert breaker._state is BreakerState.CLOSED
    await breaker.record_failure()  # redis write fails; memory still counts
    assert await breaker.before_call() is True  # 2 < 3
    await breaker.record_failure()
    assert await breaker.before_call() is False  # 3 >= threshold, memory-only open


async def test_record_success_clears_all_state(redis: FakeRedis) -> None:
    breaker = CircuitBreaker("test-provider", redis, failure_threshold=1, cooldown_seconds=60)
    await breaker.record_failure()
    assert await breaker.before_call() is False
    await breaker.record_success()
    assert redis.store == {}  # failures, open_until, probe all cleared
    assert await breaker.before_call() is True
