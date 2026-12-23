from langgraph.runtime import Runtime

from app.agents.researcher.agent import research_sources
from app.agents.researcher.tools import ResearchSession
from app.agents.workflow.state import (
    CollectedSource,
    ResearchState,
    WorkflowServices,
)
from app.web.documents import CollectedSources
from app.web.reader import read_pages


class NoSourcesFoundError(Exception):
    """Nothing readable was found, so there is no evidence to research with."""


async def collect_sources(
    state: ResearchState, runtime: Runtime[WorkflowServices]
) -> ResearchState:
    """Read the user's files and URLs, let the deep agent search, and index the text."""
    services = runtime.context
    collected = await services.load_files()
    if state["source_urls"]:
        collected += await read_pages(
            services.chat_model, services.provider, state["source_urls"], services.settings
        )
    was_given_sources = bool(collected.documents or collected.skipped_urls)
    if services.options.search_web or not was_given_sources:
        collected += await _search(state, runtime)
    if not collected.documents:
        skipped = ", ".join(collected.skipped_urls)
        raise NoSourcesFoundError(
            f"None of these sources could be read: {skipped}"
            if skipped
            else "The web search found no sources. Add source URLs or reword the topic."
        )
    await services.evidence_store.add_sources(state["run_id"], collected.documents)
    return {
        "sources": [
            CollectedSource(
                title=document.title,
                url=document.url,
                source_type=document.source_type,
                checksum=document.checksum,
            )
            for document in collected.documents
        ],
        "skipped_sources": collected.skipped_urls,
    }


async def _search(state: ResearchState, runtime: Runtime[WorkflowServices]) -> CollectedSources:
    services = runtime.context
    session = ResearchSession(
        services.chat_model,
        services.provider,
        services.settings,
        services.options,
        services.budget,
        report_activity=runtime.stream_writer,
    )
    return await research_sources(
        session,
        topic=state["topic"],
        questions=state["questions"],
        constraints=state.get("constraints"),
    )
