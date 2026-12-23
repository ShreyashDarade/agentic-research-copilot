"""Use cases: start, list, review, retry and delete research runs."""

from collections.abc import Sequence
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from research_copilot.database.models.runs import Approval, ResearchRun, RunStatus
from research_copilot.database.session import SessionDependency
from research_copilot.llm.providers import ProviderName
from research_copilot.schemas.runs import CreateRunRequest
from research_copilot.services.providers import LlmConnectionService, ModelNotAvailableError
from research_copilot.worker.queue import job_queue


class RunNotFoundError(Exception):
    """No research run has this ID."""


class RunStateConflictError(Exception):
    """The run's current status does not allow this action."""


class ResearchRunService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def start_run(self, request: CreateRunRequest) -> ResearchRun:
        provider, model = await self._choose_model(request)
        run = ResearchRun(
            topic=request.topic,
            constraints=request.constraints,
            llm_provider=provider,
            llm_model=model,
            plan={"source_urls": [str(url) for url in request.source_urls]},
            status=RunStatus.queued,
        )
        self._session.add(run)
        await self._session.flush()
        await self._defer("advance_research_run", run.id)
        await self._session.commit()
        return await self.get_run(run.id)

    async def list_runs(
        self, *, status: RunStatus | None = None, limit: int = 25, offset: int = 0
    ) -> Sequence[ResearchRun]:
        query = select(ResearchRun).order_by(ResearchRun.created_at.desc())
        if status is not None:
            query = query.where(ResearchRun.status == status)
        return (await self._session.scalars(query.limit(limit).offset(offset))).all()

    async def get_run(self, run_id: str) -> ResearchRun:
        run = await self._session.get(ResearchRun, run_id, populate_existing=True)
        if run is None:
            raise RunNotFoundError("Research run not found")
        return run

    async def review_run(
        self, run_id: str, *, approved: bool, reviewer: str, notes: str | None
    ) -> ResearchRun:
        """Record the decision and let the paused workflow continue."""
        await self._change_status(run_id, RunStatus.awaiting_approval, RunStatus.queued)
        self._session.add(
            Approval(run_id=run_id, approved=approved, reviewer=reviewer, notes=notes)
        )
        await self._defer("advance_research_run", run_id)
        await self._session.commit()
        return await self.get_run(run_id)

    async def retry_run(self, run_id: str) -> ResearchRun:
        """Continue a failed run from its last completed step."""
        await self._change_status(run_id, RunStatus.failed, RunStatus.queued)
        await self._defer("advance_research_run", run_id)
        await self._session.commit()
        return await self.get_run(run_id)

    async def delete_run(self, run_id: str) -> None:
        run = await self.get_run(run_id)
        if run.status in (RunStatus.queued, RunStatus.running):
            raise RunStateConflictError("Wait for the run to pause or finish before deleting it.")
        await self._session.delete(run)
        await self._defer("delete_research_run_data", run_id)
        await self._session.commit()

    async def _choose_model(self, request: CreateRunRequest) -> tuple[ProviderName, str]:
        connections = LlmConnectionService(self._session)
        if request.provider is not None:
            connection = await connections.get_connection(request.provider)
        else:
            default = await connections.get_default_connection()
            if default is None:
                raise ModelNotAvailableError("Add an API key and choose a model first.")
            connection = default
        provider = ProviderName(connection.provider)
        if request.model is None or request.model == connection.selected_model:
            if connection.selected_model is None:
                raise ModelNotAvailableError(f"Choose a model for {provider.value} first.")
            return provider, connection.selected_model
        if request.model not in await connections.list_models(provider):
            raise ModelNotAvailableError(f"This API key cannot use {request.model}.")
        return provider, request.model

    async def _change_status(self, run_id: str, current: RunStatus, new: RunStatus) -> None:
        # One conditional UPDATE, so two reviewers cannot both decide the same run.
        changed = await self._session.scalar(
            update(ResearchRun)
            .where(ResearchRun.id == run_id, ResearchRun.status == current)
            .values(status=new, error_message=None)
            .returning(ResearchRun.id)
        )
        if changed is None:
            run = await self.get_run(run_id)
            raise RunStateConflictError(
                f"The run is {run.status.value.replace('_', ' ')}, "
                f"not {current.value.replace('_', ' ')}."
            )

    async def _defer(self, job_name: str, run_id: str) -> None:
        # Runs on the session's own connection: the job exists only if the change commits.
        connection = await self._session.connection()
        raw_connection: Any = await connection.get_raw_connection()
        await job_queue.configure_task(
            job_name,
            queue="research",
            lock=run_id,
            connection=raw_connection.driver_connection,
        ).defer_async(run_id=run_id)


def get_research_run_service(session: SessionDependency) -> ResearchRunService:
    return ResearchRunService(session)


ResearchRunServiceDependency = Annotated[ResearchRunService, Depends(get_research_run_service)]
