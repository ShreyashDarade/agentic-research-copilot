"""Jobs the worker runs. Each one can safely run again after a crash."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import aclosing
from dataclasses import dataclass, replace
from time import perf_counter
from typing import Any, cast

import structlog
from langchain_core.callbacks import UsageMetadataCallbackHandler
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StateSnapshot
from procrastinate import JobContext
from pypdf.errors import PyPdfError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from app.agents.researcher.budgets import BUDGETS
from app.agents.workflow.formatting import format_evidence
from app.agents.workflow.graph import ResearchGraph
from app.agents.workflow.prompts import ANSWER_FOLLOW_UP
from app.agents.workflow.state import Evidence, ResearchState, WorkflowServices
from app.core.config import get_settings
from app.core.metrics import LLM_TOKENS, RUN_OUTCOMES, RUN_WORK_SECONDS
from app.database.models.files import UploadedFile
from app.database.models.runs import (
    Claim,
    ClaimStatus,
    FollowUp,
    ResearchRun,
    ReviewDecision,
    RunStatus,
    Source,
    SourceType,
)
from app.database.session import get_session_factory
from app.llm.encryption import decrypt_api_key
from app.llm.factory import create_chat_model
from app.llm.providers import ProviderName
from app.retrieval.store import EvidenceStore
from app.schemas.runs import RunOptions
from app.services.files import FileService
from app.services.providers import LlmConnectionService
from app.web.documents import CollectedSources
from app.web.extraction import NoReadableTextError, extract_document
from app.worker.queue import job_queue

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
        token_counter = UsageMetadataCallbackHandler()
        started_at = perf_counter()
        try:
            services = await _create_services(run, session, resources.evidence_store)
            config: RunnableConfig = {
                "configurable": {"thread_id": run_id},
                "callbacks": [token_counter],
            }
            workflow_input = await _choose_workflow_input(resources.graph, config, run)
            events = resources.graph.astream(
                workflow_input, config, context=services, stream_mode=["tasks", "custom"]
            )
            # Leaving the loop early stops the running step.
            async with aclosing(cast(AsyncGenerator[Any], events)):
                async for mode, event in events:
                    if await _was_cancelled(session, run_id):
                        logger.info("research_run_cancelled", run_id=run_id)
                        return
                    _store_progress(run, mode, event)
                    await session.commit()
            snapshot = await resources.graph.aget_state(config)
            _store_results(run, snapshot)
        except Exception as error:
            logger.exception("research_run_failed", run_id=run_id, step=run.current_step)
            await session.rollback()
            await session.refresh(run)
            run.status = RunStatus.failed
            run.error_message = str(error)[:2_000] or type(error).__name__
        run.token_usage = _add_token_usage(run.token_usage, token_counter)
        await session.commit()
        RUN_OUTCOMES.labels(run.status.value).inc()
        RUN_WORK_SECONDS.observe(perf_counter() - started_at)


@job_queue.task(name="answer_follow_up", queue="research", pass_context=True)
async def answer_follow_up(context: JobContext, run_id: str, follow_up_id: str) -> None:
    """Answer a question about a finished report from the run's own evidence."""
    resources: WorkerResources = context.additional_context["resources"]
    async with get_session_factory()() as session:
        run = await session.get(ResearchRun, run_id)
        follow_up = await session.get(FollowUp, follow_up_id)
        if run is None or follow_up is None or follow_up.answer is not None:
            return
        token_counter = UsageMetadataCallbackHandler()
        try:
            services = await _create_services(run, session, resources.evidence_store)
            passages = await resources.evidence_store.search(run_id, follow_up.question, limit=6)
            evidence = [
                Evidence(
                    evidence_id=f"S{number}",
                    text=passage.page_content,
                    source_title=passage.metadata["title"],
                    source_url=passage.metadata["url"],
                )
                for number, passage in enumerate(passages, start=1)
            ]
            message = await (ANSWER_FOLLOW_UP | services.chat_model).ainvoke(
                {
                    "report": run.final_report or run.draft_report,
                    "evidence": format_evidence(evidence),
                    "question": follow_up.question,
                },
                {"callbacks": [token_counter]},
            )
            follow_up.answer = message.text.strip()
            follow_up.evidence = [dict(item) for item in evidence]
        except Exception as error:
            logger.exception("follow_up_failed", run_id=run_id)
            follow_up.error_message = str(error)[:2_000] or type(error).__name__
        run.token_usage = _add_token_usage(run.token_usage, token_counter)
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


