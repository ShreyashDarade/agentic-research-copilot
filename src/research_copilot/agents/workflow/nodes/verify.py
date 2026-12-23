from langgraph.runtime import Runtime

from research_copilot.agents.workflow.formatting import format_evidence
from research_copilot.agents.workflow.outputs import ClaimVerdict
from research_copilot.agents.workflow.prompts import VERIFY_CLAIM
from research_copilot.agents.workflow.state import (
    ResearchState,
    VerifiedClaim,
    WorkflowServices,
)


async def verify_claims(state: ResearchState, runtime: Runtime[WorkflowServices]) -> ResearchState:
    """Judge every claim against only the evidence it cites."""
    evidence_by_id = {item["evidence_id"]: item for item in state["evidence"]}
    cited = [claim for claim in state["draft_claims"] if claim["evidence_ids"]]
    uncited = [claim for claim in state["draft_claims"] if not claim["evidence_ids"]]

    verifier = VERIFY_CLAIM | runtime.context.chat_model.with_structured_output(
        ClaimVerdict, method="json_schema"
    )
    verdicts = await verifier.abatch(
        [
            {
                "claim": claim["text"],
                "evidence": format_evidence(evidence_by_id[i] for i in claim["evidence_ids"]),
            }
            for claim in cited
        ]
    )

    verified: list[VerifiedClaim] = []
    for claim, raw_verdict in zip(cited, verdicts, strict=True):
        verdict = ClaimVerdict.model_validate(raw_verdict)
        verified.append({**claim, "status": verdict.status, "reason": verdict.reason})
    verified.extend(
        {**claim, "status": "unsupported", "reason": "The claim cites no collected evidence."}
        for claim in uncited
    )
    return {"claims": verified}
