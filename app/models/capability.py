from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


def new_uuid() -> str:
    return str(uuid4())


class CapabilityDefinition(Base):
    __tablename__ = "capability_definitions"

    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    rule_version: Mapped[str] = mapped_column(
        String(32), nullable=False, default="capability-v1"
    )


class JobCapabilityRequirement(Base):
    __tablename__ = "job_capability_requirements"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "job_target_id",
            "capability_code",
            name="uk_job_capability",
        ),
        Index("idx_job_capability_target", "job_target_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    job_target_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("job_targets.id", ondelete="CASCADE"), nullable=False
    )
    route_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("routes.id", ondelete="SET NULL"), nullable=True
    )
    route_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    capability_code: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("capability_definitions.code", ondelete="RESTRICT"),
        nullable=False,
    )
    weight: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)
    target_level: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class CapabilityEvidence(Base):
    __tablename__ = "capability_evidence"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "capability_code",
            "source_type",
            "source_id",
            "source_version",
            name="uk_capability_evidence_source",
        ),
        Index("idx_capability_evidence_user_cap", "user_id", "capability_code"),
        Index("idx_capability_evidence_user_time", "user_id", "occurred_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    capability_code: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("capability_definitions.code", ondelete="RESTRICT"),
        nullable=False,
    )
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source_version: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    base_weight: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    invalid_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class CapabilityAssessment(Base):
    __tablename__ = "capability_assessments"
    __table_args__ = (
        Index(
            "idx_capability_assessments_user_time",
            "user_id",
            "computed_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    capability_code: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("capability_definitions.code", ondelete="RESTRICT"),
        nullable=False,
    )
    route_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("routes.id", ondelete="SET NULL"), nullable=True
    )
    job_target_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("job_targets.id", ondelete="SET NULL"), nullable=True
    )
    score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    evidence_count: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_evidence_count: Mapped[int] = mapped_column(Integer, nullable=False)
    assessed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    inputs_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    computed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class CapabilitySnapshot(Base):
    __tablename__ = "capability_snapshots"
    __table_args__ = (
        Index("idx_capability_snapshots_user_time", "user_id", "computed_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    route_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    job_target_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    route_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    readiness: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    coverage: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    assessed_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_count: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_count: Mapped[int] = mapped_column(Integer, nullable=False)
    all_evidence_count: Mapped[int] = mapped_column(Integer, nullable=False)
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    snapshot_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
