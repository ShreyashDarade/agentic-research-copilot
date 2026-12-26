from langgraph.runtime import Runtime

from app.agents.workflow.formatting import format_list, format_references
from app.agents.workflow.prompts import REVISE_REPORT, WRITE_REPORT
from app.agents.workflow.state import ResearchState, WorkflowServices


async def write_report(state: ResearchState, runtime: Runtime[WorkflowServices]) -> ResearchState:
    """Draft the report from verified claims, or revise it as the reviewer asked."""
    usable = [claim for claim in state["claims"] if claim["status"] != "unsupported"]
    if usable:
        is_revision = state.get("decision") == "revise"
        writer = (REVISE_REPORT if is_revision else WRITE_REPORT) | runtime.context.chat_model
        message = await writer.ainvoke(
            {
                "topic": state["topic"],
                "constraints": state.get("constraints") or "none",
                "questions": format_list(state["questions"]),
                "claims": format_list(
                    f"({claim['status']}) {claim['text']} [{', '.join(claim['evidence_ids'])}]"
                    for claim in usable
                ),
                "report": state.get("report_body"),
                "feedback": state.get("feedback"),
            }
        )
        body = message.text.strip()
    else:
        body = "## Summary\n\nThe collected sources did not support any claim about this topic."
    # Sources are listed from recorded evidence, never from the model's memory.
    references = format_references(state["evidence"])
    return {
        "report_body": body,
        "draft_report": f"# {state['topic']}\n\n{body}\n\n## Sources\n\n{references}\n",
    }
 