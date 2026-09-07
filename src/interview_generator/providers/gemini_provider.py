"""Gemini provider (BACKUP) using the official google-genai SDK.

Same contract as the OpenAI provider: structured output against the
shared wire schemas (``response_schema``), translated into the
provider-agnostic results. SDK exceptions never propagate — they become
sanitized :class:`ProviderError` subclasses.
"""

import asyncio
import json
from typing import Any

from google import genai
from google.genai import types
from pydantic import ValidationError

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


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_seconds: float,
    ) -> None:
        self.model = model
        self._timeout = timeout_seconds
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=int(timeout_seconds * 1000)),
        )

    @property
    def configured(self) -> bool:
        return bool(self.model)

    async def extract_profile(self, request: ProviderProfileRequest) -> ProviderProfileResult:
        parsed, in_tokens, out_tokens = await self._parse(
            system=build_extraction_system_prompt(request),
            contents=build_extraction_user_content(request),
            schema=LLMProfileExtraction,
        )
        if parsed is None:
            raise ProviderError(
                "The backup provider returned an invalid structured output.",
                FailureClass.INVALID_OUTPUT,
            )
        assert isinstance(parsed, LLMProfileExtraction)
        try:
            draft = draft_from_llm(parsed)
        except InvalidProviderOutputError as exc:
            raise ProviderError(
                "The backup provider returned invalid structured output.",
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
        parsed, in_tokens, out_tokens = await self._parse(
            system=build_generation_system_prompt(request),
            contents=build_generation_user_content(request),
            schema=LLMGenerationBundle,
        )
        if parsed is None:
            raise ProviderError(
                "The backup provider returned an invalid structured output.",
                FailureClass.INVALID_OUTPUT,
            )
        assert isinstance(parsed, LLMGenerationBundle)
        try:
            bundle = bundle_from_llm(parsed)
        except InvalidProviderOutputError as exc:
            raise ProviderError(
                "The backup provider returned invalid structured output.",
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
        self,
        *,
        system: str,
        contents: str,
        schema: type[LLMProfileExtraction | LLMGenerationBundle],
    ) -> tuple[LLMProfileExtraction | LLMGenerationBundle | None, int, int]:
        config = types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_schema=schema,
            temperature=0.1,
        )
        try:
            async with asyncio.timeout(self._timeout):
                response = await self._client.aio.models.generate_content(
                    model=self.model,
                    contents=contents,
                    config=config,
                )
        except TimeoutError as exc:
            raise ProviderError("The backup provider timed out.", FailureClass.TIMEOUT) from exc
        except genai.errors.APIError as exc:
            raise _translate_genai_error(exc) from exc
        except Exception as exc:  # SDK exception taxonomy is incomplete
            raise ProviderError(
                "The backup provider request failed.", FailureClass.UNKNOWN
            ) from exc
        parsed = _parse_response(response, schema)
        usage = getattr(response, "usage_metadata", None)
        in_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
        out_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
        return parsed, in_tokens, out_tokens


def _parse_response(
    response: Any, schema: type[LLMProfileExtraction | LLMGenerationBundle]
) -> LLMProfileExtraction | LLMGenerationBundle | None:
    """Prefer the SDK-parsed object; fall back to manual JSON validation."""
    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, (LLMProfileExtraction, LLMGenerationBundle)):
        return parsed
    text = getattr(response, "text", None)
    if not isinstance(text, str) or not text:
        return None
    try:
        return schema.model_validate(json.loads(text))
    except (json.JSONDecodeError, ValidationError):
        return None


def _translate_genai_error(exc: genai.errors.APIError) -> ProviderError:
    code = getattr(exc, "code", None) or 0
    if code == 429:
        return ProviderError("The backup provider is rate limited.", FailureClass.RATE_LIMIT)
    if code >= 500:
        return ProviderError("The backup provider had a server error.", FailureClass.SERVER)
    if code in (400, 401, 403, 404):
        return ProviderError(
            "The backup provider rejected the configuration or request.",
            FailureClass.AUTH,
        )
    return ProviderError("The backup provider request failed.", FailureClass.UNKNOWN)
