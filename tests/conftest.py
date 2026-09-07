"""Shared fixtures: environment isolation, app client, fakes.

Redis is faked (instant, deterministic) by swapping the app's Redis
symbol; the database is per-test SQLite with the real SQLAlchemy models
(migrations are exercised separately against Alembic itself).
"""

import asyncio
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import pytest_asyncio  # noqa: F401  (asyncio_mode=auto)
from fastapi.testclient import TestClient
from tests.fake_redis import FakeRedis


class FakeRedisFromUrl(FakeRedis):
    """Stand-in for redis.asyncio.Redis where app.py does Redis.from_url."""

    @classmethod
    def from_url(cls, url: str, **kwargs: Any) -> "FakeRedisFromUrl":
        return cls()


@pytest.fixture(autouse=True)
def _fresh_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> Iterator[None]:
    """Deterministic configuration for every test; settings never leak."""
    import os

    monkeypatch.delenv("DOTENV", raising=False)
    # Remove any ambient overrides so the fixture env is authoritative.
    for key in list(os.environ):
        if key in {
            "APP_ENV",
            "QUESTION_ID_SECRET",
            "INTERNAL_API_KEY",
            "OPENAI_API_KEY",
            "GEMINI_API_KEY",
            "RATE_LIMIT_PER_MINUTE",
            "RATE_LIMIT_PER_DAY",
        }:
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    monkeypatch.setenv("PROVIDER_MODE", "test")
    monkeypatch.setenv("QUESTION_ID_SECRET", f"test-secret-{uuid.uuid4().hex}")
    monkeypatch.setenv("INTERNAL_API_KEY", "test-internal-key")
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "1000")
    monkeypatch.setenv("RATE_LIMIT_PER_DAY", "100000")
    monkeypatch.setenv("ALLOWED_ORIGINS", "")
    monkeypatch.setenv("TRUSTED_PROXIES", "")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path / 'api.db'}")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6390/0")
    from interview_generator.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> Any:
    """App instance with Redis swapped for the deterministic fake."""
    monkeypatch.setattr("interview_generator.app.Redis", FakeRedisFromUrl)
    from interview_generator.app import create_app

    return create_app()


@pytest.fixture
def client(app: Any) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        _create_tables(str(app.state.database.engine.url))
        yield test_client


def _create_tables(database_url: str) -> None:
    """Create the real models on the per-test SQLite file (migrations are
    covered separately in tests/integration/test_migrations.py)."""
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.ext.asyncio.session import async_sessionmaker  # noqa: F401

    from interview_generator.db.models import Base

    async def _run() -> None:
        engine = create_async_engine(database_url)
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
        finally:
            await engine.dispose()

    asyncio.run(_run())


@pytest.fixture
def fake_redis() -> FakeRedis:
    return FakeRedis()


@pytest.fixture
def sample_payload() -> dict[str, Any]:
    """A well-formed generation request: JD + resume + company context."""
    return {
        "role_title": "Senior Backend Engineer",
        "job_description": (
            "We are hiring a senior backend engineer for our payments team. "
            "You will design scalable APIs in Python and PostgreSQL. "
            "You will own the team's CI/CD pipeline and on-call rotation. "
            "Deliverables: a payment platform handling 10k TPS with 99.99% uptime. "
            "Must have 5+ years of Python experience and deep SQL knowledge."
        ),
        "resume": (
            "Jane Doe. Email jane@example.com, phone +1 555 123 4567. "
            "Six years of Python experience building FastAPI services. "
            "Deployed to AWS with Terraform; reduced p99 latency by 40%. "
            "Led a team of three engineers."
        ),
        "company_context": "Acme Corp builds payment infrastructure. Founded in 2015 in Berlin.",
        "custom_requirements": ["Focus on distributed systems trade-offs."],
        "question_count": 6,
        "follow_ups_per_question": 2,
        "interview_round": "technical",
        "duration_minutes": 45,
    }
