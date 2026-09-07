"""Structured logging: JSON lines, scrubbing, no user content in events."""

import json
import logging

import pytest
from tests.testing_stubs import (
    SAMPLE_COMPANY,
    SAMPLE_JD,
    SAMPLE_RESUME,
    FakeRouter,
    make_generation_result,
    make_profile_request,
    make_profile_result,
)

from interview_generator.logging_setup import (
    JsonFormatter,
    _scrub,
    log_event,
    log_event_error,
    request_id_var,
)
from interview_generator.orchestrator import Orchestrator
from interview_generator.providers.base import (
    FailureClass,
    ProviderError,
    ProviderGenerationRequest,
    ProviderGenerationResult,
    ProviderProfileRequest,
    ProviderProfileResult,
)
from interview_generator.providers.router import ProviderRouter
from interview_generator.schemas.requests import InterviewQuestionsRequest


def _capturing_logger() -> tuple[logging.Logger, list[logging.LogRecord]]:
    logger = logging.getLogger("interview_generator.test.capture")
    logger.handlers.clear()
    records: list[logging.LogRecord] = []

    class _ListHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    handler = _ListHandler()
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger, records


# --- scrubbing -------------------------------------------------------------


def test_scrub_redacts_credential_shapes() -> None:
    assert _scrub("sk-abcdefghijklmnop1234") == "[REDACTED]"
    assert _scrub("AIzaSyA1234567890abcdefghijklmnop") == "[REDACTED]"
    assert _scrub("Bearer abcdefghijklmnop") == "[REDACTED]"


def test_scrub_redacts_nested_structures() -> None:
    payload = {
        "auth": {"token": "sk-abcdefghijklmnop1234"},
        "list": ["AIzaSyA1234567890abcdefghijklmnop"],
        "n": 5,
    }
    assert _scrub(payload) == {
        "auth": {"token": "[REDACTED]"},
        "list": ["[REDACTED]"],
        "n": 5,
    }


def test_scrub_leaves_ordinary_text_alone() -> None:
    assert _scrub("nothing secret here") == "nothing secret here"


# --- JSON line format ------------------------------------------------------


def test_log_event_emits_one_json_line() -> None:
    logger, records = _capturing_logger()
    token = request_id_var.set("req-42")
    try:
        log_event(logger, "interview.test.event", question_count=3)
        payload = json.loads(JsonFormatter().format(records[0]))
    finally:
        request_id_var.reset(token)
    assert payload["event"] == "interview.test.event"
    assert payload["level"] == "INFO"
    assert payload["request_id"] == "req-42"
    assert payload["question_count"] == 3
    assert "ts" in payload and "logger" in payload


def test_secret_looking_field_value_is_scrubbed_in_output() -> None:
    logger, records = _capturing_logger()
    log_event(logger, "interview.test.event", note="Bearer supersecrettoken99")
    formatted = JsonFormatter().format(records[0])
    assert "supersecrettoken99" not in formatted
    assert json.loads(formatted)["note"] == "[REDACTED]"


def test_error_events_carry_exception_detail() -> None:
    logger, records = _capturing_logger()
    try:
        raise RuntimeError("boom")
    except RuntimeError as exc:
        log_event_error(logger, "interview.test.failed", exc)
    payload = json.loads(JsonFormatter().format(records[0]))
    assert payload["event"] == "interview.test.failed"
    assert "RuntimeError" in payload["exception"]


# --- pipeline events carry no user content ---------------------------------


@pytest.fixture
def request_model() -> InterviewQuestionsRequest:
    # Same material the stub extraction was built from, so its evidence
    # references resolve against the spans the orchestrator rebuilds.
    return InterviewQuestionsRequest(
        role_title="Senior Backend Engineer",
        job_description=SAMPLE_JD,
        resume=SAMPLE_RESUME,
        company_context=SAMPLE_COMPANY,
        question_count=3,
    )


async def test_router_events_never_leak_failure_messages(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Failure metadata (class) is logged; the provider message is not."""

    class _FailingProvider:
        name = "failing"
        model = "failing-model"

        @property
        def configured(self) -> bool:
            return True

        async def extract_profile(self, request: ProviderProfileRequest) -> ProviderProfileResult:
            raise ProviderError("the secret SDK detail", FailureClass.SERVER)

        async def generate(self, request: ProviderGenerationRequest) -> ProviderGenerationResult:
            raise ProviderError("the secret SDK detail", FailureClass.SERVER)

    class _GoodProvider:
        name = "good"
        model = "good-model"

        @property
        def configured(self) -> bool:
            return True

        async def extract_profile(self, request: ProviderProfileRequest) -> ProviderProfileResult:
            return make_profile_result()

        async def generate(self, request: ProviderGenerationRequest) -> ProviderGenerationResult:
            return make_generation_result()

    router = ProviderRouter(
        [_FailingProvider(), _GoodProvider()],
        {p.name: _NullBreaker() for p in (_FailingProvider(), _GoodProvider())},
        max_attempts=1,
    )
    with caplog.at_level(logging.INFO, logger="interview_generator.providers.router"):
        await router.extract_profile(make_profile_request())

    assert any("interview.provider" in record.getMessage() for record in caplog.records)
    assert all("secret SDK detail" not in record.getMessage() for record in caplog.records)


class _NullBreaker:
    async def before_call(self) -> bool:
        return True

    async def record_success(self) -> None:
        return None

    async def record_failure(self) -> None:
        return None


async def test_happy_path_logs_nothing_content_like(
    request_model: InterviewQuestionsRequest, caplog: pytest.LogCaptureFixture
) -> None:
    """The pipeline's own events (if any) never contain resume material."""
    router = FakeRouter(make_profile_result(), [make_generation_result(slot_count=3)])
    orchestrator = Orchestrator(router, question_id_secret=b"logging-test")
    response = await orchestrator.generate(request_model, request_id="req-log-1")

    assert len(response.questions) == 3
    for record in caplog.records:
        assert "jane@example.com" not in record.getMessage()
        assert "Reduced p99 latency" not in record.getMessage()
        fields = getattr(record, "fields", {}) or {}
        for value in fields.values():
            assert not isinstance(value, str) or SAMPLE_RESUME[:30] not in value
