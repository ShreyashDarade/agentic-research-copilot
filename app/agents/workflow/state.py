"""Data that flows between workflow steps and is saved at every checkpoint."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypedDict

from langchain_core.language_models import BaseChatModel

from app.agents.researcher.budgets import ResearchBudget
from app.core.config import Settings
from app.llm.providers import ProviderName
from app.retrieval.store import EvidenceStore
from app.schemas.runs import RunOptions
from app.web.documents import CollectedSources


class CollectedSource(TypedDict):
    title: str
    url: str
    source_type: str
    checksum: str


class Evidence(TypedDict):
    evidence_id: str
    text: str
    source_title: str
    source_url: str


class DraftClaim(TypedDict):
    text: str
    evidence_ids: list[str]


class VerifiedClaim(DraftClaim):
    status: str
    reason: str


class ResearchState(TypedDict, total=False):
    run_id: str
    topic: str
    constraints: str | None
    source_urls: list[str]
    questions: list[str]
    sources: list[CollectedSource]
    skipped_sources: list[str]
    evidence: list[Evidence]
    draft_claims: list[DraftClaim]
    claims: list[VerifiedClaim]
    report_body: str
    draft_report: str
    decision: str
    feedback: str | None
    reviews: int
    final_report: str | None


def list_open_questions(state: ResearchState) -> list[str]:
    """The research questions, plus what the reviewer asked for in the latest change request."""
    if state.get("decision") == "revise" and state["feedback"]:
        return [*state["questions"], state["feedback"]]
    return state["questions"]


@dataclass(frozen=True)
class WorkflowServices:
    """Dependencies LangGraph hands to each step through its runtime context."""

    settings: Settings
    options: RunOptions
    budget: ResearchBudget
    provider: ProviderName
    chat_model: BaseChatModel
    evidence_store: EvidenceStore
    load_files: Callable[[], Awaitable[CollectedSources]]
