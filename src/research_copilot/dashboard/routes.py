"""HTML pages. Every form uses the same services as the JSON API."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from research_copilot.api.health import check_dependencies
from research_copilot.api.providers import describe_provider
from research_copilot.core.auth import CurrentUser
from research_copilot.core.config import Settings, get_settings
from research_copilot.core.rate_limit import rate_limiter
from research_copilot.dashboard.markdown import render_markdown
from research_copilot.database.models.runs import RunStatus
from research_copilot.llm.factory import ProviderRequestError
from research_copilot.llm.providers import PROVIDERS, ProviderName
from research_copilot.schemas.runs import CreateRunRequest
from research_copilot.services.providers import (
    LlmConnectionServiceDependency,
    ModelNotAvailableError,
    ProviderNotConnectedError,
)
from research_copilot.services.runs import ResearchRunServiceDependency

RUNS_PER_PAGE = 20
WORKFLOW_STEPS = {
    "plan_questions": "Plan questions",
    "collect_sources": "Collect sources",
    "retrieve_evidence": "Find evidence",
    "extract_claims": "Extract claims",
    "verify_claims": "Verify claims",
    "write_report": "Write report",
    "request_approval": "Your review",
}
STATUS_LABELS = {
    RunStatus.queued: "Queued",
    RunStatus.running: "Running",
    RunStatus.awaiting_approval: "Needs review",
    RunStatus.completed: "Approved",
    RunStatus.rejected: "Rejected",
    RunStatus.failed: "Failed",
}

FORM_ERRORS = {
    "topic": "Write a topic of 3 to 500 characters.",
    "source_urls": "Write up to 20 full addresses that start with https://, one per line.",
    "constraints": "Shorten the constraints to 2,000 characters.",
    "provider": "Choose a model from the list.",
}

router = APIRouter()


def format_utc(moment: datetime) -> str:
    # PostgreSQL returns times in the server's own time zone.
    return moment.astimezone(UTC).strftime("%d %b %Y, %H:%M UTC")


templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.filters.update(markdown=render_markdown, utc=format_utc)
templates.env.globals.update(
    status_labels=STATUS_LABELS, workflow_steps=WORKFLOW_STEPS, run_statuses=list(RunStatus)
)


def render_error_page(request: Request, message: str, status_code: int) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "error.html", {"message": message}, status_code=status_code
    )


@router.get("/")
async def show_runs(
    request: Request,
    runs: ResearchRunServiceDependency,
    connections: LlmConnectionServiceDependency,
    status: RunStatus | None = None,
    page: int = 1,
) -> HTMLResponse:
    return await _render_run_list(request, runs, connections, run_status=status, page=max(page, 1))


async def _render_run_list(
    request: Request,
    runs: ResearchRunServiceDependency,
    connections: LlmConnectionServiceDependency,
    *,
    run_status: RunStatus | None = None,
    page: int = 1,
    form: dict[str, str] | None = None,
    error: str | None = None,
) -> HTMLResponse:
    # One extra row tells whether there is a next page.
    found = await runs.list_runs(
        status=run_status, limit=RUNS_PER_PAGE + 1, offset=(page - 1) * RUNS_PER_PAGE
    )
    connected = await connections.list_connections()
    return templates.TemplateResponse(
        request,
        "run_list.html",
        {
            "active_page": "runs",
            "runs": found[:RUNS_PER_PAGE],
            "has_next_page": len(found) > RUNS_PER_PAGE,
            "page": page,
            "selected_status": run_status,
            "ready_providers": [
                describe_provider(name, connection)
                for name, connection in connected.items()
                if connection.selected_model
            ],
            "form": form or {},
            "error": error,
        },
        status_code=422 if error else 200,
    )


@router.post("/runs")
@rate_limiter.limit(lambda: get_settings().create_run_rate_limit)
async def start_run(
    request: Request,
    runs: ResearchRunServiceDependency,
    connections: LlmConnectionServiceDependency,
    topic: Annotated[str, Form()] = "",
    source_urls: Annotated[str, Form()] = "",
    constraints: Annotated[str, Form()] = "",
    provider: Annotated[str, Form()] = "",
) -> Response:
    form = {
        "topic": topic,
        "source_urls": source_urls,
        "constraints": constraints,
        "provider": provider,
    }
    try:
        body = CreateRunRequest.model_validate(
            {
                "topic": topic.strip(),
                "source_urls": source_urls.split(),
                "constraints": constraints.strip() or None,
                "provider": provider or None,
            }
        )
        run = await runs.start_run(body)
    except ValidationError as error:
        message = FORM_ERRORS[str(error.errors()[0]["loc"][0])]
        return await _render_run_list(request, runs, connections, form=form, error=message)
    except (ModelNotAvailableError, ProviderNotConnectedError) as error:
        return await _render_run_list(request, runs, connections, form=form, error=str(error))
    return _redirect(f"/runs/{run.id}")


@router.get("/runs/{run_id}")
async def show_run(
    request: Request, run_id: str, runs: ResearchRunServiceDependency
) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "run_detail.html", {"active_page": "runs", "run": await runs.get_run(run_id)}
    )


@router.get("/runs/{run_id}/progress")
async def show_run_progress(
    request: Request, run_id: str, runs: ResearchRunServiceDependency
) -> HTMLResponse:
    """The part of the run page that htmx refreshes while the run is working."""
    return templates.TemplateResponse(
        request, "run_progress.html", {"run": await runs.get_run(run_id)}
    )


@router.post("/runs/{run_id}/review")
async def review_run(
    run_id: str,
    runs: ResearchRunServiceDependency,
    reviewer: CurrentUser,
    approved: Annotated[bool, Form()],
    notes: Annotated[str, Form(max_length=2_000)] = "",
) -> RedirectResponse:
    await runs.review_run(run_id, approved=approved, reviewer=reviewer, notes=notes.strip() or None)
    return _redirect(f"/runs/{run_id}")


@router.post("/runs/{run_id}/retry")
async def retry_run(run_id: str, runs: ResearchRunServiceDependency) -> RedirectResponse:
    await runs.retry_run(run_id)
    return _redirect(f"/runs/{run_id}")


@router.post("/runs/{run_id}/delete")
async def delete_run(run_id: str, runs: ResearchRunServiceDependency) -> RedirectResponse:
    await runs.delete_run(run_id)
    return _redirect("/")


@router.get("/models")
async def show_models(
    request: Request, connections: LlmConnectionServiceDependency
) -> HTMLResponse:
    return await _render_models(request, connections)


async def _render_models(
    request: Request,
    connections: LlmConnectionServiceDependency,
    *,
    failed_provider: ProviderName | None = None,
    error: str | None = None,
) -> HTMLResponse:
    connected = await connections.list_connections()
    return templates.TemplateResponse(
        request,
        "models.html",
        {
            "active_page": "models",
            "providers": [describe_provider(name, connected.get(name)) for name in PROVIDERS],
            "failed_provider": failed_provider,
            "error": error,
        },
        status_code=422 if error else 200,
    )


@router.get("/models/{provider}/options")
async def show_model_options(
    request: Request, provider: ProviderName, connections: LlmConnectionServiceDependency
) -> HTMLResponse:
    """The model picker, loaded by htmx because it asks the provider for its live list."""
    models: list[str] = []
    error = None
    try:
        models = await connections.list_models(provider)
    except ProviderRequestError as request_error:
        error = str(request_error)
    connection = await connections.get_connection(provider)
    return templates.TemplateResponse(
        request,
        "model_options.html",
        {"provider": describe_provider(provider, connection), "models": models, "error": error},
    )


@router.post("/models/{provider}/api-key")
async def save_api_key(
    request: Request,
    provider: ProviderName,
    connections: LlmConnectionServiceDependency,
    api_key: Annotated[str, Form()] = "",
) -> Response:
    try:
        if not api_key.strip():
            raise ProviderRequestError("Paste an API key first.")
        await connections.save_api_key(provider, api_key.strip())
    except ProviderRequestError as error:
        return await _render_models(
            request, connections, failed_provider=provider, error=str(error)
        )
    return _redirect(f"/models#{provider.value}")


@router.post("/models/{provider}/model")
async def select_model(
    provider: ProviderName,
    connections: LlmConnectionServiceDependency,
    model: Annotated[str, Form()],
) -> RedirectResponse:
    await connections.select_model(provider, model)
    return _redirect(f"/models#{provider.value}")


@router.post("/models/{provider}/default")
async def make_default(
    provider: ProviderName, connections: LlmConnectionServiceDependency
) -> RedirectResponse:
    await connections.make_default(provider)
    return _redirect(f"/models#{provider.value}")


@router.post("/models/{provider}/disconnect")
async def disconnect_provider(
    provider: ProviderName, connections: LlmConnectionServiceDependency
) -> RedirectResponse:
    await connections.disconnect(provider)
    return _redirect(f"/models#{provider.value}")


@router.get("/status")
async def show_system_status(
    request: Request, settings: Annotated[Settings, Depends(get_settings)]
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "system_status.html",
        {"active_page": "status", "health": await check_dependencies(settings)},
    )


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=status.HTTP_303_SEE_OTHER)
