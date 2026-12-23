"""Check the services the app depends on."""

import asyncio
from collections.abc import Awaitable
from typing import cast

import httpx
from pydantic import BaseModel
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text

from app.core.config import Settings
from app.database.session import get_engine


class ReadinessResponse(BaseModel):
    ready: bool
    database: bool
    vector_store: bool
    worker: bool
    cache: bool | None


async def check_dependencies(settings: Settings) -> ReadinessResponse:
    (database, worker), vector_store, cache_is_up = await asyncio.gather(
        _check_database_and_worker(), _check_vector_store(settings), _check_cache(settings)
    )
    return ReadinessResponse(
        ready=database and vector_store,
        database=database,
        vector_store=vector_store,
        worker=worker,
        cache=cache_is_up,
    )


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


async def _check_cache(settings: Settings) -> bool | None:
    if settings.redis_url is None:
        return None
    try:
        async with Redis.from_url(
            settings.redis_url, socket_connect_timeout=1, socket_timeout=1
        ) as redis:
            return await cast(Awaitable[bool], redis.ping())
    except RedisError:
        return False
