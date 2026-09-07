"""OpenAI provider: SDK boundary, structured output, sanitized failures."""

from types import SimpleNamespace

import httpx
import openai
import pytest
from tests.testing_stubs import make_generation_request, make_spans

from interview_generator.providers import openai_provider
from interview_generator.providers.base import (
    FailureClass,
    ProviderError,
    ProviderProfileRequest,
)
from interview_generator.providers.openai_provider import OpenAIProvider
from interview_generator.providers.schemas import (
    LLMCompetencyDraft,
    LLMGenerationBundle,
    LLMProfileExtraction,
    LLMQuestion,
    LLMRequirementDraft,
)


def _profile_request() -> ProviderProfileRequest:
    return ProviderProfileRequest(
        role_title="Senior Backend Engineer",
        seniority_request="auto",
        audience="candidate_prep",
        language="en",
        spans=make_spans(),
    )


def _llm_extraction() -> LLMProfileExtraction:
    return LLMProfileExtraction(
        normalized_title="Senior Backend Engineer",
        industry="fintech",
        seniority_inferred="senior",
        seniority_reasoning_category="title_convention",
        seniority_basis="The title explicitly says senior.",
        requirements=[
            LLMRequirementDraft(
                kind="must_have_skill",
                text="Must have 5+ years of Python experience",
                importance="critical",
                evidence_refs=["JD-001"],
            )
        ],
        competencies=[
            LLMCompetencyDraft(
                name="System design depth", type="technical", evidence_refs=["JD-001"]
            )
        ],
        ambiguities=[],
        interview_priorities=[],
    )


def _llm_bundle() -> LLMGenerationBundle:
    return LLMGenerationBundle(
        questions=[
            LLMQuestion(
                slot_index=0,
                text="Walk me through how you have applied the required systems in practice.",
                category="technical",
                requirement_refs=["REQ-001"],
                competency_refs=[],
                evidence_refs=["JD-001"],
                follow_ups=[{"kind": "clarify", "text": "Which parts did you use most?"}],
                answer_guidance=None,
            )
        ],
        gap_probes=[],
        reverse_questions=[],
    )


class _FakeResponses:
    def __init__(self, outcome: object) -> None:
        self._outcome = outcome
        self.calls: list[dict] = []

    async def parse(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return self._outcome


class _FakeClient:
    def __init__(self, outcome: object) -> None:
        self.responses = _FakeResponses(outcome)


@pytest.fixture
def install_client(monkeypatch: pytest.MonkeyPatch):
    """Replace the SDK client; returns (client, constructor kwargs)."""

    def _install(outcome: object) -> tuple[_FakeClient, dict]:
        client = _FakeClient(outcome)
        ctor_kwargs: dict = {}

        def _factory(**kwargs: object) -> _FakeClient:
            ctor_kwargs.update(kwargs)
            return client

        monkeypatch.setattr(openai_provider, "AsyncOpenAI", _factory)
        return client, ctor_kwargs

    return _install


def _ok_usage() -> SimpleNamespace:
    return SimpleNamespace(input_tokens=120, output_tokens=60)


async def test_extract_profile_success_and_wire_contract(install_client) -> None:
    outcome = SimpleNamespace(output_parsed=_llm_extraction(), usage=_ok_usage())
    client, ctor_kwargs = install_client(outcome)
    provider = OpenAIProvider(api_key="k", model="gpt-5.6-luna", timeout_seconds=5.0)

    result = await provider.extract_profile(_profile_request())

    assert result.provider == "openai"
    assert result.model == "gpt-5.6-luna"
    assert result.draft.normalized_title == "Senior Backend Engineer"
    assert result.input_tokens == 120
    assert result.output_tokens == 60
    assert ctor_kwargs == {"api_key": "k", "timeout": 5.0, "max_retries": 0}
    call = client.responses.calls[0]
    assert call["store"] is False  # no provider-side state
    assert call["model"] == "gpt-5.6-luna"
    assert call["text_format"] is LLMProfileExtraction
    assert call["reasoning"] == {"effort": "low"}


async def test_generate_success_returns_domain_bundle(install_client) -> None:
    outcome = SimpleNamespace(output_parsed=_llm_bundle(), usage=_ok_usage())
    install_client(outcome)
    provider = OpenAIProvider(api_key="k", model="gpt-5.6-luna", timeout_seconds=5.0)

    result = await provider.generate(make_generation_request())

    assert result.provider == "openai"
    assert len(result.bundle.questions) == 1
    question = result.bundle.questions[0]
    assert question.requirement_refs == ("REQ-001",)
    assert question.follow_ups[0].kind.value == "clarify"


async def test_reasoning_effort_omitted_when_disabled(install_client) -> None:
    client, _ = install_client(SimpleNamespace(output_parsed=_llm_extraction(), usage=_ok_usage()))
    provider = OpenAIProvider(api_key="k", model="m", timeout_seconds=5.0, reasoning_effort="")
    await provider.extract_profile(_profile_request())
    assert "reasoning" not in client.responses.calls[0]


async def test_unparseable_output_is_invalid_output(install_client) -> None:
    install_client(SimpleNamespace(output_parsed=None, usage=_ok_usage()))
    provider = OpenAIProvider(api_key="k", model="m", timeout_seconds=5.0)
    with pytest.raises(ProviderError) as excinfo:
        await provider.extract_profile(_profile_request())
    assert excinfo.value.failure_class is FailureClass.INVALID_OUTPUT


async def test_timeout_is_sanitized(install_client) -> None:
    install_client(TimeoutError())
    provider = OpenAIProvider(api_key="k", model="m", timeout_seconds=5.0)
    with pytest.raises(ProviderError) as excinfo:
        await provider.extract_profile(_profile_request())
    assert excinfo.value.failure_class is FailureClass.TIMEOUT


def _status_error(status_code: int) -> openai.APIStatusError:
    request = httpx.Request("POST", "https://api.openai.com/v1/responses")
    response = httpx.Response(status_code, request=request)
    # The SDK vendors its own httpx types; the runtime objects are compatible.
    return openai.APIStatusError("upstream problem", response=response, body=None)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [(429, FailureClass.RATE_LIMIT), (503, FailureClass.SERVER), (401, FailureClass.AUTH)],
)
async def test_http_status_translation(install_client, status_code, expected) -> None:
    install_client(_status_error(status_code))
    provider = OpenAIProvider(api_key="k", model="m", timeout_seconds=5.0)
    with pytest.raises(ProviderError) as excinfo:
        await provider.extract_profile(_profile_request())
    assert excinfo.value.failure_class is expected


async def test_connection_error_is_sanitized(install_client) -> None:
    request = httpx.Request("POST", "https://api.openai.com/v1/responses")
    # The SDK vendors its own httpx types; the runtime objects are compatible.
    install_client(openai.APIConnectionError(request=request))  # type: ignore[arg-type]
    provider = OpenAIProvider(api_key="k", model="m", timeout_seconds=5.0)
    with pytest.raises(ProviderError) as excinfo:
        await provider.extract_profile(_profile_request())
    assert excinfo.value.failure_class is FailureClass.NETWORK


async def test_other_sdk_errors_become_unknown(install_client) -> None:
    install_client(openai.OpenAIError("mystery"))
    provider = OpenAIProvider(api_key="k", model="m", timeout_seconds=5.0)
    with pytest.raises(ProviderError) as excinfo:
        await provider.extract_profile(_profile_request())
    assert excinfo.value.failure_class is FailureClass.UNKNOWN
