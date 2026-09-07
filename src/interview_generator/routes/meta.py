"""Public metadata route: machine-readable contract options."""

from fastapi import APIRouter

from interview_generator.deps import SettingsDep
from interview_generator.schemas.enums import (
    Audience,
    InterviewRound,
    Seniority,
    SupportedLanguage,
)
from interview_generator.schemas.responses import MetaResponse

router = APIRouter()

_SERVICE_NAME = "neenja-ai-interview-questions-generator-backend"


@router.get("/v1/meta", response_model=MetaResponse)
async def get_meta(settings: SettingsDep) -> MetaResponse:
    """Everything a client needs to build valid requests — no internals."""
    return MetaResponse(
        service=_SERVICE_NAME,
        version=settings.app_version,
        audiences=tuple(a.value for a in Audience),
        rounds=tuple(r.value for r in InterviewRound),
        seniority_levels=tuple(s.value for s in Seniority),
        durations_minutes=(15, 30, 45, 60, 90),
        question_count_range=(3, settings.question_count_max),
        follow_ups_range=(0, settings.follow_ups_max),
        limits={
            "max_role_title_chars": settings.max_role_title_chars,
            "max_job_description_chars": settings.max_job_description_chars,
            "max_resume_chars": settings.max_resume_chars,
            "max_company_context_chars": settings.max_company_context_chars,
            "max_custom_requirements": settings.max_custom_requirements,
            "max_custom_requirement_chars": settings.max_custom_requirement_chars,
        },
        languages=tuple(lang.value for lang in SupportedLanguage),
    )
