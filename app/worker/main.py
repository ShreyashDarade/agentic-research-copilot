"""Worker process: runs research jobs from the queue."""

import asyncio
import sys

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from prometheus_client import start_http_server
from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool

from app.agents.workflow.graph import build_research_graph
from app.core.cache import configure_cache
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.retrieval.store import EvidenceStore
from app.worker.jobs import WorkerResources
from app.worker.metrics import publish_system_metrics
from app.worker.queue import job_queue


async def work() -> None:
    settings = get_settings()
    evidence_store = await asyncio.to_thread(EvidenceStore.connect, settings)
    checkpoint_pool: AsyncConnectionPool[AsyncConnection[DictRow]] = AsyncConnectionPool(
        str(settings.database_url),
        open=False,
        max_size=settings.worker_concurrency + 2,
        check=AsyncConnectionPool.check_connection,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    async with checkpoint_pool, job_queue.open_async():
        checkpointer = AsyncPostgresSaver(checkpoint_pool)
        # LangGraph versions its own checkpoint tables; Liquibase manages all others.
        await checkpointer.setup()
        resources = WorkerResources(
            graph=build_research_graph(checkpointer), evidence_store=evidence_store
        )
        start_http_server(settings.worker_metrics_port)
        system_metrics = asyncio.create_task(publish_system_metrics())
        await job_queue.run_worker_async(
            queues=["research"],
            concurrency=settings.worker_concurrency,
            additional_context={"resources": resources},
            install_signal_handlers=sys.platform != "win32",
        )
        system_metrics.cancel()


def run() -> None:
    configure_logging()
    configure_cache()
    # psycopg's async connections do not support the default event loop on Windows.
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(work(), loop_factory=loop_factory)


if __name__ == "__main__":
    run()
