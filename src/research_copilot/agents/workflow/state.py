"""Data that flows between workflow steps and is saved at every checkpoint."""

from dataclasses import dataclass
from typing import TypedDict

from langchain_core.language_models import BaseChatModel

from research_copilot.core.config import Settings
from research_copilot.llm.providers import ProviderName
from research_copilot.retrieval.store import EvidenceStore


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
    draft_report: str
    approved: bool
    final_report: str | None


@dataclass(frozen=True)
class WorkflowServices:
    """Dependencies LangGraph hands to each step through its runtime context."""

    settings: Settings
    provider: ProviderName
    chat_model: BaseChatModel
    evidence_store: EvidenceStore
