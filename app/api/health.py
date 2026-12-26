"""Liveness and readiness checks for Docker, Kubernetes and the dashboard."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.services.health import ReadinessResponse, check_dependencies

router = APIRouter(prefix="/health", tags=["Health"])


class LivenessResponse(BaseModel):
    status: str


@router.get("/live")
async def check_liveness() -> LivenessResponse:
    """The process is running. Checks no dependency, so an outage never restarts the app."""
    return LivenessResponse(status="ok")


@router.get("/ready")
async def check_readiness(
    response: Response, settings: Annotated[Settings, Depends(get_settings)]
) -> ReadinessResponse:
    """The app can serve requests. It also works, more slowly, without `cache` and `worker`."""
    readiness = await check_dependencies(settings)
    if not readiness.ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return readiness
 