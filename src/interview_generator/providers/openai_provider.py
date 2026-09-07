"""OpenAI provider (PRIMARY) using the official SDK and the Responses API.

Structured Outputs via ``responses.parse(text_format=...)`` — the model is
forced into the wire schemas; no JSON is scraped from prose. ``store=False``
keeps provider-side state off. Failures are translated into sanitized
:class:`ProviderError` subclasses; the SDK exception and any response body
never propagate.
"""

import asyncio
import logging
from typing import Any

import openai
from openai import AsyncOpenAI

from interview_generator.errors import InvalidProviderOutputError
from interview_generator.providers.base import (
    FailureClass,
    ProviderError,
    ProviderGenerationRequest,
    ProviderGenerationResult,
    ProviderProfileRequest,
    ProviderProfileResult,
)
from interview_generator.providers.prompts import (
    build_extraction_system_prompt,
    build_extraction_user_content,
    build_generation_system_prompt,
    build_generation_user_content,
)
from interview_generator.providers.schemas import (
    LLMGenerationBundle,
    LLMProfileExtraction,
    bundle_from_llm,
    draft_from_llm,
)

logger = logging.getLogger(__name__)


class OpenAIProvider:
    name = "openai"

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_seconds: float,
        reasoning_effort: str = "low",
    ) -> None:
        self.model = model
        self._reasoning_effort = reasoning_effort
        self._timeout = timeout_seconds
        # Retries are owned by the router, not the SDK.
        self._client = AsyncOpenAI(api_key=api_key, timeout=timeout_seconds, max_retries=0)

    @property
    def configured(self) -> bool:
        return bool(self.model)

    async def extract_profile(self, request: ProviderProfileRequest) -> ProviderProfileResult:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "instructions": build_extraction_system_prompt(request),
            "input": [{"role": "user", "content": build_extraction_user_content(request)}],
            "text_format": LLMProfileExtraction,
            "store": False,
        }
        if self._reasoning_effort:
            kwargs["reasoning"] = {"effort": self._reasoning_effort}
        parsed, in_tokens, out_tokens = await self._parse(kwargs, "The primary provider")
        assert isinstance(parsed, LLMProfileExtraction)
        try:
            draft = draft_from_llm(parsed)
        except InvalidProviderOutputError as exc:
            raise ProviderError(
                "The primary provider returned invalid structured output.",
                FailureClass.INVALID_OUTPUT,
            ) from exc
        return ProviderProfileResult(
            provider=self.name,
            model=self.model,
            draft=draft,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
        )

    async def generate(self, request: ProviderGenerationRequest) -> ProviderGenerationResult:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "instructions": build_generation_system_prompt(request),
            "input": [{"role": "user", "content": build_generation_user_content(request)}],
            "text_format": LLMGenerationBundle,
            "store": False,
        }
        if self._reasoning_effort:
            kwargs["reasoning"] = {"effort": self._reasoning_effort}
        parsed, in_tokens, out_tokens = await self._parse(kwargs, "The primary provider")
        assert isinstance(parsed, LLMGenerationBundle)
        try:
            bundle = bundle_from_llm(parsed)
        except InvalidProviderOutputError as exc:
            raise ProviderError(
                "The primary provider returned invalid structured output.",
                FailureClass.INVALID_OUTPUT,
            ) from exc
        return ProviderGenerationResult(
            provider=self.name,
            model=self.model,
            bundle=bundle,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
        )

    async def _parse(
        self, kwargs: dict[str, Any], label: str
    ) -> tuple[LLMProfileExtraction | LLMGenerationBundle, int, int]:
        try:
            async with asyncio.timeout(self._timeout):
                response = await self._client.responses.parse(**kwargs)
        except TimeoutError as exc:
            raise ProviderError(f"{label} timed out.", FailureClass.TIMEOUT) from exc
        except openai.APIConnectionError as exc:
            raise ProviderError(
                "Could not reach the primary provider.", FailureClass.NETWORK
            ) from exc
        except openai.APIStatusError as exc:
            raise _translate_status(exc.status_code) from exc
        except openai.OpenAIError as exc:
            raise ProviderError(f"{label} request failed.", FailureClass.UNKNOWN) from exc
        parsed = response.output_parsed
        if not isinstance(parsed, (LLMProfileExtraction, LLMGenerationBundle)):
            raise ProviderError(
                f"{label} returned an invalid structured output.",
                FailureClass.INVALID_OUTPUT,
            )
        usage = response.usage
        in_tokens = int(getattr(usage, "input_tokens", 0) or 0)
        out_tokens = int(getattr(usage, "output_tokens", 0) or 0)
        return parsed, in_tokens, out_tokens


def _translate_status(status_code: int) -> ProviderError:
    """Map an HTTP status to a sanitized failure class."""
    if status_code == 429:
        return ProviderError("The primary provider is rate limited.", FailureClass.RATE_LIMIT)
    if status_code >= 500:
        return ProviderError("The primary provider had a server error.", FailureClass.SERVER)
    return ProviderError(
        "The primary provider rejected the configuration or request.",
        FailureClass.AUTH,
    )
