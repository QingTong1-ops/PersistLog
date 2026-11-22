from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


def new_uuid() -> str:
    return str(uuid4())


class RouteGenerationRequest(Base):
    __tablename__ = "route_generation_requests"
    __table_args__ = (
        Index("idx_route_generation_user_created", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    job_target_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("job_targets.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="queued"
    )
    input_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    summary_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    job_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True
    )
    diagnosis_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    draft_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class RouteDiagnosis(Base):
    __tablename__ = "route_diagnoses"
    __table_args__ = (
        UniqueConstraint("request_id", name="uk_route_diagnosis_request"),
        Index("idx_route_diagnoses_user_created", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    request_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("route_generation_requests.id", ondelete="CASCADE"),
        nullable=False,
    )
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    existing_strengths_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    priority_gaps_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    resume_issues_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    project_issues_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    risks_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    recommendations_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    basis_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    needs_more_info_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    assumptions_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    warnings_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    ai_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("ai_runs.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class RouteDraft(Base):
    __tablename__ = "route_drafts"
    __table_args__ = (
        UniqueConstraint("request_id", name="uk_route_draft_request"),
        Index("idx_route_drafts_user_status", "user_id", "status", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    request_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("route_generation_requests.id", ondelete="CASCADE"),
        nullable=False,
    )
    job_target_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("job_targets.id", ondelete="SET NULL"), nullable=True
    )
    diagnosis_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    structure_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    input_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    capacity_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    issues_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    confirmed_route_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("routes.id", ondelete="SET NULL"), nullable=True
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class RouteDraftVersion(Base):
    __tablename__ = "route_draft_versions"
    __table_args__ = (
        UniqueConstraint(
            "draft_id",
            "version_no",
            name="uk_route_draft_version",
        ),
        Index("idx_route_draft_versions_draft_created", "draft_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    draft_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("route_drafts.id", ondelete="CASCADE"), nullable=False
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    structure_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    input_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    capacity_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    issues_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    adjustment_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="generated"
    )
    adjustment_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class RouteDraftAdjustment(Base):
    __tablename__ = "route_draft_adjustments"
    __table_args__ = (
        Index("idx_route_draft_adjustments_user_created", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    draft_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("route_drafts.id", ondelete="CASCADE"), nullable=False
    )
    stage_id: Mapped[str] = mapped_column(String(36), nullable=False)
    instruction: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    old_version: Mapped[int] = mapped_column(Integer, nullable=False)
    new_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("ai_runs.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )
