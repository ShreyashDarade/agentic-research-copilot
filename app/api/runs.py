"""JSON API for research runs."""

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status

from app.core.auth import CurrentUser
from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.database.models.runs import RunStatus
from app.schemas.runs import (
    AskFollowUpRequest,
    CreateRunRequest,
    FollowUpResponse,
    ReviewPlanRequest,
    ReviewReportRequest,
    RunDetailResponse,
    RunSummaryResponse,
)
from app.services.exports import CONTENT_TYPES, ReportFormat, export_report
from app.services.runs import (
    ResearchRunServiceDependency,
    RunStateConflictError,
)

router = APIRouter(prefix="/api/research-runs", tags=["Research runs"])


@router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=RunDetailResponse)
@rate_limiter.limit(lambda: get_settings().create_run_rate_limit)
async def create_run(
    request: Request, body: CreateRunRequest, service: ResearchRunServiceDependency
) -> object:
    """Queue a research run. Poll the run until it is awaiting_approval."""
    return await service.start_run(body)


@router.get("", response_model=list[RunSummaryResponse])
async def list_runs(
    service: ResearchRunServiceDependency,
    run_status: Annotated[RunStatus | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(max_length=200, description="Text in the topic")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> object:
    return await service.list_runs(status=run_status, search=search, limit=limit, offset=offset)


@router.get("/{run_id}", response_model=RunDetailResponse)
async def get_run(run_id: str, service: ResearchRunServiceDependency) -> object:
    return await service.get_run(run_id)


@router.put(
    "/{run_id}/plan", status_code=status.HTTP_202_ACCEPTED, response_model=RunDetailResponse
)
async def review_plan(
    run_id: str, body: ReviewPlanRequest, service: ResearchRunServiceDependency
) -> object:
    """Continue a run that waits for plan review, with the questions you send."""
    return await service.review_plan(run_id, body.questions)


@router.post(
    "/{run_id}/review", status_code=status.HTTP_202_ACCEPTED, response_model=RunDetailResponse
)
async def review_report(
    run_id: str,
    body: ReviewReportRequest,
    service: ResearchRunServiceDependency,
    reviewer: CurrentUser,
) -> object:
    """Approve or reject the draft, or ask for changes with `revise`."""
    return await service.review_report(
        run_id, decision=body.decision, reviewer=reviewer, notes=body.notes
    )


@router.post("/{run_id}/cancel", response_model=RunDetailResponse)
async def cancel_run(run_id: str, service: ResearchRunServiceDependency) -> object:
    return await service.cancel_run(run_id)


@router.post(
    "/{run_id}/follow-ups", status_code=status.HTTP_202_ACCEPTED, response_model=FollowUpResponse
)
@rate_limiter.limit(lambda: get_settings().create_run_rate_limit)
async def ask_follow_up(
    request: Request, run_id: str, body: AskFollowUpRequest, service: ResearchRunServiceDependency
) -> object:
    """Ask about the report. The answer appears in the run's `follow_ups`."""
    return await service.ask_follow_up(run_id, body.question)


@router.post("/{run_id}/share", response_model=RunDetailResponse)
async def share_run(run_id: str, service: ResearchRunServiceDependency) -> object:
    """Create a link to `/shared/{share_token}` that needs no sign-in."""
    return await service.share_run(run_id)


@router.delete("/{run_id}/share", response_model=RunDetailResponse)
async def stop_sharing_run(run_id: str, service: ResearchRunServiceDependency) -> object:
    return await service.stop_sharing_run(run_id)


@router.post(
    "/{run_id}/retry", status_code=status.HTTP_202_ACCEPTED, response_model=RunDetailResponse
)
async def retry_run(run_id: str, service: ResearchRunServiceDependency) -> object:
    """Continue a failed run from its last completed step."""
    return await service.retry_run(run_id)


@router.get("/{run_id}/report.{report_format}", response_class=Response)
async def download_report(
    run_id: str, report_format: ReportFormat, service: ResearchRunServiceDependency
) -> Response:
    """Download the report as `md`, `docx` or `pdf`."""
    run = await service.get_run(run_id)
    report = run.final_report or run.draft_report
    if report is None:
        raise RunStateConflictError("This run has no report yet.")
    return Response(
        await export_report(report, report_format),
        media_type=CONTENT_TYPES[report_format],
        headers={"Content-Disposition": f'attachment; filename="{run.id}.{report_format}"'},
    )


@router.delete("/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_run(run_id: str, service: ResearchRunServiceDependency) -> None:
    await service.delete_run(run_id)
 