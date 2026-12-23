"""Jobs the worker runs. Each one can safely run again after a crash."""

from dataclasses import dataclass
from typing import Any

import structlog
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command
from procrastinate import JobContext

from research_copilot.agents.workflow.graph import ResearchGraph
from research_copilot.agents.workflow.state import ResearchState, WorkflowServices
from research_copilot.core.config import get_settings
from research_copilot.database.models.runs import (
    Claim,
    ClaimStatus,
    ResearchRun,
    RunStatus,
    Source,
    SourceType,
)
from research_copilot.database.session import get_session_factory
from research_copilot.llm.encryption import decrypt_api_key
from research_copilot.llm.factory import create_chat_model
from research_copilot.llm.providers import ProviderName
from research_copilot.retrieval.store import EvidenceStore
from research_copilot.services.providers import LlmConnectionService
from research_copilot.worker.queue import job_queue

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class WorkerResources:
    """Long-lived objects the worker creates once and shares between jobs."""

    graph: ResearchGraph
    evidence_store: EvidenceStore


@job_queue.task(name="advance_research_run", queue="research", pass_context=True)
async def advance_research_run(context: JobContext, run_id: str) -> None:
    """Run the workflow until it needs a human, finishes or fails."""
    resources: WorkerResources = context.additional_context["resources"]
    async with get_session_factory()() as session:
        run = await session.get(ResearchRun, run_id)
        if run is None or run.status not in (RunStatus.queued, RunStatus.running):
            return
        run.status = RunStatus.running
        await session.commit()
        try:
            services = await _create_services(
                run, LlmConnectionService(session), resources.evidence_store
            )
            config: RunnableConfig = {"configurable": {"thread_id": run_id}}
            workflow_input = await _choose_workflow_input(resources.graph, config, run)
            async for mode, event in resources.graph.astream(
                workflow_input, config, context=services, stream_mode=["tasks", "custom"]
            ):
                _store_progress(run, mode, event)
                await session.commit()
            snapshot = await resources.graph.aget_state(config)
            _store_results(run, snapshot.values, is_paused=bool(snapshot.interrupts))
        except Exception as error:
            logger.exception("research_run_failed", run_id=run_id, step=run.current_step)
            await session.rollback()
            await session.refresh(run)
            run.status = RunStatus.failed
            run.error_message = str(error)[:2_000] or type(error).__name__
        await session.commit()


@job_queue.task(name="delete_research_run_data", queue="research", pass_context=True)
async def delete_research_run_data(context: JobContext, run_id: str) -> None:
    """Remove the checkpoints and indexed passages of a deleted run."""
    resources: WorkerResources = context.additional_context["resources"]
    checkpointer: Any = resources.graph.checkpointer
    await checkpointer.adelete_thread(run_id)
    resources.evidence_store.delete_run(run_id)


@job_queue.periodic(cron="* * * * *")
@job_queue.task(name="restart_stalled_jobs", queue="research", pass_context=True)
async def restart_stalled_jobs(context: JobContext, timestamp: int) -> None:
    """Requeue jobs whose worker died. The workflow continues from its last checkpoint."""
    for job in await context.app.job_manager.get_stalled_jobs():
        await context.app.job_manager.retry_job(job)


async def _create_services(
    run: ResearchRun, connections: LlmConnectionService, evidence_store: EvidenceStore
) -> WorkflowServices:
    if run.llm_provider is None or run.llm_model is None:
        raise ValueError("This run has no model. Start a new run instead.")
    provider = ProviderName(run.llm_provider)
    connection = await connections.get_connection(provider)
    return WorkflowServices(
        settings=get_settings(),
        provider=provider,
        chat_model=create_chat_model(
            provider, run.llm_model, decrypt_api_key(connection.encrypted_api_key)
        ),
        evidence_store=evidence_store,
    )


async def _choose_workflow_input(
    graph: ResearchGraph, config: RunnableConfig, run: ResearchRun
) -> ResearchState | Command[Any] | None:
    snapshot = await graph.aget_state(config)
    if not snapshot.values:
        return ResearchState(
            run_id=run.id,
            topic=run.topic,
            constraints=run.constraints,
            source_urls=run.plan["source_urls"],
        )
    if snapshot.interrupts and run.approvals:
        return Command(resume={"approved": run.approvals[-1].approved})
    return None  # Continue after a failure or crash.


def _store_progress(run: ResearchRun, mode: str, event: Any) -> None:
    if mode == "custom":  # A research agent searched the web or read a page.
        run.plan = {**run.plan, "activity": [*run.plan["activity"], event]}
    elif "input" in event:  # A step started; finished steps carry a result instead.
        run.current_step = event["name"]
        if event["name"] == "collect_sources":
            run.plan = {**run.plan, "activity": []}


def _store_results(run: ResearchRun, state: dict[str, Any], *, is_paused: bool) -> None:
    run.current_step = None
    if is_paused:
        run.status = RunStatus.awaiting_approval
        run.plan = {
            **run.plan,
            "questions": state["questions"],
            "skipped_sources": state["skipped_sources"],
        }
        run.draft_report = state["draft_report"]
        run.sources = [
            Source(
                source_type=SourceType(source["source_type"]),
                title=source["title"],
                url=source["url"][:1_000],
                checksum=source["checksum"],
            )
            for source in state["sources"]
        ]
        evidence_by_id = {item["evidence_id"]: item for item in state["evidence"]}
        run.claims = [
            Claim(
                text=claim["text"],
                status=ClaimStatus(claim["status"]),
                evidence={
                    "reason": claim["reason"],
                    "passages": [evidence_by_id[item] for item in claim["evidence_ids"]],
                },
            )
            for claim in state["claims"]
        ]
        return
    run.status = RunStatus.completed if state["approved"] else RunStatus.rejected
    run.final_report = state["final_report"]
