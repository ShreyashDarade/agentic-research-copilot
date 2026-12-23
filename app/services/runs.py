"""Use cases: start, list, steer, review, question and delete research runs."""

from collections.abc import Sequence
from secrets import token_urlsafe
from typing import Annotated, Any

from cashews import cache
from fastapi import Depends
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.files import UploadedFile
from app.database.models.runs import (
    Approval,
    FollowUp,
    ResearchRun,
    ReviewDecision,
    RunStatus,
)
from app.database.session import SessionDependency
from app.llm.providers import ProviderName
from app.schemas.runs import CreateRunRequest
from app.services.providers import LlmConnectionService, ModelNotAvailableError
from app.worker.queue import job_queue


def shared_report_key(share_token: str) -> str:
    return f"shared-report:{share_token}"


class RunNotFoundError(Exception):
    """No research run has this ID."""


class ReviewNotesMissingError(Exception):
    """A request for changes does not say what to change."""


class UnknownFileError(Exception):
    """A file does not exist or already belongs to another run."""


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
            options=request.options.model_dump(mode="json"),
            plan={"source_urls": [str(url) for url in request.source_urls]},
            status=RunStatus.queued,
        )
        self._session.add(run)
        await self._session.flush()
        await self._attach_files(run.id, request.file_ids)
        await self._defer("advance_research_run", run.id)
        await self._session.commit()
        return await self.get_run(run.id)

    async def list_runs(
        self,
        *,
        status: RunStatus | None = None,
        search: str | None = None,
        limit: int = 25,
        offset: int = 0,
    ) -> Sequence[ResearchRun]:
        query = select(ResearchRun).order_by(ResearchRun.created_at.desc())
        if status is not None:
            query = query.where(ResearchRun.status == status)
        if search:
            query = query.where(ResearchRun.topic.icontains(search, autoescape=True))
        return (await self._session.scalars(query.limit(limit).offset(offset))).all()

    async def get_run(self, run_id: str) -> ResearchRun:
        run = await self._session.get(ResearchRun, run_id, populate_existing=True)
        if run is None:
            raise RunNotFoundError("Research run not found")
        return run

    async def review_plan(self, run_id: str, questions: list[str]) -> ResearchRun:
        """Research the questions as the reviewer left them."""
        run = await self._change_status(run_id, RunStatus.awaiting_plan_review, to=RunStatus.queued)
        run.plan = {**run.plan, "questions": questions, "is_reviewed": True}
        await self._defer("advance_research_run", run_id)
        await self._session.commit()
        return await self.get_run(run_id)

    async def review_report(
        self, run_id: str, *, decision: ReviewDecision, reviewer: str, notes: str | None
    ) -> ResearchRun:
        """Record the decision and let the paused workflow continue."""
        if decision is ReviewDecision.revise and not notes:
            raise ReviewNotesMissingError("Describe what to change in the report.")
        await self._change_status(run_id, RunStatus.awaiting_approval, to=RunStatus.queued)
        self._session.add(
            Approval(run_id=run_id, decision=decision, reviewer=reviewer, notes=notes)
        )
        await self._defer("advance_research_run", run_id)
        await self._session.commit()
        return await self.get_run(run_id)

    async def cancel_run(self, run_id: str) -> ResearchRun:
        """Stop a run. The worker notices at the next agent action or workflow step."""
        await self._change_status(
            run_id,
            RunStatus.queued,
            RunStatus.running,
            RunStatus.awaiting_plan_review,
            RunStatus.awaiting_approval,
            to=RunStatus.cancelled,
        )
        await self._session.commit()
        return await self.get_run(run_id)

    async def ask_follow_up(self, run_id: str, question: str) -> FollowUp:
        """Answer a question from the evidence the run has already collected."""
        run = await self.get_run(run_id)
        if run.status not in (RunStatus.awaiting_approval, RunStatus.completed):
            raise RunStateConflictError("Ask a question once the report is written.")
        follow_up = FollowUp(run_id=run_id, question=question)
        self._session.add(follow_up)
        await self._session.flush()
        await self._defer("answer_follow_up", run_id, follow_up_id=follow_up.id)
        await self._session.commit()
        return follow_up

    async def retry_run(self, run_id: str) -> ResearchRun:
        """Continue a failed run from its last completed step."""
        await self._change_status(run_id, RunStatus.failed, to=RunStatus.queued)
        await self._defer("advance_research_run", run_id)
        await self._session.commit()
        return await self.get_run(run_id)

    async def share_run(self, run_id: str) -> ResearchRun:
        """Create a secret link that shows the final report without signing in."""
        run = await self.get_run(run_id)
        if run.final_report is None:
            raise RunStateConflictError("Approve the report before sharing it.")
        if run.share_token is None:
            run.share_token = token_urlsafe(32)
            await self._session.commit()
        return run

    async def stop_sharing_run(self, run_id: str) -> ResearchRun:
        run = await self.get_run(run_id)
        if run.share_token is not None:
            await cache.delete(shared_report_key(run.share_token))
            run.share_token = None
            await self._session.commit()
        return run

    async def get_shared_run(self, share_token: str) -> ResearchRun:
        run: ResearchRun | None = await self._session.scalar(
            select(ResearchRun).where(ResearchRun.share_token == share_token)
        )
        if run is None:
            raise RunNotFoundError("This report is not shared.")
        return run

    async def delete_run(self, run_id: str) -> None:
        run = await self.get_run(run_id)
        if run.status in (RunStatus.queued, RunStatus.running):
            raise RunStateConflictError("Wait for the run to pause or finish before deleting it.")
        if run.share_token is not None:
            await cache.delete(shared_report_key(run.share_token))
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

    async def _attach_files(self, run_id: str, file_ids: list[str]) -> None:
        for file_id in file_ids:
            attached = await self._session.scalar(
                update(UploadedFile)
                .where(UploadedFile.id == file_id, UploadedFile.run_id.is_(None))
                .values(run_id=run_id)
                .returning(UploadedFile.id)
            )
            if attached is None:
                raise UnknownFileError("Upload the file again. It was not found or already used.")

    async def _change_status(self, run_id: str, *current: RunStatus, to: RunStatus) -> ResearchRun:
        # One conditional UPDATE, so two people cannot both decide the same run.
        run: ResearchRun | None = await self._session.scalar(
            update(ResearchRun)
            .where(ResearchRun.id == run_id, ResearchRun.status.in_(current))
            .values(status=to, error_message=None)
            .returning(ResearchRun)
            .execution_options(populate_existing=True)
        )
        if run is None:
            run = await self.get_run(run_id)
            raise RunStateConflictError(
                f"This is not possible while the run is {run.status.value.replace('_', ' ')}."
            )
        return run

    async def _defer(self, job_name: str, run_id: str, **arguments: str) -> None:
        # Runs on the session's own connection: the job exists only if the change commits.
        connection = await self._session.connection()
        raw_connection: Any = await connection.get_raw_connection()
        await job_queue.configure_task(
            job_name,
            queue="research",
            lock=run_id,
            connection=raw_connection.driver_connection,
        ).defer_async(run_id=run_id, **arguments)


def get_research_run_service(session: SessionDependency) -> ResearchRunService:
    return ResearchRunService(session)


ResearchRunServiceDependency = Annotated[ResearchRunService, Depends(get_research_run_service)]
