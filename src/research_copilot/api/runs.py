"""JSON API for research runs."""

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status
from fastapi.responses import PlainTextResponse

from research_copilot.core.auth import CurrentUser
from research_copilot.core.config import get_settings
from research_copilot.core.rate_limit import rate_limiter
from research_copilot.database.models.runs import RunStatus
from research_copilot.schemas.runs import (
    CreateRunRequest,
    ReviewDecisionRequest,
    RunDetailResponse,
    RunSummaryResponse,
)
from research_copilot.services.runs import (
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
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> object:
    return await service.list_runs(status=run_status, limit=limit, offset=offset)


@router.get("/{run_id}", response_model=RunDetailResponse)
async def get_run(run_id: str, service: ResearchRunServiceDependency) -> object:
    return await service.get_run(run_id)


@router.post(
    "/{run_id}/review", status_code=status.HTTP_202_ACCEPTED, response_model=RunDetailResponse
)
async def review_run(
    run_id: str,
    body: ReviewDecisionRequest,
    service: ResearchRunServiceDependency,
    reviewer: CurrentUser,
) -> object:
    """Approve or reject the draft report of a paused run."""
    return await service.review_run(
        run_id, approved=body.approved, reviewer=reviewer, notes=body.notes
    )


@router.post(
    "/{run_id}/retry", status_code=status.HTTP_202_ACCEPTED, response_model=RunDetailResponse
)
async def retry_run(run_id: str, service: ResearchRunServiceDependency) -> object:
    """Continue a failed run from its last completed step."""
    return await service.retry_run(run_id)


@router.get("/{run_id}/report.md", response_class=PlainTextResponse)
async def download_report(run_id: str, service: ResearchRunServiceDependency) -> Response:
    run = await service.get_run(run_id)
    report = run.final_report or run.draft_report
    if report is None:
        raise RunStateConflictError("This run has no report yet.")
    return Response(
        report,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{run.id}.md"'},
    )


@router.delete("/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_run(run_id: str, service: ResearchRunServiceDependency) -> None:
    await service.delete_run(run_id)
