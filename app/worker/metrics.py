"""Publish the state of the job queue and the dependencies to Prometheus."""

import asyncio

import structlog
from sqlalchemy import text

from app.core.config import get_settings
from app.core.metrics import DEPENDENCY_UP, OLDEST_QUEUED_JOB_SECONDS, QUEUED_JOBS
from app.database.session import get_engine
from app.services.health import check_dependencies

logger = structlog.get_logger(__name__)

_QUEUE_STATE = text(
    "SELECT count(*), coalesce(extract(epoch FROM now() - min(deferred.at)), 0) "
    "FROM procrastinate_jobs AS job JOIN procrastinate_events AS deferred "
    "ON deferred.job_id = job.id AND deferred.type = 'deferred' "
    "WHERE job.status = 'todo' AND (job.scheduled_at IS NULL OR job.scheduled_at <= now())"
)


async def publish_system_metrics() -> None:
    while True:
        try:
            async with get_engine().connect() as connection:
                waiting, oldest = (await connection.execute(_QUEUE_STATE)).one()
            QUEUED_JOBS.set(waiting)
            OLDEST_QUEUED_JOB_SECONDS.set(float(oldest))
        except Exception:
            logger.warning("queue_metrics_unavailable", exc_info=True)
        health = await check_dependencies(get_settings())
        DEPENDENCY_UP.labels("database").set(health.database)
        DEPENDENCY_UP.labels("vector_store").set(health.vector_store)
        if health.cache is not None:
            DEPENDENCY_UP.labels("cache").set(health.cache)
        await asyncio.sleep(15)
