"""Tables that store research runs. The columns mirror migrations/changes."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


class RunStatus(StrEnum):
    queued = "queued"
    running = "running"
    awaiting_plan_review = "awaiting_plan_review"
    awaiting_approval = "awaiting_approval"
    completed = "completed"
    rejected = "rejected"
    failed = "failed"
    cancelled = "cancelled"


class SourceType(StrEnum):
    url = "url"
    pdf = "pdf"
    file = "file"
    synthetic = "synthetic"  # Legacy value of the PostgreSQL enum; no longer produced.


class ReviewDecision(StrEnum):
    approve = "approve"
    reject = "reject"
    revise = "revise"


class ClaimStatus(StrEnum):
    supported = "supported"
    weakly_supported = "weakly_supported"
    unsupported = "unsupported"


def _utc_now() -> datetime:
    return datetime.now(UTC)


class ResearchRun(Base):
    __tablename__ = "research_runs"

    id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: f"run_{uuid4().hex}"
    )
    topic: Mapped[str] = mapped_column(String(500))
    constraints: Mapped[str | None] = mapped_column(Text)
    status: Mapped[RunStatus] = mapped_column(
        Enum(RunStatus, name="research_run_status"), default=RunStatus.queued
    )
    llm_provider: Mapped[str | None] = mapped_column(String(32))
    llm_model: Mapped[str | None] = mapped_column(String(200))
    current_step: Mapped[str | None] = mapped_column(String(100))
    options: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    plan: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    token_usage: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    draft_report: Mapped[str | None] = mapped_column(Text)
    final_report: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    share_token: Mapped[str | None] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, onupdate=_utc_now
    )

    sources: Mapped[list["Source"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="Source.created_at"
    )
    claims: Mapped[list["Claim"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="Claim.created_at"
    )
    approvals: Mapped[list["Approval"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="Approval.created_at"
    )
    follow_ups: Mapped[list["FollowUp"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="FollowUp.created_at"
    )


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: f"src_{uuid4().hex}"
    )
    run_id: Mapped[str] = mapped_column(
        ForeignKey("research_runs.id", ondelete="CASCADE"), index=True
    )
    source_type: Mapped[SourceType] = mapped_column(Enum(SourceType, name="source_type"))
    title: Mapped[str] = mapped_column(String(500))
    url: Mapped[str | None] = mapped_column(String(1_000))
    checksum: Mapped[str | None] = mapped_column(String(128))
    metadata_: Mapped[dict[str, Any]] = mapped_column("metadata", JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: f"clm_{uuid4().hex}"
    )
    run_id: Mapped[str] = mapped_column(
        ForeignKey("research_runs.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[ClaimStatus] = mapped_column(Enum(ClaimStatus, name="claim_status"))
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class Approval(Base):
    __tablename__ = "approvals"

    id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: f"apv_{uuid4().hex}"
    )
    run_id: Mapped[str] = mapped_column(
        ForeignKey("research_runs.id", ondelete="CASCADE"), index=True
    )
    decision: Mapped[ReviewDecision] = mapped_column(
        Enum(ReviewDecision, native_enum=False, length=16)
    )
    reviewer: Mapped[str] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)


class FollowUp(Base):
    """A question about a finished report, answered from the run's evidence."""

    __tablename__ = "follow_ups"

    id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: f"fup_{uuid4().hex}"
    )
    run_id: Mapped[str] = mapped_column(
        ForeignKey("research_runs.id", ondelete="CASCADE"), index=True
    )
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
 