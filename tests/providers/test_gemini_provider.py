"""Gemini provider: SDK boundary, JSON fallback parsing, sanitized failures."""

import json
from types import SimpleNamespace

import pytest
from google import genai
from tests.testing_stubs import make_generation_request, make_spans

from interview_generator.providers.base import (
    FailureClass,
    ProviderError,
    ProviderProfileRequest,
)
from interview_generator.providers.gemini_provider import GeminiProvider
from interview_generator.providers.schemas import LLMGenerationBundle, LLMProfileExtraction


def _profile_request() -> ProviderProfileRequest:
    return ProviderProfileRequest(
        role_title="Senior Backend Engineer",
        seniority_request="auto",
        audience="candidate_prep",
        language="en",
        spans=make_spans(),
    )


def _llm_extraction_payload() -> dict:
    return {
        "normalized_title": "Senior Backend Engineer",
        "industry": "fintech",
        "seniority_inferred": "senior",
        "seniority_reasoning_category": "title_convention",
        "seniority_basis": "The title explicitly says senior.",
        "requirements": [
            {
                "kind": "must_have_skill",
                "text": "Must have 5+ years of Python experience",
                "importance": "critical",
                "evidence_refs": ["JD-001"],
            }
        ],
        "competencies": [
            {"name": "System design depth", "type": "technical", "evidence_refs": ["JD-001"]}
        ],
        "ambiguities": [],
        "interview_priorities": [],
    }


class _FakeAPIError(genai.errors.APIError):
    """SDK APIError double: only ``.code`` is read by the translator."""

    def __init__(self, code: int) -> None:
        self.code = code


class _FakeModels:
    def __init__(self, outcome: object) -> None:
        self._outcome = outcome
        self.calls: list[dict] = []

    async def generate_content(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return self._outcome


class _FakeClient:
    def __init__(self, outcome: object) -> None:
        self.aio = SimpleNamespace(models=_FakeModels(outcome))


@pytest.fixture
def install_client(monkeypatch: pytest.MonkeyPatch):
    def _install(outcome: object) -> _FakeClient:
        client = _FakeClient(outcome)
        monkeypatch.setattr(genai, "Client", lambda **kwargs: client)
        return client

    return _install


async def test_extract_profile_success(install_client) -> None:
    response = SimpleNamespace(
        parsed=LLMProfileExtraction.model_validate(_llm_extraction_payload()),
        usage_metadata=SimpleNamespace(prompt_token_count=90, candidates_token_count=40),
    )
    client = install_client(response)
    provider = GeminiProvider(api_key="k", model="gemini-3.5-flash-lite", timeout_seconds=5.0)

    result = await provider.extract_profile(_profile_request())

    assert result.provider == "gemini"
    assert result.draft.normalized_title == "Senior Backend Engineer"
    assert result.input_tokens == 90
    assert result.output_tokens == 40
    call = client.aio.models.calls[0]
    assert call["model"] == "gemini-3.5-flash-lite"
    config = call["config"]
    assert config.response_mime_type == "application/json"
    assert config.response_schema is LLMProfileExtraction


async def test_generate_success(install_client) -> None:
    response = SimpleNamespace(
        parsed=LLMGenerationBundle.model_validate(
            {
                "questions": [
                    {
                        "slot_index": 0,
                        "text": "Walk me through how you have applied the required systems.",
                        "category": "technical",
                        "requirement_refs": ["REQ-001"],
                        "competency_refs": [],
                        "evidence_refs": ["JD-001"],
                        "follow_ups": [
                            {"kind": "deepen", "text": "What trade-offs did you weigh?"}
                        ],
                        "answer_guidance": None,
                    }
                ],
                "gap_probes": [],
                "reverse_questions": [],
            }
        ),
        usage_metadata=SimpleNamespace(prompt_token_count=10, candidates_token_count=5),
    )
    install_client(response)
    provider = GeminiProvider(api_key="k", model="gemini-3.5-flash-lite", timeout_seconds=5.0)

    result = await provider.generate(make_generation_request())

    assert result.bundle.questions[0].follow_ups[0].kind.value == "deepen"


async def test_json_text_fallback_when_parsed_missing(install_client) -> None:
    response = SimpleNamespace(
        parsed=None,
        text=json.dumps(_llm_extraction_payload()),
        usage_metadata=SimpleNamespace(prompt_token_count=1, candidates_token_count=1),
    )
    install_client(response)
    provider = GeminiProvider(api_key="k", model="m", timeout_seconds=5.0)

    result = await provider.extract_profile(_profile_request())

    assert result.draft.requirements[0].text == "Must have 5+ years of Python experience"


async def test_garbage_text_is_invalid_output(install_client) -> None:
    response = SimpleNamespace(parsed=None, text="not json at all", usage_metadata=None)
    install_client(response)
    provider = GeminiProvider(api_key="k", model="m", timeout_seconds=5.0)
    with pytest.raises(ProviderError) as excinfo:
        await provider.extract_profile(_profile_request())
    assert excinfo.value.failure_class is FailureClass.INVALID_OUTPUT


async def test_timeout_is_sanitized(install_client) -> None:
    install_client(TimeoutError())
    provider = GeminiProvider(api_key="k", model="m", timeout_seconds=5.0)
    with pytest.raises(ProviderError) as excinfo:
        await provider.extract_profile(_profile_request())
    assert excinfo.value.failure_class is FailureClass.TIMEOUT


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (429, FailureClass.RATE_LIMIT),
        (500, FailureClass.SERVER),
        (400, FailureClass.AUTH),
        (418, FailureClass.UNKNOWN),
    ],
)
async def test_api_error_translation(install_client, code, expected) -> None:
    install_client(_FakeAPIError(code))
    provider = GeminiProvider(api_key="k", model="m", timeout_seconds=5.0)
    with pytest.raises(ProviderError) as excinfo:
        await provider.extract_profile(_profile_request())
    assert excinfo.value.failure_class is expected


async def test_unexpected_sdk_exception_becomes_unknown(install_client) -> None:
    install_client(RuntimeError("surprising SDK internals"))
    provider = GeminiProvider(api_key="k", model="m", timeout_seconds=5.0)
    with pytest.raises(ProviderError) as excinfo:
        await provider.extract_profile(_profile_request())
    assert excinfo.value.failure_class is FailureClass.UNKNOWN
