from langgraph.runtime import Runtime

from research_copilot.agents.workflow.formatting import format_list
from research_copilot.agents.workflow.prompts import WRITE_REPORT
from research_copilot.agents.workflow.state import ResearchState, WorkflowServices


async def write_report(state: ResearchState, runtime: Runtime[WorkflowServices]) -> ResearchState:
    """Draft the report from claims that survived verification."""
    usable = [claim for claim in state["claims"] if claim["status"] != "unsupported"]
    if usable:
        writer = WRITE_REPORT | runtime.context.chat_model
        message = await writer.ainvoke(
            {
                "topic": state["topic"],
                "constraints": state.get("constraints") or "none",
                "questions": format_list(state["questions"]),
                "claims": format_list(
                    f"({claim['status']}) {claim['text']} [{', '.join(claim['evidence_ids'])}]"
                    for claim in usable
                ),
            }
        )
        body = message.text.strip()
    else:
        body = "## Summary\n\nThe collected sources did not support any claim about this topic."

    # Sources are listed from recorded evidence, never from the model's memory.
    evidence_ids_by_source: dict[tuple[str, str], list[str]] = {}
    for item in state["evidence"]:
        source = (item["source_title"], item["source_url"])
        evidence_ids_by_source.setdefault(source, []).append(item["evidence_id"])
    references = format_list(
        f"{title}: <{url}> [{', '.join(evidence_ids)}]"
        for (title, url), evidence_ids in evidence_ids_by_source.items()
    )
    return {"draft_report": f"# {state['topic']}\n\n{body}\n\n## Sources\n\n{references}\n"}
