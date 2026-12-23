"""Liveness and readiness checks for Docker, Kubernetes and the dashboard."""

import asyncio
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import text

from research_copilot.core.config import Settings, get_settings
from research_copilot.database.session import get_engine

router = APIRouter(prefix="/health", tags=["Health"])


class LivenessResponse(BaseModel):
    status: str


class ReadinessResponse(BaseModel):
    ready: bool
    database: bool
    vector_store: bool
    worker: bool


@router.get("/live")
async def check_liveness() -> LivenessResponse:
    """The process is running. Checks no dependency, so an outage never restarts the app."""
    return LivenessResponse(status="ok")


async def check_dependencies(settings: Settings) -> ReadinessResponse:
    (database, worker), vector_store = await asyncio.gather(
        _check_database_and_worker(), _check_vector_store(settings)
    )
    return ReadinessResponse(
        ready=database and vector_store,
        database=database,
        vector_store=vector_store,
        worker=worker,
    )


@router.get("/ready")
async def check_readiness(
    response: Response, settings: Annotated[Settings, Depends(get_settings)]
) -> ReadinessResponse:
    """The app can serve requests. `worker` shows whether queued runs are being processed."""
    readiness = await check_dependencies(settings)
    if not readiness.ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return readiness


async def _check_database_and_worker() -> tuple[bool, bool]:
    try:
        async with asyncio.timeout(3), get_engine().connect() as connection:
            worker_is_alive = await connection.scalar(
                text(
                    "SELECT EXISTS (SELECT 1 FROM procrastinate_workers "
                    "WHERE last_heartbeat > now() - interval '30 seconds')"
                )
            )
    except Exception:
        return False, False
    return True, bool(worker_is_alive)


async def _check_vector_store(settings: Settings) -> bool:
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            return (await client.get(f"{settings.qdrant_url}/readyz")).is_success
    except httpx.HTTPError:
        return False
