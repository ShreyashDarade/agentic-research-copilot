from langchain_core.documents import Document
from langgraph.runtime import Runtime

from research_copilot.agents.workflow.state import Evidence, ResearchState, WorkflowServices


async def retrieve_evidence(
    state: ResearchState, runtime: Runtime[WorkflowServices]
) -> ResearchState:
    """Find the best passages for every question and give each a short ID to cite."""
    store = runtime.context.evidence_store
    limit = runtime.context.settings.evidence_per_question
    found: list[Document] = []
    for question in state["questions"]:
        found += await store.search(state["run_id"], question, limit=limit)

    # Long pages have many passages and can crowd short ones out of the results, which would
    # hide one side of a comparison. Every page left out adds its best passage per question.
    represented = {document.metadata["url"] for document in found}
    for source in state["sources"]:
        if source["url"] not in represented:
            for question in state["questions"]:
                found += await store.search(
                    state["run_id"], question, limit=1, source_url=source["url"]
                )

    metadata_by_text = {document.page_content: document.metadata for document in found}
    return {
        "evidence": [
            Evidence(
                evidence_id=f"E{number}",
                text=text,
                source_title=metadata["title"],
                source_url=metadata["url"],
            )
            for number, (text, metadata) in enumerate(metadata_by_text.items(), start=1)
        ]
    }
