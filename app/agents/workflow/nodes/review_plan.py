from langgraph.runtime import Runtime
from langgraph.types import interrupt

from app.agents.workflow.state import ResearchState, WorkflowServices


def review_plan(state: ResearchState, runtime: Runtime[WorkflowServices]) -> ResearchState:
    """Pause so that a person can edit the questions, if the run asks for it."""
    if not runtime.context.options.review_plan:
        return {}
    questions: list[str] = interrupt({"action": "review_plan"})
    return {"questions": questions}
 