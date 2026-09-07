"""Configuration contract: defaults, limits, production hardening."""

import pytest
from pydantic import ValidationError

from interview_generator.config import get_settings


def test_safe_defaults() -> None:
    settings = get_settings()
    assert settings.env == "local"
    assert settings.provider_mode == "test"
    assert settings.resume_pii_minimization_enabled is True
    assert settings.question_count_max == 30
    assert settings.follow_ups_max == 3
    assert settings.max_role_title_chars == 200
    assert settings.max_job_description_chars == 20_000
    assert settings.max_resume_chars == 25_000
    assert settings.max_company_context_chars == 10_000
    assert settings.max_custom_requirements == 10
    assert settings.max_custom_requirement_chars == 500
    assert settings.max_body_bytes == 512_000


def test_question_secret_is_configurable_not_dev_default() -> None:
    settings = get_settings()
    assert settings.question_secret_bytes != b"dev-only-insecure-secret-do-not-use-in-production"
    assert len(settings.question_secret_bytes) > 8


def test_settings_are_cached() -> None:
    assert get_settings() is get_settings()


def test_production_requires_allowed_origins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "")
    get_settings.cache_clear()
    with pytest.raises(ValidationError):
        get_settings()


def test_production_requires_distinct_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://example.com")
    monkeypatch.setenv("QUESTION_ID_SECRET", "dev-only-insecure-secret-do-not-use-in-production")
    get_settings.cache_clear()
    with pytest.raises(ValidationError):
        get_settings()


def test_production_requires_internal_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://example.com")
    monkeypatch.delenv("INTERNAL_API_KEY", raising=False)
    get_settings.cache_clear()
    with pytest.raises(ValidationError):
        get_settings()


def test_production_requires_a_provider_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://example.com")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    get_settings.cache_clear()
    with pytest.raises(ValidationError):
        get_settings()


def test_valid_production_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://prep.example.com")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.env == "production"
    assert settings.allowed_origins == ["https://prep.example.com"]
