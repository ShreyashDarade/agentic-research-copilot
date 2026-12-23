from langgraph.types import interrupt

from research_copilot.agents.workflow.state import ResearchState


def request_approval(state: ResearchState) -> ResearchState:
    """Pause until a human decides. LangGraph re-runs this step when the run resumes."""
    decision = interrupt({"action": "review_report", "run_id": state["run_id"]})
    approved = bool(decision["approved"])
    return {"approved": approved, "final_report": state["draft_report"] if approved else None}
