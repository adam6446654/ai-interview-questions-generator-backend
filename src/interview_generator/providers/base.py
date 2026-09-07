"""Provider contract.

A provider does two things: extract a role profile, and generate a
question bundle against a deterministic plan. Provider SDK objects,
exception types, and wire formats must stop at each provider module's
boundary — the rest of the application only ever sees the dataclasses
and :class:`ProviderError` subclasses carrying a ``failure_class`` from
the closed set in :class:`FailureClass`, which is what metrics and
failover decisions key on.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from interview_generator.coverage.planner import CoveragePlan
from interview_generator.gapprobe import GapAnalysis
from interview_generator.profile.role_profile import ProfileExtractionDraft, RoleProfile
from interview_generator.profile.round_sense import RoundPlan
from interview_generator.providers.schemas import GenerationBundle
from interview_generator.sources.spans import SpanCollection


class FailureClass(StrEnum):
    """Safe, closed-set classification of provider failures for metrics."""

    TIMEOUT = "timeout"
    NETWORK = "network"
    RATE_LIMIT = "rate_limit"
    SERVER = "server"
    AUTH = "auth"
    INVALID_OUTPUT = "invalid_output"
    UNKNOWN = "unknown"

    @property
    def retryable(self) -> bool:
        """Auth/config faults are never retried; transient classes are."""
        return self in {
            FailureClass.TIMEOUT,
            FailureClass.NETWORK,
            FailureClass.RATE_LIMIT,
            FailureClass.SERVER,
            FailureClass.INVALID_OUTPUT,
        }


class ProviderError(Exception):
    """Base for provider failures with a sanitized, non-content message."""

    def __init__(self, message: str, failure_class: FailureClass) -> None:
        super().__init__(message)
        self.failure_class = failure_class

    @property
    def retryable(self) -> bool:
        return self.failure_class.retryable


@dataclass(frozen=True)
class ProviderProfileRequest:
    """Everything profile extraction needs, resolved to concrete values."""

    role_title: str
    seniority_request: str  # "auto" or the explicitly requested level
    audience: str
    language: str
    spans: SpanCollection
    extra_instruction: str | None = None  # set on the single bounded repair retry


@dataclass(frozen=True)
class ProviderProfileResult:
    provider: str
    model: str
    draft: ProfileExtractionDraft
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass(frozen=True)
class ProviderGenerationRequest:
    """Everything question generation needs, resolved to concrete values."""

    role_title: str
    profile: RoleProfile
    plan: CoveragePlan
    round_plan: RoundPlan
    spans: SpanCollection
    audience: str
    question_count: int
    follow_ups_max: int
    #: Requirement ID → deterministic GapProbe analysis.
    gap_analyses: tuple[tuple[str, GapAnalysis], ...]
    has_company_context: bool
    language: str
    reverse_categories: tuple[str, ...]
    extra_instruction: str | None = None


@dataclass(frozen=True)
class ProviderGenerationResult:
    provider: str
    model: str
    bundle: GenerationBundle
    input_tokens: int = 0
    output_tokens: int = 0


class InterviewProvider(Protocol):
    """Interface every provider (OpenAI, Gemini, test doubles) implements."""

    name: str
    model: str

    @property
    def configured(self) -> bool: ...

    async def extract_profile(self, request: ProviderProfileRequest) -> ProviderProfileResult: ...

    async def generate(self, request: ProviderGenerationRequest) -> ProviderGenerationResult: ...
