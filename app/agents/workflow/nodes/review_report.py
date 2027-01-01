from langgraph.types import interrupt

from app.agents.workflow.state import ResearchState


def review_report(state: ResearchState) -> ResearchState:
    """Pause until a person decides. LangGraph re-runs this step when the run resumes."""
    review = interrupt({"action": "review_report"})
    return {
        "decision": review["decision"],
        "feedback": review["notes"],
        # Shows after a crash which decisions the workflow has already used.
        "reviews": state.get("reviews", 0) + 1,
        "final_report": state["draft_report"] if review["decision"] == "approve" else None,
    }
 