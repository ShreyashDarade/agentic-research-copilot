from langgraph.runtime import Runtime

from app.agents.workflow.formatting import format_evidence, format_list
from app.agents.workflow.outputs import ExtractedClaims
from app.agents.workflow.prompts import EXTRACT_CLAIMS
from app.agents.workflow.state import (
    DraftClaim,
    ResearchState,
    WorkflowServices,
    list_open_questions,
)


async def extract_claims(state: ResearchState, runtime: Runtime[WorkflowServices]) -> ResearchState:
    """Turn the evidence into single-sentence claims that name their evidence."""
    limit = runtime.context.budget.claims
    extractor = EXTRACT_CLAIMS | runtime.context.chat_model.with_structured_output(
        ExtractedClaims, method="json_schema"
    )
    extracted = ExtractedClaims.model_validate(
        await extractor.ainvoke(
            {
                "limit": limit,
                "topic": state["topic"],
                "questions": format_list(list_open_questions(state)),
                "evidence": format_evidence(state["evidence"]),
            }
        )
    )
    # Models sometimes cite evidence that does not exist; only real IDs are kept.
    known_ids = {item["evidence_id"] for item in state["evidence"]}
    return {
        "draft_claims": [
            DraftClaim(
                text=claim.text,
                evidence_ids=[item for item in claim.evidence_ids if item in known_ids],
            )
            for claim in extracted.claims[:limit]
        ]
    }
 