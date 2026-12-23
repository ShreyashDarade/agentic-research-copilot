"""Tables that store research runs. The columns mirror migrations/changes."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from research_copilot.database.session import Base


class RunStatus(StrEnum):
    queued = "queued"
    running = "running"
    awaiting_approval = "awaiting_approval"
    completed = "completed"
    rejected = "rejected"
    failed = "failed"


class SourceType(StrEnum):
    url = "url"
    pdf = "pdf"
    synthetic = "synthetic"  # Legacy value of the PostgreSQL enum; no longer produced.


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
    plan: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    draft_report: Mapped[str | None] = mapped_column(Text)
    final_report: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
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
    approved: Mapped[bool]
    reviewer: Mapped[str] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)
