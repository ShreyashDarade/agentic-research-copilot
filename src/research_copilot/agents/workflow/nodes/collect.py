from langgraph.runtime import Runtime

from research_copilot.agents.researcher.agent import research_sources
from research_copilot.agents.researcher.tools import ResearchSession
from research_copilot.agents.workflow.state import (
    CollectedSource,
    ResearchState,
    WorkflowServices,
)
from research_copilot.web.reader import read_pages


class NoSourcesFoundError(Exception):
    """Nothing readable was found, so there is no evidence to research with."""


async def collect_sources(
    state: ResearchState, runtime: Runtime[WorkflowServices]
) -> ResearchState:
    """Read the user's URLs, or let the deep agent find sources, and index the text."""
    services = runtime.context
    if state["source_urls"]:
        collected = await read_pages(
            services.chat_model, services.provider, state["source_urls"], services.settings
        )
    else:
        session = ResearchSession(
            services.chat_model,
            services.provider,
            services.settings,
            report_activity=runtime.stream_writer,
        )
        collected = await research_sources(
            session,
            services.settings,
            topic=state["topic"],
            questions=state["questions"],
            constraints=state.get("constraints"),
        )
    if not collected.documents:
        skipped = ", ".join(collected.skipped_urls)
        raise NoSourcesFoundError(
            f"None of these pages could be read: {skipped}"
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
