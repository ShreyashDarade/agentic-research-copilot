"""Request and response bodies of the research run API."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints

from app.database.models.runs import ClaimStatus, ReviewDecision, RunStatus, SourceType
from app.llm.providers import ProviderName

Domain = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=253,
        pattern=r"^([a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,63}$",
    ),
]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class ResearchDepth(StrEnum):
    quick = "quick"
    standard = "standard"
    deep = "deep"


class Recency(StrEnum):
    day = "day"
    week = "week"
    month = "month"
    year = "year"


class Focus(StrEnum):
    web = "web"
    academic = "academic"
    news = "news"


class RunOptions(BaseModel):
    """How to research. Saved with the run."""

    depth: ResearchDepth = ResearchDepth.standard
    review_plan: bool = Field(default=False, description="Pause so a person can edit the plan")
    search_web: bool = Field(
        default=False, description="Also search the web when URLs or files are given"
    )
    focus: Focus = Focus.web
    country: str | None = Field(
        default=None, pattern=r"^[A-Z]{2}$", description="Search as from this country (ISO code)"
    )
    allowed_domains: list[Domain] = Field(default_factory=list, max_length=20)
    blocked_domains: list[Domain] = Field(default_factory=list, max_length=20)
    recency: Recency | None = Field(default=None, description="Prefer pages this recent")


class CreateRunRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=500)
    source_urls: list[HttpUrl] = Field(default_factory=list, max_length=20)
    file_ids: list[str] = Field(default_factory=list, max_length=5)
    constraints: str | None = Field(default=None, max_length=2_000)
    options: RunOptions = Field(default_factory=RunOptions)
    provider: ProviderName | None = Field(default=None, description="Empty: the default provider")
    model: str | None = Field(default=None, description="Empty: the provider's selected model")


class ReviewPlanRequest(BaseModel):
    questions: list[Question] = Field(min_length=1, max_length=8)


class ReviewReportRequest(BaseModel):
    decision: ReviewDecision
    notes: str | None = Field(
        default=None, max_length=2_000, description="Required for `revise`: what to change"
    )


class AskFollowUpRequest(BaseModel):
    question: Question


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
    decision: ReviewDecision
    reviewer: str
    notes: str | None
    created_at: datetime


class FollowUpResponse(_DatabaseRecord):
    id: str
    question: str
    answer: str | None
    evidence: list[dict[str, Any]]
    error_message: str | None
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
    options: RunOptions
    plan: dict[str, Any]
    draft_report: str | None
    final_report: str | None
    error_message: str | None
    evidence: list[dict[str, Any]]
    share_token: str | None
    token_usage: dict[str, Any]
    sources: list[SourceResponse]
    claims: list[ClaimResponse]
    approvals: list[ApprovalResponse]
    follow_ups: list[FollowUpResponse]
