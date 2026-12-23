from langchain_core.documents import Document
from langgraph.runtime import Runtime

from app.agents.workflow.state import (
    Evidence,
    ResearchState,
    WorkflowServices,
    list_open_questions,
)


async def retrieve_evidence(
    state: ResearchState, runtime: Runtime[WorkflowServices]
) -> ResearchState:
    """Find the best passages for every question and give each a short ID to cite."""
    store = runtime.context.evidence_store
    questions = list_open_questions(state)
    found: list[Document] = []
    for question in questions:
        found += await store.search(
            state["run_id"], question, limit=runtime.context.settings.evidence_per_question
        )

    # Long pages have many passages and can crowd short ones out of the results, which would
    # hide one side of a comparison. Every page left out adds its best passage per question.
    represented = {document.metadata["url"] for document in found}
    for source in state["sources"]:
        if source["url"] not in represented:
            for question in questions:
                found += await store.search(
                    state["run_id"], question, limit=1, source_url=source["url"]
                )

    # A revision keeps the earlier passages, so their IDs in the report stay correct.
    evidence = list(state.get("evidence", []))
    known_texts = {item["text"] for item in evidence}
    for document in found:
        if document.page_content not in known_texts:
            known_texts.add(document.page_content)
            evidence.append(
                Evidence(
                    evidence_id=f"E{len(evidence) + 1}",
                    text=document.page_content,
                    source_title=document.metadata["title"],
                    source_url=document.metadata["url"],
                )
            )
    return {"evidence": evidence}
