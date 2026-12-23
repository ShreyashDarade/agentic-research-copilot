from langgraph.runtime import Runtime

from research_copilot.agents.workflow.outputs import ResearchPlan
from research_copilot.agents.workflow.prompts import PLAN_QUESTIONS
from research_copilot.agents.workflow.state import ResearchState, WorkflowServices


async def plan_questions(state: ResearchState, runtime: Runtime[WorkflowServices]) -> ResearchState:
    """Break the topic into questions that sources can answer."""
    planner = PLAN_QUESTIONS | runtime.context.chat_model.with_structured_output(
        ResearchPlan, method="json_schema"
    )
    plan = ResearchPlan.model_validate(
        await planner.ainvoke(
            {"topic": state["topic"], "constraints": state.get("constraints") or "none"}
        )
    )
    return {"questions": plan.questions[:4]}
