"""Web process: JSON API, dashboard, health checks and metrics."""

import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_fastapi_instrumentator import Instrumentator
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from research_copilot.api import health, providers, runs
from research_copilot.core.auth import require_user
from research_copilot.core.config import get_settings
from research_copilot.core.logging import configure_logging
from research_copilot.core.middleware import BrowserProtectionMiddleware
from research_copilot.core.rate_limit import rate_limiter
from research_copilot.dashboard import routes as page_routes
from research_copilot.database.session import get_engine
from research_copilot.llm.factory import ProviderRequestError
from research_copilot.services.providers import (
    ModelNotAvailableError,
    ProviderNotConnectedError,
)
from research_copilot.services.runs import RunNotFoundError, RunStateConflictError
from research_copilot.worker.queue import job_queue

STATIC_FILES = Path(__file__).parents[1] / "dashboard" / "static"

_ERROR_STATUS_CODES: dict[type[Exception], int] = {
    RunNotFoundError: 404,
    ProviderNotConnectedError: 409,
    ModelNotAvailableError: 409,
    RunStateConflictError: 409,
    ProviderRequestError: 422,
}


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    async with job_queue.open_async():
        yield
    await get_engine().dispose()


async def show_domain_error(request: Request, error: Exception) -> Response:
    status_code = _ERROR_STATUS_CODES[type(error)]
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": str(error)}, status_code=status_code)
    return page_routes.render_error_page(request, str(error), status_code)


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(
        title="Research Copilot",
        version="0.2.0",
        description="Collects sources, verifies claims and waits for human approval.",
        lifespan=lifespan,
    )
    app.state.limiter = rate_limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore[arg-type]
    for error_type in _ERROR_STATUS_CODES:
        app.add_exception_handler(error_type, show_domain_error)
    app.add_middleware(BrowserProtectionMiddleware)

    signed_in = [Depends(require_user)]
    app.include_router(health.router)
    app.include_router(providers.router, dependencies=signed_in)
    app.include_router(runs.router, dependencies=signed_in)
    app.include_router(page_routes.router, dependencies=signed_in, include_in_schema=False)
    app.mount("/static", StaticFiles(directory=STATIC_FILES), name="static")
    Instrumentator(excluded_handlers=["/metrics", "/health/.*", "/static/.*"]).instrument(
        app
    ).expose(app, include_in_schema=False)
    return app


def run() -> None:
    settings = get_settings()
    uvicorn.run(
        "research_copilot.api.server:create_app",
        factory=True,
        host=settings.api_host,
        port=settings.api_port,
        # psycopg's async connections do not support the default event loop on Windows.
        loop="asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto",
        log_config=None,
    )


if __name__ == "__main__":
    run()