@job_queue.periodic(cron="0 * * * *")
@job_queue.task(name="delete_unused_files", queue="research")
async def delete_unused_files(timestamp: int) -> None:
    """Remove uploads that no run used within a day."""
    async with get_session_factory()() as session:
        await FileService(session).delete_unused()


async def _create_services(
    run: ResearchRun, session: AsyncSession, evidence_store: EvidenceStore
) -> WorkflowServices:
    if run.llm_provider is None or run.llm_model is None:
        raise ValueError("This run has no model. Start a new run instead.")
    provider = ProviderName(run.llm_provider)
    connection = await LlmConnectionService(session).get_connection(provider)
    options = RunOptions.model_validate(run.options)

    async def load_files() -> CollectedSources:
        return await _read_uploaded_files(session, run.id)

    return WorkflowServices(
        settings=get_settings(),
        options=options,
        budget=BUDGETS[options.depth],
        provider=provider,
        chat_model=create_chat_model(
            provider, run.llm_model, decrypt_api_key(connection.encrypted_api_key)
        ),
        evidence_store=evidence_store,
        load_files=load_files,
    )


async def _read_uploaded_files(session: AsyncSession, run_id: str) -> CollectedSources:
    files = await session.scalars(
        select(UploadedFile)
        .where(UploadedFile.run_id == run_id)
        .options(undefer(UploadedFile.content))
        .order_by(UploadedFile.created_at)
    )
    documents, unreadable = [], []
    for file in files:
        try:
            document = await asyncio.to_thread(
                extract_document, file.content, content_type=file.content_type, url=file.name
            )
        except (NoReadableTextError, PyPdfError):
            unreadable.append(file.name)
        else:
            documents.append(
                replace(document, title=file.name, url=f"file:{file.id}", source_type="file")
            )
    return CollectedSources(documents, unreadable)


async def _was_cancelled(session: AsyncSession, run_id: str) -> bool:
    status = await session.scalar(select(ResearchRun.status).where(ResearchRun.id == run_id))
    return status in (None, RunStatus.cancelled)


def _add_token_usage(
    earlier: dict[str, Any], token_counter: UsageMetadataCallbackHandler
) -> dict[str, Any]:
    used = token_counter.usage_metadata.values()
    input_tokens = sum(usage["input_tokens"] for usage in used)
    output_tokens = sum(usage["output_tokens"] for usage in used)
    LLM_TOKENS.labels("input").inc(input_tokens)
    LLM_TOKENS.labels("output").inc(output_tokens)
    return {
        "input_tokens": earlier.get("input_tokens", 0) + input_tokens,
        "output_tokens": earlier.get("output_tokens", 0) + output_tokens,
    }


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
    if snapshot.interrupts:
        action = snapshot.interrupts[0].value["action"]
        if action == "review_plan" and run.plan.get("is_reviewed"):
            return Command(resume=run.plan["questions"])
        # After a crash the latest decision may already have been used.
        if action == "review_report" and len(run.approvals) > snapshot.values.get("reviews", 0):
            latest = run.approvals[-1]
            return Command(resume={"decision": latest.decision.value, "notes": latest.notes})
    return None  # Continue after a failure or crash.


def _store_progress(run: ResearchRun, mode: str, event: Any) -> None:
    if mode == "custom":  # A research agent searched the web or read a page.
        run.plan = {**run.plan, "activity": [*run.plan["activity"], event]}
    elif "input" in event:  # A step started; finished steps carry a result instead.
        run.current_step = event["name"]
        if event["name"] == "collect_sources":
            run.plan = {**run.plan, "activity": []}


def _store_results(run: ResearchRun, snapshot: StateSnapshot) -> None:
    state = snapshot.values
    run.current_step = None
    if snapshot.interrupts and snapshot.interrupts[0].value["action"] == "review_plan":
        run.status = RunStatus.awaiting_plan_review
        run.plan = {**run.plan, "questions": state["questions"]}
        return
    if snapshot.interrupts:
        run.status = RunStatus.awaiting_approval
        run.plan = {
            **run.plan,
            "questions": state["questions"],
            "skipped_sources": state["skipped_sources"],
        }
        run.evidence = state["evidence"]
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
    is_approved = state["decision"] == ReviewDecision.approve
    run.status = RunStatus.completed if is_approved else RunStatus.rejected
    run.final_report = state["final_report"]
