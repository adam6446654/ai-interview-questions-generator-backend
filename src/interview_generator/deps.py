"""FastAPI dependency wiring."""

from collections.abc import AsyncIterator
from typing import Annotated, cast

from fastapi import Depends, Request
from redis.asyncio import Redis

from interview_generator.config import Settings
from interview_generator.db.database import Database
from interview_generator.db.repository import FeedbackRepository
from interview_generator.errors import RateLimitedError
from interview_generator.orchestrator import Orchestrator
from interview_generator.rate_limiter import RateLimiter, anonymous_client_hash


def get_app_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_redis(request: Request) -> Redis | None:
    return cast("Redis | None", request.app.state.redis)


def get_orchestrator(request: Request) -> Orchestrator:
    return cast(Orchestrator, request.app.state.orchestrator)


async def get_feedback_repository(request: Request) -> AsyncIterator[FeedbackRepository]:
    """One short-lived session per request; feedback metadata only."""
    database = cast(Database, request.app.state.database)
    async with database.session() as session:
        yield FeedbackRepository(session)


def get_rate_limiter(request: Request) -> RateLimiter:
    return cast(RateLimiter, request.app.state.rate_limiter)


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
OrchestratorDep = Annotated[Orchestrator, Depends(get_orchestrator)]
FeedbackRepositoryDep = Annotated[FeedbackRepository, Depends(get_feedback_repository)]


async def enforce_rate_limit(
    request: Request,
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    settings: SettingsDep,
) -> str:
    """Dependency on public routes: raises 429 when a window is exhausted."""
    client_hash = anonymous_client_hash(
        request, settings.question_secret_bytes, settings.trusted_proxies
    )
    verdict = await limiter.check(client_hash)
    if not verdict.allowed:
        raise RateLimitedError(
            "Too many requests. Please retry later.",
            retry_after_seconds=verdict.retry_after_seconds,
            details={"window": verdict.window, "retry_after_seconds": verdict.retry_after_seconds},
        )
    return client_hash
