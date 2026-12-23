"""Connect the workflow steps. LangGraph saves a checkpoint after each one."""

from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import RetryPolicy

from research_copilot.agents.workflow.nodes.approve import request_approval
from research_copilot.agents.workflow.nodes.collect import collect_sources
from research_copilot.agents.workflow.nodes.extract import extract_claims
from research_copilot.agents.workflow.nodes.plan import plan_questions
from research_copilot.agents.workflow.nodes.retrieve import retrieve_evidence
from research_copilot.agents.workflow.nodes.verify import verify_claims
from research_copilot.agents.workflow.nodes.write import write_report
from research_copilot.agents.workflow.state import ResearchState, WorkflowServices

ResearchGraph = CompiledStateGraph[ResearchState, WorkflowServices, ResearchState, ResearchState]


def _is_malformed_model_output(error: Exception) -> bool:
    # The provider clients already retry network errors and rate limits. What is left to retry
    # is output that does not match the schema; those errors are all ValueErrors.
    return isinstance(error, ValueError)


def build_research_graph(checkpointer: BaseCheckpointSaver[Any]) -> ResearchGraph:
    retry = RetryPolicy(max_attempts=3, retry_on=_is_malformed_model_output)
    graph = StateGraph(ResearchState, context_schema=WorkflowServices)
    graph.add_node(plan_questions, retry_policy=retry)
    graph.add_node(collect_sources)
    graph.add_node(retrieve_evidence)
    graph.add_node(extract_claims, retry_policy=retry)
    graph.add_node(verify_claims, retry_policy=retry)
    graph.add_node(write_report)
    graph.add_node(request_approval)

    graph.add_edge(START, "plan_questions")
    graph.add_edge("plan_questions", "collect_sources")
    graph.add_edge("collect_sources", "retrieve_evidence")
    graph.add_edge("retrieve_evidence", "extract_claims")
    graph.add_edge("extract_claims", "verify_claims")
    graph.add_edge("verify_claims", "write_report")
    graph.add_edge("write_report", "request_approval")
    graph.add_edge("request_approval", END)
    return graph.compile(checkpointer=checkpointer)
