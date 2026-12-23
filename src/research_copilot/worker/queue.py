"""Durable background jobs, stored in PostgreSQL by Procrastinate."""

from procrastinate import App, PsycopgConnector

from research_copilot.core.config import get_settings

job_queue = App(
    connector=PsycopgConnector(conninfo=str(get_settings().database_url)),
    import_paths=["research_copilot.worker.jobs"],
)
