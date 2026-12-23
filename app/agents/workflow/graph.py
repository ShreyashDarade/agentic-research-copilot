"""Connect the workflow steps. LangGraph saves a checkpoint after each one."""

from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import RetryPolicy

from app.agents.workflow.nodes.collect import collect_sources
from app.agents.workflow.nodes.extract import extract_claims
from app.agents.workflow.nodes.plan import plan_questions
from app.agents.workflow.nodes.retrieve import retrieve_evidence
from app.agents.workflow.nodes.review_plan import review_plan
from app.agents.workflow.nodes.review_report import review_report
from app.agents.workflow.nodes.verify import verify_claims
from app.agents.workflow.nodes.write import write_report
from app.agents.workflow.state import ResearchState, WorkflowServices

ResearchGraph = CompiledStateGraph[ResearchState, WorkflowServices, ResearchState, ResearchState]


def _is_malformed_model_output(error: Exception) -> bool:
    # The provider clients already retry network errors and rate limits. What is left to retry
    # is output that does not match the schema; those errors are all ValueErrors.
    return isinstance(error, ValueError)


def _choose_next_step(state: ResearchState) -> str:
    # A change request can need facts that the first draft left out, so evidence comes first.
    return "retrieve_evidence" if state["decision"] == "revise" else END


def build_research_graph(checkpointer: BaseCheckpointSaver[Any]) -> ResearchGraph:
    retry = RetryPolicy(max_attempts=3, retry_on=_is_malformed_model_output)
    graph = StateGraph(ResearchState, context_schema=WorkflowServices)
    graph.add_node(plan_questions, retry_policy=retry)
    graph.add_node(review_plan)
    graph.add_node(collect_sources)
    graph.add_node(retrieve_evidence)
    graph.add_node(extract_claims, retry_policy=retry)
    graph.add_node(verify_claims, retry_policy=retry)
    graph.add_node(write_report)
    graph.add_node(review_report)

    graph.add_edge(START, "plan_questions")
    graph.add_edge("plan_questions", "review_plan")
    graph.add_edge("review_plan", "collect_sources")
    graph.add_edge("collect_sources", "retrieve_evidence")
    graph.add_edge("retrieve_evidence", "extract_claims")
    graph.add_edge("extract_claims", "verify_claims")
    graph.add_edge("verify_claims", "write_report")
    graph.add_edge("write_report", "review_report")
    graph.add_conditional_edges("review_report", _choose_next_step, ["retrieve_evidence", END])
    return graph.compile(checkpointer=checkpointer)
