"""Interview question generation and feedback routes."""

from fastapi import APIRouter, Depends, Request, Response

from interview_generator.deps import (
    FeedbackRepositoryDep,
    OrchestratorDep,
    SettingsDep,
    enforce_rate_limit,
)
from interview_generator.obs import metrics
from interview_generator.schemas.enums import FeedbackCategory
from interview_generator.schemas.requests import (
    InterviewFeedbackRequest,
    InterviewQuestionsRequest,
)
from interview_generator.schemas.responses import (
    FeedbackAcceptedResponse,
    InterviewQuestionsResponse,
)

router = APIRouter()

_QUESTION_ROUTE_NAME = "/v1/interview/questions"
_FEEDBACK_ROUTE_NAME = "/v1/interview/feedback"


@router.post(_QUESTION_ROUTE_NAME, response_model=InterviewQuestionsResponse)
async def generate_questions(
    payload: InterviewQuestionsRequest,
    request: Request,
    response: Response,
    settings: SettingsDep,
    orchestrator: OrchestratorDep,
    _: None = Depends(enforce_rate_limit),
) -> InterviewQuestionsResponse:
    """Generate interview questions for one specific role."""
    request_id = getattr(request.state, "request_id", "unknown")
    for name, value in (
        ("job_description", payload.job_description),
        ("resume", payload.resume),
        ("company_context", payload.company_context),
        ("role_title", payload.role_title),
    ):
        if value:
            metrics.INPUT_CHARS.labels(route=_QUESTION_ROUTE_NAME, field=name).observe(len(value))
    result = await orchestrator.generate(payload, request_id=request_id)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post(_FEEDBACK_ROUTE_NAME, response_model=FeedbackAcceptedResponse)
async def submit_feedback(
    payload: InterviewFeedbackRequest,
    settings: SettingsDep,
    repository: FeedbackRepositoryDep,
    _: None = Depends(enforce_rate_limit),
) -> FeedbackAcceptedResponse:
    """Record anonymous feedback metadata for one question ID.

    The question ID is a non-reversible HMAC the service issued; no text
    is accepted or stored, and an ID that was never issued is still
    accepted-shaped (same response) to avoid an existence oracle — it
    simply lands in the data as feedback we cannot tie to a question.
    """
    await repository.add(
        question_id=payload.question_id,
        category=payload.category.value,
    )
    metrics.FEEDBACK_TOTAL.labels(category=payload.category.value).inc()
    return FeedbackAcceptedResponse(category=payload.category)


@router.get("/v1/interview/feedback/summary")
async def feedback_summary(repository: FeedbackRepositoryDep) -> dict[str, object]:
    """Aggregate feedback counts by category (no IDs, no text)."""
    counts = await repository.count_by_category()
    return {
        "total": sum(counts.values()),
        "by_category": {
            category.value: counts.get(category.value, 0) for category in FeedbackCategory
        },
    }
