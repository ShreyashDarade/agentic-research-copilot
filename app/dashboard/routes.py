"""HTML pages. Every form uses the same services as the JSON API."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from cashews import cache
from fastapi import APIRouter, Depends, Form, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from starlette.datastructures import UploadFile

from app.api.providers import describe_provider
from app.core.auth import CurrentUser
from app.core.config import Settings, get_settings
from app.core.rate_limit import rate_limiter
from app.dashboard.markdown import render_markdown
from app.database.models.runs import ReviewDecision, RunStatus
from app.llm.factory import ProviderRequestError
from app.llm.providers import PROVIDERS, ProviderName
from app.schemas.runs import CreateRunRequest, ReviewPlanRequest
from app.services.alerts import list_active_alerts
from app.services.files import FileRejectedError, FileServiceDependency
from app.services.health import check_dependencies
from app.services.providers import (
    LlmConnectionServiceDependency,
    ModelNotAvailableError,
    ProviderNotConnectedError,
)
from app.services.runs import (
    ResearchRunServiceDependency,
    ReviewNotesMissingError,
    shared_report_key,
)

RUNS_PER_PAGE = 20
WORKFLOW_STEPS = {
    "plan_questions": "Plan questions",
    "review_plan": "Your plan review",
    "collect_sources": "Collect sources",
    "retrieve_evidence": "Find evidence",
    "extract_claims": "Extract claims",
    "verify_claims": "Verify claims",
    "write_report": "Write report",
    "review_report": "Your review",
}
STATUS_LABELS = {
    RunStatus.queued: "Queued",
    RunStatus.running: "Running",
    RunStatus.awaiting_plan_review: "Plan needs review",
    RunStatus.awaiting_approval: "Needs review",
    RunStatus.completed: "Approved",
    RunStatus.rejected: "Rejected",
    RunStatus.failed: "Failed",
    RunStatus.cancelled: "Cancelled",
}

FORM_ERRORS = {
    "topic": "Write a topic of 3 to 500 characters.",
    "source_urls": "Write up to 20 full addresses that start with https://, one per line.",
    "file_ids": "Add up to 5 files.",
    "constraints": "Shorten the constraints to 2,000 characters.",
    "provider": "Choose a model from the list.",
    "allowed_domains": "Write site names such as example.com, one per line.",
    "blocked_domains": "Write site names such as example.com, one per line.",
    "country": "Use a two-letter country code such as IN or US.",
}

router = APIRouter()
# Pages that work without signing in.
public_router = APIRouter()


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
    search: str = "",
    page: int = 1,
) -> HTMLResponse:
    return await _render_run_list(
        request, runs, connections, run_status=status, search=search, page=max(page, 1)
    )


async def _render_run_list(
    request: Request,
    runs: ResearchRunServiceDependency,
    connections: LlmConnectionServiceDependency,
    *,
    run_status: RunStatus | None = None,
    search: str = "",
    page: int = 1,
    form: dict[str, str] | None = None,
    error: str | None = None,
) -> HTMLResponse:
    # One extra row tells whether there is a next page.
    found = await runs.list_runs(
        status=run_status,
        search=search.strip()[:200] or None,
        limit=RUNS_PER_PAGE + 1,
        offset=(page - 1) * RUNS_PER_PAGE,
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
            "search": search,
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
    file_service: FileServiceDependency,
) -> Response:
    form = await request.form()
    text = {name: value for name, value in form.items() if isinstance(value, str)}
    # Browsers send one empty file when the user chose none.
    uploads = [item for item in form.getlist("files") if isinstance(item, UploadFile) and item.size]
    try:
        if len(uploads) > 5:
            raise FileRejectedError(FORM_ERRORS["file_ids"])
        file_ids = [(await file_service.save(upload)).id for upload in uploads]
        run = await runs.start_run(_read_run_form(text, file_ids))
    except ValidationError as error:
        field = str(error.errors()[0]["loc"][-1])
        names = [str(part) for part in error.errors()[0]["loc"] if str(part) in FORM_ERRORS]
        message = FORM_ERRORS.get(names[-1] if names else field, "Check the form and try again.")
        return await _render_run_list(request, runs, connections, form=text, error=message)
    except (
        FileRejectedError,
        ModelNotAvailableError,
        ProviderNotConnectedError,
        ProviderRequestError,
    ) as error:
        return await _render_run_list(request, runs, connections, form=text, error=str(error))
    return _redirect(f"/runs/{run.id}")


def _read_run_form(text: dict[str, str], file_ids: list[str]) -> CreateRunRequest:
    return CreateRunRequest.model_validate(
        {
            "topic": text.get("topic", "").strip(),
            "source_urls": text.get("source_urls", "").split(),
            "file_ids": file_ids,
            "constraints": text.get("constraints", "").strip() or None,
            "provider": text.get("provider") or None,
            "options": {
                "depth": text.get("depth", "standard"),
                "focus": text.get("focus", "web"),
                "recency": text.get("recency") or None,
                "country": text.get("country", "").strip().upper() or None,
                "allowed_domains": text.get("allowed_domains", "").split(),
                "blocked_domains": text.get("blocked_domains", "").split(),
                "review_plan": "review_plan" in text,
                "search_web": "search_web" in text,
            },
        }
    )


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


@router.post("/runs/{run_id}/plan")
async def review_plan(
    run_id: str, runs: ResearchRunServiceDependency, questions: Annotated[str, Form()] = ""
) -> RedirectResponse:
    lines = [line for line in questions.splitlines() if line.strip()]
    try:
        plan = ReviewPlanRequest.model_validate({"questions": lines})
    except ValidationError as error:
        raise ReviewNotesMissingError("Write 1 to 8 questions, one per line.") from error
    await runs.review_plan(run_id, plan.questions)
    return _redirect(f"/runs/{run_id}")


@router.post("/runs/{run_id}/review")
async def review_report(
    run_id: str,
    runs: ResearchRunServiceDependency,
    reviewer: CurrentUser,
    decision: Annotated[ReviewDecision, Form()],
    notes: Annotated[str, Form(max_length=2_000)] = "",
) -> RedirectResponse:
    await runs.review_report(
        run_id, decision=decision, reviewer=reviewer, notes=notes.strip() or None
    )
    return _redirect(f"/runs/{run_id}")


@router.post("/runs/{run_id}/cancel")
async def cancel_run(run_id: str, runs: ResearchRunServiceDependency) -> RedirectResponse:
    await runs.cancel_run(run_id)
    return _redirect(f"/runs/{run_id}")


@router.post("/runs/{run_id}/follow-ups")
@rate_limiter.limit(lambda: get_settings().create_run_rate_limit)
async def ask_follow_up(
    request: Request,
    run_id: str,
    runs: ResearchRunServiceDependency,
    question: Annotated[str, Form(min_length=3, max_length=500)],
) -> RedirectResponse:
    follow_up = await runs.ask_follow_up(run_id, question.strip())
    return _redirect(f"/runs/{run_id}#{follow_up.id}")


@router.post("/runs/{run_id}/share")
async def share_run(run_id: str, runs: ResearchRunServiceDependency) -> RedirectResponse:
    await runs.share_run(run_id)
    return _redirect(f"/runs/{run_id}#share")


@router.post("/runs/{run_id}/stop-sharing")
async def stop_sharing_run(run_id: str, runs: ResearchRunServiceDependency) -> RedirectResponse:
    await runs.stop_sharing_run(run_id)
    return _redirect(f"/runs/{run_id}#share")


@public_router.get("/shared/{share_token}")
async def show_shared_report(
    request: Request, share_token: str, runs: ResearchRunServiceDependency
) -> HTMLResponse:
    # Anyone with the link can open this page, so it is the most read one.
    key = shared_report_key(share_token)
    page: str | None = await cache.get(key)
    if page is None:
        run = await runs.get_shared_run(share_token)
        page = templates.get_template("shared_report.html").render(run=run)
        await cache.set(key, page, expire="10m")
    return HTMLResponse(page, headers={"X-Robots-Tag": "noindex"})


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
        {
            "active_page": "status",
            "health": await check_dependencies(settings),
            "alerts": await list_active_alerts(settings),
        },
    )


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=status.HTTP_303_SEE_OTHER)
