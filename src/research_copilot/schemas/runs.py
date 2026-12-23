"""Request and response bodies of the research run API."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from research_copilot.database.models.runs import ClaimStatus, RunStatus, SourceType
from research_copilot.llm.providers import ProviderName


class CreateRunRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=500)
    source_urls: list[HttpUrl] = Field(default_factory=list, max_length=20)
    constraints: str | None = Field(default=None, max_length=2_000)
    provider: ProviderName | None = Field(default=None, description="Empty: the default provider")
    model: str | None = Field(default=None, description="Empty: the provider's selected model")


class ReviewDecisionRequest(BaseModel):
    approved: bool
    notes: str | None = Field(default=None, max_length=2_000)


class _DatabaseRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class SourceResponse(_DatabaseRecord):
    id: str
    source_type: SourceType
    title: str
    url: str | None


class ClaimResponse(_DatabaseRecord):
    id: str
    text: str
    status: ClaimStatus
    evidence: dict[str, Any]


class ApprovalResponse(_DatabaseRecord):
    approved: bool
    reviewer: str
    notes: str | None
    created_at: datetime


class RunSummaryResponse(_DatabaseRecord):
    id: str
    topic: str
    status: RunStatus
    llm_provider: str | None
    llm_model: str | None
    current_step: str | None
    created_at: datetime
    updated_at: datetime


class RunDetailResponse(RunSummaryResponse):
    constraints: str | None
    plan: dict[str, Any]
    draft_report: str | None
    final_report: str | None
    error_message: str | None
    sources: list[SourceResponse]
    claims: list[ClaimResponse]
    approvals: list[ApprovalResponse]
