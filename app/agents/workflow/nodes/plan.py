from langgraph.runtime import Runtime

from app.agents.workflow.outputs import ResearchPlan
from app.agents.workflow.prompts import PLAN_QUESTIONS
from app.agents.workflow.state import ResearchState, WorkflowServices


async def plan_questions(state: ResearchState, runtime: Runtime[WorkflowServices]) -> ResearchState:
    """Break the topic into questions that sources can answer."""
    limit = runtime.context.budget.questions
    planner = PLAN_QUESTIONS | runtime.context.chat_model.with_structured_output(
        ResearchPlan, method="json_schema"
    )
    plan = ResearchPlan.model_validate(
        await planner.ainvoke(
            {
                "topic": state["topic"],
                "constraints": state.get("constraints") or "none",
                "limit": limit,
            }
        )
    )
    return {"questions": plan.questions[:limit]}
